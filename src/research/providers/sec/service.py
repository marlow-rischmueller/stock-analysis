"""Explicit, single-company ingest; one WriterService transaction via Repository."""

import json
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from decimal import Decimal

from research.domain import Company, Filing, Security, SourceSnapshot, TickerAssignment
from research.storage import StorageModel

from .client import SecClient, SecResponse
from .companyfacts import FactsResult, parse_companyfacts
from .errors import SecError
from .submissions import DEFAULT_FORMS, parse_submissions
from .tickers import normalize_cik, normalize_ticker, parse_tickers

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"


@dataclass(frozen=True)
class IngestResult:
    cik: str
    filings: tuple[Filing, ...]
    facts: FactsResult
    gaps: tuple[str, ...]
    skipped_filings: int


class SecIngestService:
    def __init__(self, client: SecClient) -> None:
        self.client = client

    def ingest(
        self,
        identifier: str,
        *,
        offline: bool = False,
        include_historical: bool = False,
        forms: Collection[str] = DEFAULT_FORMS,
        company: Company | None = None,
        securities: Sequence[Security] = (),
        assignments: Sequence[TickerAssignment] = (),
    ) -> IngestResult:
        snapshots: list[SourceSnapshot] = []
        mapping_response = self.client.fetch(TICKERS_URL, offline=offline, snapshots=snapshots)
        mapping = parse_tickers(mapping_response.body)
        cik = (
            normalize_cik(identifier)
            if identifier.isascii() and identifier.isdigit()
            else mapping.resolve(identifier)
        )
        if cik is None:
            raise SecError("Unknown SEC ticker")
        company_id = f"sec:{cik}"
        if company is not None:
            if company.cik != cik:
                raise SecError("Company CIK does not match SEC source")
            company_id = company.id
        if any(s.company_id != company_id for s in securities):
            raise SecError("Security does not match company")
        security_ids = {s.id for s in securities}
        known_tickers = set(mapping.tickers_for(cik))
        if any(
            a.security_id not in security_ids or normalize_ticker(a.ticker) not in known_tickers
            for a in assignments
        ):
            raise SecError("Ticker assignment does not match SEC source")
        submissions = self.client.fetch(
            f"https://data.sec.gov/submissions/CIK{cik}.json", offline=offline, snapshots=snapshots
        )
        parsed = parse_submissions(submissions.body, cik, forms=forms)
        filings = list(parsed.filings)
        skipped = sum(parsed.skipped.values())
        if include_historical:
            for name in parsed.shards:
                response = self.client.fetch(
                    f"https://data.sec.gov/submissions/{name}", offline=offline, snapshots=snapshots
                )
                historical = parse_submissions(response.body, cik, forms=forms)
                filings.extend(historical.filings)
                skipped += sum(historical.skipped.values())
        facts_response = self.client.fetch(
            f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json",
            offline=offline,
            snapshots=snapshots,
        )
        self._validate_companyfacts_cik(facts_response.body, cik)
        facts = parse_companyfacts(facts_response.body, company_id, facts_response.snapshot)
        models: list[StorageModel] = [*snapshots]
        gaps = []
        if company is not None:
            models.append(company)
        else:
            gaps.append("Company omitted: SEC does not establish reporting currency")
        if not securities or not assignments:
            gaps.append("Security/ticker history incomplete: explicit source evidence required")
        models.extend(securities)
        models.extend(assignments)
        models.extend(filings)
        models.extend(facts.facts)
        self.client.repository.write_batch(models)
        return IngestResult(cik, tuple(filings), facts, tuple(gaps), skipped)

    @staticmethod
    def _validate_companyfacts_cik(body: bytes, cik: str) -> None:
        valid = False
        try:
            data = json.loads(body, parse_float=Decimal, parse_int=Decimal)
            valid = normalize_cik(str(data["cik"])) == cik
        except (ValueError, KeyError, TypeError):
            pass
        if not valid:
            raise SecError("SEC companyfacts CIK does not match company")

    def download_document(
        self, filing: Filing, *, ticker: str, test_list: Collection[str], offline: bool = False
    ) -> SecResponse:
        if normalize_ticker(ticker) not in {normalize_ticker(t) for t in test_list}:
            raise SecError("Document download requires test-list membership")
        expected = (
            f"https://www.sec.gov/Archives/edgar/data/{int(filing.cik)}/"
            f"{filing.accession.replace('-', '')}/{filing.primary_document}"
        )
        if filing.url != expected:
            raise SecError("Filing URL does not match SEC metadata")
        mapping = parse_tickers(self.client.fetch(TICKERS_URL, offline=offline).body)
        if mapping.resolve(ticker) != filing.cik:
            raise SecError("Document ticker does not match filing CIK")
        return self.client.fetch(filing.url, offline=offline)
