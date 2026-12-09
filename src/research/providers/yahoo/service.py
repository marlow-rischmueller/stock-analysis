"""Explicit per-security incremental ingest; one atomic repository writer batch."""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from research.domain import (
    CorporateAction,
    PriceBar,
    PriceBasis,
    Provider,
    Security,
    SourceSnapshot,
    TickerAssignment,
)
from research.storage import RawArchive, Repository, StorageModel

from .parsers import PriceWarning, parse_actions, parse_history, plausibility, weekday
from .source import PROCESS_LIMITER, PriceError, PriceResponse, PriceSource, RateLimiter, retryable

SOURCE = "Yahoo via yfinance, inoffiziell"


@dataclass(frozen=True)
class PriceIngestResult:
    prices: tuple[PriceBar, ...]
    actions: tuple[CorporateAction, ...]
    snapshots: tuple[SourceSnapshot, ...]
    warnings: tuple[PriceWarning, ...]
    gaps: tuple[str, ...]


class PriceIngestService:
    def __init__(
        self,
        source: PriceSource,
        repository: Repository,
        archive: RawArchive,
        *,
        assignment: TickerAssignment,
        overlap_days: int = 10,
        history_years: int = 10,
        gap_days: int = 5,
        jump_fraction: Decimal = Decimal("0.5"),
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        limiter: RateLimiter = PROCESS_LIMITER,
        is_trading_day: Callable[[date], bool] = weekday,
        split_max_component: int = 1000,
    ) -> None:
        if overlap_days < 0 or history_years < 1 or gap_days < 0 or jump_fraction <= 0:
            raise ValueError("Invalid price ingest parameters")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.^=-]{0,31}", assignment.ticker):
            raise ValueError("Invalid Yahoo ticker")
        if (
            isinstance(split_max_component, bool)
            or not isinstance(split_max_component, int)
            or split_max_component < 1
        ):
            raise ValueError("Split component limit must be a positive integer")
        self.source = source
        self.repository = repository
        self.archive = archive
        self.assignment = assignment
        self.overlap_days = overlap_days
        self.history_years = history_years
        self.gap_days = gap_days
        self.jump_fraction = jump_fraction
        self.now = now
        self.limiter = limiter
        self.is_trading_day = is_trading_day
        self.split_max_component = split_max_component

    def _request(self, endpoint: str, start: date, end: date) -> PriceResponse:
        error_type = "SourceError"
        method = {
            "history": self.source.history,
            "splits": self.source.splits,
            "dividends": self.source.dividends,
        }[endpoint]
        for attempt in range(2):
            self.limiter.wait()
            try:
                return method(self.assignment.ticker, start, end)
            except Exception as error:
                error_type = type(error).__name__
                if not retryable(error):
                    break
                self.limiter.backoff()
                if attempt:
                    break
        # Raise outside except: no secret-containing exception context retained.
        raise PriceError(f"Yahoo source failed ({error_type})")

    def update(self, security: Security, start: date | None = None) -> PriceIngestResult:
        snapshots: list[SourceSnapshot] = []
        try:
            return self._update(security, start, snapshots)
        except PriceError:
            # Keep completed response evidence even when a later endpoint/parser fails.
            # No partial prices/actions; still a single writer batch for this update.
            if snapshots:
                self.repository.write_batch(snapshots)
            raise

    def _update(
        self, security: Security, start: date | None, snapshots: list[SourceSnapshot]
    ) -> PriceIngestResult:
        if security.id != self.assignment.security_id:
            raise PriceError("Ticker assignment does not match security")
        now = self.now()
        if now.tzinfo is None:
            raise PriceError("UTC-aware ingest clock required")
        now = now.astimezone(UTC)
        existing = self.repository.prices(security.id, basis=PriceBasis.UNADJUSTED)
        if start is None:
            if existing:
                observed = sorted({p.trading_day for p in existing})
                if len(observed) > self.overlap_days:
                    start = observed[-1 - self.overlap_days]
                else:
                    start = observed[-1]
                    remaining = self.overlap_days
                    while remaining:
                        start -= timedelta(days=1)
                        remaining -= int(self.is_trading_day(start))
                    start = min(start, observed[0])
            else:
                try:
                    start = now.date().replace(year=now.year - self.history_years)
                except ValueError:  # February 29 -> February 28
                    start = now.date().replace(year=now.year - self.history_years, day=28)
        end = now.date() + timedelta(days=1)  # yfinance's end is exclusive
        if start >= end:
            raise PriceError("Invalid history range")
        responses = {}
        for endpoint in ("history", "splits", "dividends"):
            response = self._request(endpoint, start, end)
            body = json.dumps(
                {
                    "source": SOURCE,
                    "format": "csv",
                    "response": response.body.decode("utf-8"),
                    "metadata": dict(response.metadata),
                    "ticker": self.assignment.ticker,
                    "start": start.isoformat(),
                    "end_exclusive": end.isoformat(),
                },
                ensure_ascii=False,
            ).encode("utf-8")
            snapshot = self.archive.store(
                body,
                id=str(uuid4()),
                provider=Provider.YFINANCE,
                endpoint=f"yahoo/{self.assignment.ticker}/{endpoint}",
                fetched_at=self.now(),
                library_version=response.library_version,
            )
            snapshots.append(snapshot)
            responses[endpoint] = response, snapshot
        models: list[StorageModel] = list(snapshots)
        gaps = []
        for response, _ in responses.values():
            if not response.metadata.get("currency"):
                gaps.append("missing_currency")
            if not response.metadata.get("exchangeTimezoneName") or not response.metadata.get(
                "exchangeName"
            ):
                gaps.append("missing_exchange_metadata")
        prices: tuple[PriceBar, ...] = ()
        actions: tuple[CorporateAction, ...] = ()
        if not gaps:
            prices = parse_history(
                responses["history"][0], security.id, responses["history"][1], now=now
            )
            actions = (
                *parse_actions(
                    responses["splits"][0],
                    security.id,
                    responses["splits"][1],
                    kind="split",
                    split_max_component=self.split_max_component,
                ),
                *parse_actions(
                    responses["dividends"][0],
                    security.id,
                    responses["dividends"][1],
                    kind="cash_dividend",
                ),
            )
            models.extend(prices)
            models.extend(actions)
        warnings = plausibility(
            [*existing, *prices],
            [*self.repository.corporate_actions(security.id), *actions],
            gap_days=self.gap_days,
            jump_fraction=self.jump_fraction,
            is_trading_day=self.is_trading_day,
        )
        self.repository.write_batch(models)
        return PriceIngestResult(
            prices, actions, tuple(snapshots), warnings, tuple(dict.fromkeys(gaps))
        )
