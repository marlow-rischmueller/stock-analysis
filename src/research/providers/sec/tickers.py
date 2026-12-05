"""Pure ticker lookup; aliases do not merge separate share classes."""

import json
from dataclasses import dataclass

from .errors import SecError


def normalize_ticker(ticker: str) -> str:
    return ticker.strip().upper().replace(".", "-")


def normalize_cik(cik: str) -> str:
    if not cik.isascii() or not cik.isdigit() or not 1 <= len(cik) <= 10:
        raise SecError("Invalid CIK")
    return cik.zfill(10)


@dataclass(frozen=True)
class TickerMapping:
    entries: tuple[tuple[str, str, str], ...]

    def resolve(self, ticker: str) -> str | None:
        return next(
            (cik for symbol, cik, _ in self.entries if symbol == normalize_ticker(ticker)), None
        )

    def tickers_for(self, cik: str) -> tuple[str, ...]:
        return tuple(t for t, c, _ in self.entries if c == normalize_cik(cik))


def parse_tickers(body: bytes) -> TickerMapping:
    entries = []
    failed = False
    try:
        for row in json.loads(body).values():
            entries.append(
                (
                    normalize_ticker(row["ticker"]),
                    normalize_cik(str(row["cik_str"])),
                    str(row["title"]),
                )
            )
    except (ValueError, KeyError, TypeError, AttributeError):
        failed = True
    if failed:
        raise SecError("Invalid SEC ticker mapping")
    return TickerMapping(tuple(entries))
