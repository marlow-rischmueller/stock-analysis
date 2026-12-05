"""Synthetic storage contracts; expected values are hand specified."""

from datetime import UTC, date, datetime

import pytest

from research.domain import FinancialFact, Provenance
from research.storage import DuckDBRepository, WriterService

STAMP = datetime(2025, 10, 30, 12, 0, 0, 123456, tzinfo=UTC)


def make_fact(**changes):
    return FinancialFact.model_validate(
        dict(
            company_id="company",
            taxonomy="us-gaap",
            concept="Revenues",
            value="123.4500",
            unit="USD",
            currency="USD",
            period_start=date(2025, 1, 1),
            period_end=date(2025, 9, 30),
            fiscal_year=2025,
            fiscal_period="Q3",
            form="10-Q",
            accession="0000000001-25-000001",
            filed_at=STAMP,
            provenance=Provenance(
                snapshot_id="snapshot",
                provider="sec",
                original_field="Revenues",
                retrieved_at=STAMP,
            ),
        )
        | changes
    )


@pytest.fixture
def repository(tmp_path):
    with WriterService(tmp_path / "research.duckdb") as writer:
        yield DuckDBRepository(writer)
