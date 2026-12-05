"""Pure CSV normalization v1; no transport, archive or database access."""

import csv
import io
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation, localcontext
from fractions import Fraction
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from research.domain import CorporateAction, PriceBar, PriceBasis, Provenance, SourceSnapshot

from .source import PriceError, PriceResponse


def number(value: object) -> Decimal | None:
    if value is None or str(value).strip().lower() in {"", "nan", "none"}:
        return None
    try:
        if isinstance(value, bool):
            raise ValueError
        result = Decimal(str(value))
        if not result.is_finite():
            raise ValueError
        with localcontext() as context:
            context.prec = max(28, len(result.as_tuple().digits) + abs(result.adjusted()) + 8)
            return result.quantize(Decimal("0.000001"), rounding=ROUND_HALF_EVEN)
    except (InvalidOperation, ValueError):
        raise PriceError("Invalid Yahoo number") from None


def split_ratio(value: object, *, max_component: int = 1000) -> tuple[int, int]:
    if isinstance(max_component, bool) or not isinstance(max_component, int) or max_component < 1:
        raise ValueError("Split component limit must be a positive integer")
    try:
        if isinstance(value, bool):
            raise ValueError
        ratio = Fraction(str(value))  # exact decimal rational; never limit_denominator/round
        if ratio <= 0 or max(ratio.numerator, ratio.denominator) > max_component:
            raise ValueError
        return ratio.numerator, ratio.denominator
    except (ValueError, ZeroDivisionError, OverflowError):
        raise PriceError("Invalid split factor") from None


def _day(value: str, timezone: str) -> date:
    try:
        stamp = datetime.fromisoformat(value)
        zone = ZoneInfo(timezone)
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=zone)
        return stamp.astimezone(zone).date()
    except (ValueError, ZoneInfoNotFoundError):
        raise PriceError("Invalid exchange timestamp/timezone") from None


def provenance(snapshot: SourceSnapshot, field: str) -> Provenance:
    return Provenance(
        snapshot_id=snapshot.id,
        provider=snapshot.provider,
        original_field=field,
        retrieved_at=snapshot.fetched_at,
    )


def rows(response: PriceResponse) -> list[dict[str, str]]:
    try:
        return list(csv.DictReader(io.StringIO(response.body.decode("utf-8"))))
    except (ValueError, UnicodeError, csv.Error):
        raise PriceError("Invalid Yahoo CSV") from None


def parse_history(
    response: PriceResponse,
    security_id: str,
    snapshot: SourceSnapshot,
    *,
    now: datetime,
) -> tuple[PriceBar, ...]:
    currency = response.metadata.get("currency")
    timezone = response.metadata.get("exchangeTimezoneName")
    if not currency:
        raise PriceError("missing_currency")
    if not timezone or not response.metadata.get("exchangeName"):
        raise PriceError("missing_exchange_metadata")
    today = now.astimezone(ZoneInfo(timezone)).date()
    bars = []
    for row in rows(response):
        day = _day(next(iter(row.values())), timezone)
        vol = row.get("Volume")
        volume = None
        if vol is not None and vol.strip().lower() not in {"", "nan"}:
            try:
                exact = Decimal(vol)
                if not exact.is_finite() or exact < 0 or exact != exact.to_integral_value():
                    raise ValueError
                volume = int(exact)
            except (InvalidOperation, ValueError):
                raise PriceError("Invalid volume") from None
        base = dict(
            security_id=security_id,
            trading_day=day,
            currency=currency,
            delayed=day >= today or response.metadata.get("interval", "1d") != "1d",
        )
        bars.append(
            PriceBar(
                **base,
                open=number(row.get("Open")),
                high=number(row.get("High")),
                low=number(row.get("Low")),
                close=number(row.get("Close")),
                volume=volume,
                price_basis=PriceBasis.UNADJUSTED,
                provenance=provenance(snapshot, "Open,High,Low,Close,Volume"),
            )
        )
        adjusted = number(row.get("Adj Close"))
        if "Adj Close" in row:
            bars.append(
                PriceBar(
                    **base,
                    close=adjusted,
                    price_basis=PriceBasis.SPLIT_AND_DIVIDEND_ADJUSTED,
                    provenance=provenance(snapshot, "Adj Close"),
                )
            )
    return tuple(bars)


