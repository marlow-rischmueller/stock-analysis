"""Begrenzt auch die internen Cookie-/Crumb-/Daten-Anfragen von yfinance."""

import time
from collections.abc import Callable
from typing import Any


class RequestGate:
    def __init__(
        self,
        *,
        monotonic: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.monotonic = monotonic
        self.sleep = sleep
        self.last_end: float | None = None
        self.cooldown = 1.0
        self.failures: dict[tuple[str, str], int] = {}

    def begin_endpoint(self) -> None:
        self.failures.clear()

    def request(self, request: Callable[..., Any], method: str, url: str, **kwargs: Any) -> Any:
        key = method, url
        if self.failures.get(key, 0) >= 2:
            raise RuntimeError("HTTP-Wiederholungsbudget ausgeschöpft")
        if self.last_end is not None:
            self.sleep(max(0.0, self.cooldown - (self.monotonic() - self.last_end)))
        self.cooldown = 1.0
        try:
            response = request(method, url, **kwargs)
            if response.status_code == 429:
                self.failures[key] = self.failures.get(key, 0) + 1
                self.cooldown = 30.0
            return response
        except Exception:
            self.failures[key] = self.failures.get(key, 0) + 1
            self.cooldown = 30.0
            raise
        finally:
            self.last_end = self.monotonic()
