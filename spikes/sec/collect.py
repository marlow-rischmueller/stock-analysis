"""Expliziter Live-Sammler; Standardbibliothek, keine implizite .env-Suche."""

import argparse
import gzip
import hashlib
import json
import math
import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Never
from urllib.error import HTTPError
from urllib.parse import unquote
from urllib.request import HTTPRedirectHandler, Request, build_opener

from research.config import Settings

SOURCE = "SEC EDGAR"
DEFAULT_TICKERS = "MSFT AAPL GOOGL AMZN NVDA KO COST CAT XOM JNJ V F CRM BRK-B JPM O".split()


class SafeParser(argparse.ArgumentParser):
    def error(self, message: str) -> Never:
        # argparse würde unbekannte Optionen und ungültige Werte wiedergeben.
        self.exit(2, "Ungültige SEC-Argumente; --help zeigt die Syntax.\n")


@dataclass(frozen=True)
class Response:
    status: int
    body: bytes
    content_type: str
    encoding: str = ""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        # Keine Weitergabe des vertraulichen Headers an andere Hosts.
        return None


def http_request(request: Request, timeout: float) -> Response:
    try:
        response = build_opener(NoRedirect()).open(request, timeout=timeout)
    except HTTPError as error:
        response = error
    with response:
        return Response(
            response.code,
            response.read(),
            response.headers.get("Content-Type", ""),
            response.headers.get("Content-Encoding", ""),
        )


def contained(root: Path, relative: str) -> Path:
    target = root / relative
    if not target.resolve().is_relative_to(root.resolve()) or target.is_symlink():
        raise ValueError("Ausgabepfad außerhalb des Zielordners.")
    return target


def decoded(body: bytes, encoding: str) -> bytes:
    return gzip.decompress(body) if encoding.lower() == "gzip" else body


class Collector:
    def __init__(
        self,
        out: Path,
        settings: Settings,
        *,
        http: Callable[[Request, float], Response] = http_request,
        monotonic: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        rate: float | None = None,
    ) -> None:
        self._agent = settings.sec_user_agent()  # Sperre vor Dateizugriff und HTTP.
        self._contact = settings.sec_contact_email.get_secret_value().casefold()
        rate = settings.sec_max_requests_per_second if rate is None else rate
        if not math.isfinite(rate) or not 0 < rate <= 10:
            raise ValueError("SEC-Anfragerate muss größer 0 und höchstens 10 sein.")
        self.interval = 1 / rate
        self.out, self.http, self.clock, self.sleep = out, http, monotonic, sleep
        self.timeout = settings.http_timeout_seconds
        self.last: float | None = None
        self.cooldown = 0.0
        out.mkdir(parents=True, exist_ok=True)
        self.manifest_path = contained(out, "manifest.json")
        self.manifest: dict[str, Any] = (
            json.loads(self.manifest_path.read_text(encoding="utf-8"))
            if self.manifest_path.exists()
            else {"version": 1, "source": SOURCE, "records": []}
        )

    def sensitive(self, value: str) -> bool:
        for _ in range(4):
            if self._contact in value.casefold() or self._agent.casefold() in value.casefold():
                return True
            value = unquote(value)
        return False

    def save_json(self, relative: str, data: Any) -> None:
        text = json.dumps(data, ensure_ascii=False, indent=2)
        if self.sensitive(text):
            raise ValueError("Vertraulicher Inhalt gesperrt.")
        contained(self.out, relative).write_text(text, encoding="utf-8")

    def fetch(self, url: str, relative: str, *, as_json: bool = True) -> Any:
        path = contained(self.out, relative)
        if not re.fullmatch(r"https://(?:data|www)\.sec\.gov/[A-Za-z0-9_./-]+", url):
            raise ValueError("Ungültige SEC-URL.")
        if path.exists():
            record = next(
                (
                    r
                    for r in reversed(self.manifest["records"])
                    if r.get("path") == relative and r.get("error") is None
                ),
                None,
            )
            body = path.read_bytes()
            if record is None or hashlib.sha256(body).hexdigest() != record["sha256"]:
                raise ValueError("Cache ohne passenden Integritätsbeleg.")
            return json.loads(decoded(body, record["content_encoding"])) if as_json else body
        for attempt in range(3):
            if self.last is not None:
                self.sleep(max(0, self.last + max(self.interval, self.cooldown) - self.clock()))
            self.cooldown = 0
            start = self.clock()
            record = dict(
                url=url,
                path=None,
                source=SOURCE,
                attempt=attempt + 1,
                fetched_at=datetime.now(UTC).isoformat(),
                status=None,
                content_type=None,
                content_encoding=None,
                size=0,
                sha256=None,
                error="Transportfehler",
            )
            retry = False
            value = None
            try:
                response = self.http(
                    Request(
                        url,
                        headers={
                            "User-Agent": self._agent,
                            "Accept-Encoding": "gzip",
                        },
                    ),
                    self.timeout,
                )
                record.update(status=response.status, size=len(response.body))
                retry = response.status in (403, 429) or 500 <= response.status <= 599
                self.cooldown = 10 * (2**attempt) if retry else 0
                payload = decoded(response.body, response.encoding)
                # Auch Antwort-Echos und Server-Fehlerseiten können Header enthalten.
                texts = [
                    payload.decode(enc, errors="replace")
                    for enc in ("utf-8", "utf-16-le", "utf-16-be")
                ]
                if any(
                    self.sensitive(t) for t in [*texts, response.content_type, response.encoding]
                ):
                    record["error"] = "Vertraulicher Antwortinhalt gesperrt"
                else:
                    record.update(
                        content_type=response.content_type,
                        content_encoding=response.encoding,
                        sha256=hashlib.sha256(response.body).hexdigest(),
                    )
                    # Fehlerantworten ebenfalls unverändert als Beleg sichern.
                    raw_name = (
                        relative
                        if response.status == 200
                        else f"{relative}.http-{len(self.manifest['records'])}"
                    )
                    raw = contained(self.out, raw_name)
                    raw.parent.mkdir(parents=True, exist_ok=True)
                    with raw.open("xb") as stream:
                        stream.write(response.body)
                    record["path"] = raw_name
                    record["error"] = None if response.status == 200 else "HTTP-Fehler"
                    if response.status == 200:
                        value = json.loads(payload) if as_json else payload
            except Exception:
                # Fremde Exceptions/URLs/Headers niemals formatieren oder verketten.
                record["error"] = "Abruf oder Antwortverarbeitung fehlgeschlagen"
            self.last = self.clock()
            record["duration_seconds"] = self.last - start
            self.manifest["records"].append(record)
            self.save_json("manifest.json", self.manifest)
            if not retry or attempt == 2:
                return value
        return None