def parse_actions(
    response: PriceResponse,
    security_id: str,
    snapshot: SourceSnapshot,
    *,
    kind: str,
    split_max_component: int = 1000,
) -> tuple[CorporateAction, ...]:
    field = "Stock Splits" if kind == "split" else "Dividends"
    result = []
    for row in rows(response):
        raw = row.get(field)
        if raw is None or raw.strip().lower() in {"", "nan"}:
            continue
        # Do not quantize a split factor, even to determine whether it is zero.
        try:
            exact = Decimal(raw)
        except InvalidOperation:
            raise PriceError("Invalid corporate action") from None
        if exact == 0:
            continue
        day = _day(next(iter(row.values())), response.metadata["exchangeTimezoneName"])
        if kind == "split":
            numerator, denominator = split_ratio(raw, max_component=split_max_component)
            result.append(
                CorporateAction(
                    security_id=security_id,
                    ex_date=day,
                    provenance=provenance(snapshot, field),
                    kind="split",
                    split_numerator=numerator,
                    split_denominator=denominator,
                )
            )
        else:
            result.append(
                CorporateAction(
                    security_id=security_id,
                    ex_date=day,
                    provenance=provenance(snapshot, field),
                    kind="cash_dividend",
                    dividend=number(raw),
                    currency=response.metadata["currency"],
                )
            )
    return tuple(result)


def weekday(day: date) -> bool:
    return day.weekday() < 5


def trading_days(start: date, end: date, is_trading_day: Callable[[date], bool]) -> int:
    """Sessions strictly between observed dates, according to the supplied calendar."""
    return sum(
        is_trading_day(start + timedelta(days=offset)) for offset in range(1, (end - start).days)
    )


@dataclass(frozen=True)
class PriceWarning:
    code: str
    trading_day: date
    security_id: str


def plausibility(
    prices: Iterable[PriceBar],
    actions: Iterable[CorporateAction],
    *,
    gap_days: int = 5,
    jump_fraction: Decimal = Decimal("0.5"),
    is_trading_day: Callable[[date], bool] = weekday,
) -> tuple[PriceWarning, ...]:
    if gap_days < 0 or jump_fraction <= 0:
        raise ValueError("Invalid plausibility thresholds")
    splits = {(a.security_id, a.ex_date) for a in actions if a.kind == "split"}
    # Latest observation per day/basis; never compare price bases or securities.
    latest = {(p.security_id, p.price_basis, p.trading_day): p for p in prices}
    previous: dict[tuple[str, PriceBasis], PriceBar] = {}
    warnings: list[PriceWarning] = []
    for key in sorted(latest):
        p = latest[key]
        codes = []
        body = [v for v in (p.open, p.close) if v is not None]
        if body and p.high is not None and p.high < max(body):
            codes.append("high_below_body")
        if body and p.low is not None and p.low > min(body):
            codes.append("low_above_body")
        if any(v is not None and v <= 0 for v in (p.open, p.high, p.low, p.close)):
            codes.append("nonpositive_price")
        series = p.security_id, p.price_basis
        prev = previous.get(series)
        if prev is not None:
            if trading_days(prev.trading_day, p.trading_day, is_trading_day) > gap_days:
                codes.append("gap")
            if (
                prev.close is not None
                and prev.close > 0
                and p.close is not None
                and abs(p.close / prev.close - 1) >= jump_fraction
                and (p.security_id, p.trading_day) not in splits
            ):
                codes.append("jump")
        previous[series] = p
        warnings.extend(PriceWarning(code, p.trading_day, p.security_id) for code in codes)
    return tuple(warnings)
