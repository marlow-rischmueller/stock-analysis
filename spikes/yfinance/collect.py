"""Expliziter Live-Sammler; die Tests injizieren ausschließlich Fake-Ticker."""

import argparse
import json
import re
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import pandas as pd  # type: ignore[import-untyped]

from spikes.yfinance.transport import RequestGate

SOURCE = "Yahoo via yfinance (inoffiziell)"
DEFAULT_TICKERS = "MSFT AAPL GOOGL AMZN NVDA KO COST CAT XOM JNJ V F CRM BRK-B JPM O".split()
ENDPOINTS = (
    "history",
    "splits",
    "dividends",
    "info",
    "income_stmt",
    "quarterly_income_stmt",
    "balance_sheet",
    "quarterly_balance_sheet",
    "cashflow",
    "quarterly_cashflow",
    "recommendations",
    "recommendations_summary",
    "upgrades_downgrades",
    "analyst_price_targets",
    "earnings_estimate",
    "revenue_estimate",
)


def utc_now() -> datetime:
    return datetime.now(UTC)


def date_value(value: Any) -> datetime | None:
    """Keine Zahlen/Perioden wie 0m als Datum interpretieren."""
    if isinstance(value, str) and not re.match(r"^\d{4}-\d{2}-\d{2}", value):
        return None
    if not isinstance(value, (str, datetime)):
        return None
    try:
        stamp = pd.Timestamp(value)
        if pd.isna(stamp):
            return None
        return cast(
            datetime,
            (
                stamp.tz_localize("UTC").to_pydatetime()
                if stamp.tzinfo is None
                else stamp.tz_convert("UTC").to_pydatetime()
            ),
        )
    except (ValueError, TypeError):
        return None


def describe(value: Any) -> dict[str, Any]:
    dates: list[datetime] = []
    fields: dict[str, str] = {}
    if isinstance(value, (pd.DataFrame, pd.Series)):
        frame = value.to_frame() if isinstance(value, pd.Series) else value
        columns = [str(c) for c in frame.columns]
        for column, label in zip(frame.columns, columns, strict=True):
            fields[label] = "leer" if frame[column].dropna().empty else "vorhanden"
        candidates = [*frame.index, *frame.columns]
        for column in frame.columns:
            if str(column).lower() in ("date", "datetime", "gradedate", "asofdate"):
                candidates.extend(frame[column].tolist())
        dates = [d for item in candidates if (d := date_value(item)) is not None]
        rows = len(frame)
        empty = frame.empty or frame.isna().all().all()
    elif isinstance(value, dict):
        columns = list(value)
        rows = len(value)
        empty = not value
        for key, item in value.items():
            fields[key] = "leer" if item is None else "vorhanden"
            if "date" in key.lower() or "time" in key.lower():
                stamp = date_value(item)
                if stamp is None and isinstance(item, (int, float)) and item > 100_000_000:
                    try:
                        stamp = datetime.fromtimestamp(item, UTC)
                    except (ValueError, OverflowError, OSError):
                        pass
                if stamp is not None:
                    dates.append(stamp)
    elif value is None:
        columns, rows, empty = [], 0, False
    else:
        raise TypeError("Unerwarteter Antworttyp")
    return {
        "rows": rows,
        "columns": columns,
        "fields": fields,
        "status": "fehlend" if value is None else "leer" if empty else "vorhanden",
        "oldest_date": min(dates).isoformat() if dates else None,
        "newest_date": max(dates).isoformat() if dates else None,
    }


def retryable(error: Exception) -> bool:
    names = {c.__name__ for c in type(error).__mro__}
    status = getattr(error, "status_code", None)
    response = getattr(error, "response", None)
    return bool(
        status == 429
        or getattr(response, "status_code", None) == 429
        or names.intersection(
            {
                "YFRateLimitError",
                "TimeoutError",
                "ConnectionError",
                "Timeout",
                "RequestException",
                "RequestsError",
            }
        )
    )


