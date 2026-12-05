"""Pure submissions parsing, including metadata for explicitly requested shards."""

import json
import re
from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass
from datetime import UTC, date, datetime

from pydantic import ValidationError

from research.domain import Filing

from .errors import SecError
from .tickers import normalize_cik

DEFAULT_FORMS = frozenset(
    {"10-K", "10-Q", "8-K", "20-F", "6-K", "10-K/A", "10-Q/A", "8-K/A", "20-F/A", "6-K/A"}
)


@dataclass(frozen=True)
class SubmissionsResult:
    filings: tuple[Filing, ...]
    shards: tuple[str, ...]
    skipped: dict[str, int]


def filed_timestamp(value: str) -> datetime:
    # SEC date-only publication information is represented at 00:00 UTC.
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def parse_submissions(
    body: bytes, cik: str, *, forms: Collection[str] = DEFAULT_FORMS
) -> SubmissionsResult:
    failed = False
    try:
        data = json.loads(body)
        if "cik" in data and normalize_cik(str(data["cik"])) != normalize_cik(cik):
            raise ValueError
        recent = data.get("filings", {}).get("recent", data)
        shards = tuple(
            f["name"]
            for f in data.get("filings", {}).get("files", [])
            if re.fullmatch(r"CIK[0-9]{10}-submissions-[0-9]+\.json", f.get("name", ""))
        )
        accessions = recent.get("accessionNumber", [])
    except (ValueError, TypeError, AttributeError, KeyError):
        failed = True
    if failed:
        raise SecError("Invalid SEC submissions")
    filings = []
    skipped: Counter[str] = Counter()
    cik = normalize_cik(cik)
    for i, accession in enumerate(accessions):
        try:
            form = recent["form"][i]
            if form not in forms:
                continue
            document = recent["primaryDocument"][i]
            if not re.fullmatch(r"[A-Za-z0-9_.-]+", document) or document in {".", ".."}:
                raise ValueError
            accepted = recent.get("acceptanceDateTime", [])
            stamp = accepted[i] if i < len(accepted) and accepted[i] else recent["filingDate"][i]
            filings.append(
                Filing(
                    accession=accession,
                    cik=cik,
                    form=form,
                    period_end=date.fromisoformat(recent["reportDate"][i]),
                    filed_at=filed_timestamp(stamp),
                    primary_document=document,
                    url=f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/"
                    f"{accession.replace('-', '')}/{document}",
                )
            )
        except (ValueError, KeyError, IndexError, TypeError, ValidationError):
            skipped["invalid_filing"] += 1
    return SubmissionsResult(tuple(filings), shards, dict(skipped))
