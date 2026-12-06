"""Provider-neutral response boundary; yfinance is imported only by the live source."""

import logging
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Protocol


class PriceError(Exception):
    """Generic, credential-free provider failure."""


@dataclass(frozen=True)
class PriceResponse:
    body: bytes  # CSV with original index and columns, before numeric normalization.
    metadata: Mapping[str, Any]
    library_version: str


class PriceSource(Protocol):
    def history(self, ticker: str, start: date, end: date) -> PriceResponse: ...
    def splits(self, ticker: str, start: date, end: date) -> PriceResponse: ...
    def dividends(self, ticker: str, start: date, end: date) -> PriceResponse: ...


def retryable(error: Exception) -> bool:
    return (
        getattr(error, "status_code", None) == 429
        or getattr(getattr(error, "response", None), "status_code", None) == 429
        or bool(
            {cls.__name__ for cls in type(error).__mro__}
            & {
                "YFRateLimitError",
                "TimeoutError",
                "ConnectionError",
                "Timeout",
                "RequestException",
                "RequestsError",
                "OSError",
            }
        )
    )


class RateLimiter:
    """Serialized request starts, including cookie/crumb requests and cooldowns."""

    def __init__(
        self,
        interval: float = 1.0,
        cooldown: float = 30.0,
        *,
        monotonic: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not (interval >= 1 and cooldown >= 30):
            raise ValueError("Minimum interval is 1s; minimum cooldown is 30s")
        self.interval = interval
        self.cooldown = cooldown
        self._now = monotonic
        self._sleep = sleep
        self._next = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            delay = max(0.0, self._next - self._now())
            if delay:
                self._sleep(delay)
            self._next = self._now() + self.interval

    def backoff(self) -> None:
        with self._lock:
            self._next = max(self._next, self._now() + self.cooldown)


PROCESS_LIMITER = RateLimiter()
_SOURCE_LOCK = threading.Lock()  # yfinance's shared singleton/session is not isolated.


@contextmanager
def _quiet_yfinance() -> Iterator[None]:
    """Suppress provider messages only during the serialized adapter call, then restore."""
    logger = logging.getLogger("yfinance")
    loggers = [
        logger,
        *(
            item
            for name, item in logging.Logger.manager.loggerDict.items()
            if name.startswith("yfinance.") and isinstance(item, logging.Logger)
        ),
    ]
    states = [(item, item.disabled, item.level) for item in loggers]
    try:
        for item in loggers:
            item.disabled = True
            item.setLevel(logging.CRITICAL + 1)
        yield
    finally:
        for item, disabled, level in states:
            item.disabled = disabled
            item.setLevel(level)


class HttpGate:
    """No internal HTTP retry after a transient failure within one source attempt."""

    def __init__(self, limiter: RateLimiter = PROCESS_LIMITER) -> None:
        self.limiter = limiter
        self.failed = False

    def request(self, request: Callable[..., Any], method: Any, url: str, **kwargs: Any) -> Any:
        if self.failed:
            raise ConnectionError("Yahoo request attempt exhausted")
        self.limiter.wait()
        try:
            result = request(method, url, **kwargs)
            if result.status_code == 429:
                self.failed = True
                self.limiter.backoff()
            return result
        except Exception as error:
            if retryable(error):
                self.failed = True
                self.limiter.backoff()
            raise


class YahooPriceSource:
    """Explicit live boundary; construction performs no import, IO or network call."""

    def __init__(self, *, cache_dir: Path, limiter: RateLimiter = PROCESS_LIMITER) -> None:
        self.cache_dir = cache_dir
        self.limiter = limiter

    def _fetch(self, ticker: str, start: date, end: date) -> PriceResponse:
        import yfinance as yf  # type: ignore[import-untyped]
        from curl_cffi import requests

        gate = HttpGate(self.limiter)

        class PacedSession(requests.Session):
            def request(self, method: Any, url: str, *args: Any, **kwargs: Any) -> Any:
                if args:
                    raise PriceError("Named HTTP options required")
                return gate.request(super().request, method, url, **kwargs)

        with _SOURCE_LOCK, _quiet_yfinance():
            yf.config.network.retries = 0
            yf.set_tz_cache_location(str(self.cache_dir))
            # curl_cffi TLS impersonation does not start a browser.
            with PacedSession(impersonate="chrome") as session:
                instrument = yf.Ticker(ticker, session=session)
                frame = instrument.history(
                    start=start.isoformat(),
                    end=end.isoformat(),
                    interval="1d",
                    auto_adjust=False,
                    actions=True,
                    repair=False,
                    raise_errors=True,
                )
                if gate.failed:
                    raise ConnectionError("Yahoo request attempt exhausted")
                metadata = instrument.get_history_metadata()
                # Read only scalar metadata; enumerating lazy tradingPeriods can fetch intraday.
                selected = {
                    key: metadata.get(key)
                    for key in ("currency", "exchangeName", "exchangeTimezoneName")
                }
                return PriceResponse(frame.to_csv().encode("utf-8"), selected, yf.__version__)

    def history(self, ticker: str, start: date, end: date) -> PriceResponse:
        return self._fetch(ticker, start, end)

    def splits(self, ticker: str, start: date, end: date) -> PriceResponse:
        # Range-bound history exposes the unmodified action column and its evidence.
        return self._fetch(ticker, start, end)

    def dividends(self, ticker: str, start: date, end: date) -> PriceResponse:
        return self._fetch(ticker, start, end)