def collect(
    out: Path,
    tickers: Sequence[str],
    *,
    ticker_factory: Callable[[str], Any],
    version: str,
    now: Callable[[], datetime] = utc_now,
    monotonic: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    begin_endpoint: Callable[[], None] = lambda: None,
) -> None:
    """Ein neuer Ausgabeordner pro Lauf; keine Überschreibung bestehender Rohbelege."""
    if not tickers or any(
        not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.^=-]{0,31}", t) for t in tickers
    ):
        raise ValueError("Ungültige Tickerliste")
    if len(set(tickers)) != len(tickers):
        raise ValueError("Doppelte Ticker")
    out.mkdir(parents=True, exist_ok=False)
    start = monotonic()
    manifest: dict[str, Any] = {
        "format_version": 1,
        "source": SOURCE,
        "yfinance_version": version,
        "started_at": now().isoformat(),
        "records": [],
        "history_parameters": {
            "period": "1y",
            "interval": "1d",
            "auto_adjust": False,
            "raise_errors": True,
        },
    }
    last_end: float | None = None
    for symbol in tickers:
        ticker = None
        folder = out / symbol
        folder.mkdir()
        for endpoint in ENDPOINTS:
            begin_endpoint()
            record: dict[str, Any] = {
                "ticker": symbol,
                "endpoint": endpoint,
                "source": SOURCE,
                "yfinance_version": version,
                "fehler": False,
                "exception_type": None,
                "attempts": 0,
                "attempt_errors": [],
                "raw_path": None,
                **describe(None),
            }
            endpoint_start = monotonic()
            for attempt in range(2):
                if last_end is not None:
                    sleep(max(0.0, (30.0 if attempt else 1.0) - (monotonic() - last_end)))
                record["fetched_at"] = now().isoformat()
                record["attempts"] += 1
                try:
                    if ticker is None:
                        ticker = ticker_factory(symbol)
                    value = (
                        ticker.history(**manifest["history_parameters"])
                        if endpoint == "history"
                        else getattr(ticker, endpoint)
                    )
                    details = describe(value)
                    is_frame = isinstance(value, (pd.DataFrame, pd.Series))
                    raw = folder / (endpoint + (".csv" if is_frame else ".json"))
                    # Keine Umformung, Index/Spalten/Originaleinheiten erhalten.
                    payload = (
                        value.to_csv()
                        if is_frame
                        else json.dumps(value, ensure_ascii=False, indent=2)
                    )
                    with raw.open("x", encoding="utf-8", newline="") as stream:
                        stream.write(payload)
                    record.update(details, raw_path=raw.relative_to(out).as_posix())
                    record["fehler"] = False
                    record["exception_type"] = None
                    break
                except Exception as error:
                    record["fehler"] = True
                    record["exception_type"] = type(error).__name__
                    record["attempt_errors"].append(type(error).__name__)
                    if attempt or not retryable(error):
                        break
                finally:
                    last_end = monotonic()
            record["duration_seconds"] = monotonic() - endpoint_start
            manifest["records"].append(record)
            # Zwischenstand nach jedem Endpunkt, auch bei späterem Abbruch nutzbar.
            manifest["duration_seconds"] = monotonic() - start
            manifest["error_rate"] = sum(r["fehler"] for r in manifest["records"]) / len(
                manifest["records"]
            )
            (out / "manifest.json").write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
            )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--tickers", nargs="+", default=DEFAULT_TICKERS)
    args = parser.parse_args()
    from curl_cffi import requests

    import yfinance as yf  # type: ignore[import-untyped]

    gate = RequestGate()

    class PacedSession(requests.Session):
        def request(self, method: Any, url: str, *args: Any, **kwargs: Any) -> Any:
            if args:
                raise TypeError("HTTP-Optionen müssen benannt übergeben werden")
            return gate.request(super().request, method, url, **kwargs)

    # yfinance persistiert sonst Cache außerhalb des expliziten Ausgabeordners.
    yf.set_tz_cache_location(str(args.out.resolve() / "cache"))
    yf.config.network.retries = 0
    with PacedSession(impersonate="chrome") as session:
        collect(
            args.out,
            args.tickers,
            ticker_factory=lambda symbol: yf.Ticker(symbol, session=session),
            version=yf.__version__,
            begin_endpoint=gate.begin_endpoint,
        )


if __name__ == "__main__":
    main()
