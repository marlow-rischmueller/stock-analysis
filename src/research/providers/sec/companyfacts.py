"""Exact original companyfacts; no tag, period, revision or value normalisation."""

import json
from collections import Counter
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import ValidationError

from research.domain import FinancialFact, Provenance, Provider, SourceSnapshot

from .errors import SecError
from .submissions import filed_timestamp


@dataclass(frozen=True)
class FactsResult:
    facts: tuple[FinancialFact, ...]
    skipped: dict[str, int]


def parse_companyfacts(body: bytes, company_id: str, snapshot: SourceSnapshot) -> FactsResult:
    failed = False
    try:
        data = json.loads(body, parse_float=Decimal, parse_int=Decimal)
        taxonomies = data["facts"]
        if not isinstance(taxonomies, dict):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        failed = True
    if failed:
        raise SecError("Invalid SEC companyfacts")
    facts = []
    skipped: Counter[str] = Counter()
    for taxonomy, concepts in taxonomies.items():
        for concept, details in concepts.items():
            for unit, rows in details.get("units", {}).items():
                for row in rows:
                    reason = _skip_reason(row)
                    if reason:
                        skipped[reason] += 1
                        continue
                    try:
                        fy = row["fy"]
                        if not isinstance(fy, Decimal) or fy != fy.to_integral_value():
                            raise ValueError
                        filed = filed_timestamp(row["filed"])
                        currency = unit.split("/")[0] if unit not in {"shares", "pure"} else None
                        facts.append(
                            FinancialFact(
                                company_id=company_id,
                                taxonomy=taxonomy,
                                concept=concept,
                                value=row["val"],
                                unit=unit,
                                currency=currency,
                                period_start=date.fromisoformat(row["start"])
                                if row.get("start")
                                else None,
                                period_end=date.fromisoformat(row["end"]),
                                fiscal_year=int(fy),
                                fiscal_period=row["fp"],
                                form=row["form"],
                                accession=row["accn"],
                                filed_at=filed,
                                provenance=Provenance(
                                    snapshot_id=snapshot.id,
                                    provider=Provider.SEC,
                                    original_field=f"{taxonomy}:{concept}/{unit}",
                                    retrieved_at=snapshot.fetched_at,
                                    accession=row["accn"],
                                    filed_at=filed,
                                ),
                            )
                        )
                    except (ValueError, KeyError, TypeError, ValidationError):
                        skipped["invalid_fact"] += 1
    return FactsResult(tuple(facts), dict(skipped))


def _skip_reason(row: dict[str, Any]) -> str | None:
    if row.get("fy") is None:
        return "missing_fy"
    if row.get("fp") is None:
        return "missing_fp"
    if row["fp"] not in {"FY", "Q1", "Q2", "Q3", "Q4"}:
        return "unsupported_fp"
    return None