def collect(
    out: Path, tickers: Sequence[str], settings: Settings, *, filings: int = 2, **options: Any
) -> None:
    if filings < 0 or not tickers or any(t not in DEFAULT_TICKERS for t in tickers):
        raise ValueError("Nur die freigegebene Testliste und nichtnegative Filing-Zahl erlaubt.")
    client = Collector(out, settings, **options)
    mapping = client.fetch("https://www.sec.gov/files/company_tickers.json", "company_tickers.json")
    if mapping is None:
        return
    results: list[dict[str, Any]] = []
    for ticker in dict.fromkeys(tickers):
        matches = [v for v in mapping.values() if v["ticker"] == ticker]
        if len(matches) != 1:
            results.append(dict(ticker=ticker, error="Ticker nicht eindeutig gefunden"))
            continue
        cik = int(matches[0]["cik_str"])
        results.append(
            dict(
                ticker=ticker,
                cik=cik,
                sec_ticker=matches[0]["ticker"],
                share_classes=sorted(
                    v["ticker"] for v in mapping.values() if int(v["cik_str"]) == cik
                ),
            )
        )
        submissions = client.fetch(
            f"https://data.sec.gov/submissions/CIK{cik:010d}.json", f"{ticker}/submissions.json"
        )
        client.fetch(
            f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json",
            f"{ticker}/companyfacts.json",
        )
        if submissions is None or not filings:
            continue
        recent = submissions.get("filings", {}).get("recent", {})
        selected = sorted(
            (i for i, form in enumerate(recent.get("form", [])) if form in ("10-K", "10-Q")),
            key=lambda i: recent["filingDate"][i],
            reverse=True,
        )[:filings]
        for i in selected:
            accession, doc = recent["accessionNumber"][i], recent["primaryDocument"][i]
            if not re.fullmatch(r"\d{10}-\d{2}-\d{6}", accession) or not re.fullmatch(
                r"[A-Za-z0-9_.-]+\.html?", doc
            ):
                continue
            client.fetch(
                f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/{doc}",
                f"{ticker}/filings/{accession}/{doc}",
                as_json=False,
            )
    client.save_json("mapping.json", results)


def main() -> None:
    parser = SafeParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--tickers", nargs="+", default=DEFAULT_TICKERS)
    parser.add_argument("--filings", type=int, default=2)
    args = parser.parse_args()
    failed = False
    try:
        collect(args.out, args.tickers, Settings(_env_file=args.env_file), filings=args.filings)
    except Exception:
        failed = True
    if failed:
        parser.exit(1, "SEC-Lauf abgebrochen: Kontakt, Konfiguration oder Archiv prüfen.\n")


if __name__ == "__main__":
    main()
