"""Shared IR test helpers: synthetic companies (M2.18c: add requires a known company)."""

from research.domain.models import Company
from research.storage import DuckDBRepository, WriterService

# Every company id used by the IR tests; synthetic CIKs, no real issuers.
TEST_COMPANIES = ("company-1", "company-2", "c-a", "c-b")


def seed_companies(writer: WriterService, *ids: str) -> None:
    """Insert synthetic companies (default: TEST_COMPANIES) through the repository."""
    chosen = ids or TEST_COMPANIES
    DuckDBRepository(writer).write_batch(
        Company(
            id=company_id, name=f"Test {company_id}", cik=f"{index:010d}", reporting_currency="USD"
        )
        for index, company_id in enumerate(chosen, start=900)
    )
