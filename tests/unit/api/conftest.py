"""Fakes and fixtures for the API tests; all values are hand specified, no real data."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from research.api import Services, create_app
from research.domain import Company, FinancialFact, Provenance, facts_as_of
from research.ir import IrCoverage, IrCoverageStatus, IrQueryMode, IrSourceOnDay
from research.jobs import Job, JobStatus, JobType, MassIntakeStatus

NOW = datetime(2026, 12, 8, 9, 30, tzinfo=UTC)
STAMP = datetime(2025, 10, 30, 12, 0, 0, 123456, tzinfo=UTC)
LOOPBACK = "http://127.0.0.1:8000"
POST_HEADERS = {"X-Requested-With": "research-ui"}
NEXT = datetime(2026, 12, 9, 22, 5, tzinfo=UTC)
RETRIEVED = datetime(2025, 11, 2, 8, 15, 30, 654321, tzinfo=UTC)
PROV_FILED = datetime(2025, 10, 29, 11, 0, tzinfo=UTC)
SECRET = "placeholder-contact@example.invalid"


def make_company(company_id="c-a", **changes):
    return Company.model_validate(
        dict(
            id=company_id,
            name="Alpha Corp",
            cik="0000000900",
            reporting_currency="USD",
            lei="5493001KJTIIGC8Y1R12",
            sector="Technology",
        )
        | changes
    )


def make_fact(**changes):
    return FinancialFact.model_validate(
        dict(
            company_id="c-a",
            taxonomy="us-gaap",
            concept="Revenues",
            value=Decimal("1000.50"),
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
                snapshot_id="snap-1",
                provider="sec",
                original_field="Revenues",
                retrieved_at=RETRIEVED,
                accession="0000000003-25-000003",
                filed_at=PROV_FILED,
            ),
        )
        | changes
    )


def make_ir(url="https://investor.example.com/rss", **changes):
    return IrSourceOnDay.model_validate(
        dict(
            company_id="c-a",
            url=url,
            kind="rss",
            status="verified",
            origin="sec_filing",
            valid_from=date(2025, 1, 1),
            verified_at=STAMP,
            verified_by="manual",
            note="manuell geprueft",
            recorded_at=STAMP,
            origin_reference="0000000004-25-000004",
            mode=IrQueryMode.AS_KNOWN_AT,
        )
        | changes
    )


class FakeRepository:
    def __init__(self, companies=(), facts=()):
        self._companies = tuple(companies)
        self._facts = tuple(facts)
        self.as_of_calls = []

    def companies(self, *, as_of=None):
        return self._companies

    def issuer_cik_links(self, issuer_id):
        return ()

    def issuer_cik_links_for_cik(self, cik):
        return ()

    def facts(self, company_id):
        return tuple(f for f in self._facts if f.company_id == company_id)

    def facts_as_of(self, company_id, as_of, concepts=None, *, include_revisions=False):
        self.as_of_calls.append((company_id, as_of, concepts))
        candidates = [
            f for f in self.facts(company_id) if concepts is None or f.concept in concepts
        ]
        if include_revisions:
            return tuple(
                f for f in candidates if max(f.filed_at, f.provenance.retrieved_at) <= as_of
            )
        return facts_as_of(candidates, as_of)


class FakeIr:
    def __init__(self, sources=()):
        self.sources = tuple(sources)
        self.calls = []

    def active_sources(self, company_id, day, *, include_unverified=False, mode):
        self.calls.append(("active", company_id, day, include_unverified, mode))
        return self.sources

    def coverage(self, company_id, day, *, mode):
        self.calls.append(("coverage", company_id, day, mode))
        return IrCoverage(
            company_id=company_id,
            day=day,
            status=IrCoverageStatus.VERIFIED,
            source_count=len(self.sources),
            mode=mode,
            retroactive_count=sum(s.retroactive for s in self.sources),
            retroactively_removed_count=2,
        )


class FakeJobs:
    def __init__(self, jobs=()):
        self._jobs = tuple(jobs)
        self.approved = None
        self.calls = []

    def jobs(self):
        return self._jobs

    def status(self, kind, key):
        self.calls.append(("status", kind, key))
        return JobStatus(
            kind=JobType(kind),
            key=key,
            status="failed",
            last_attempt=NOW,
            last_success=STAMP,
            next_run=NEXT,
            error="provider_circuit",
        )

    def mass_intake(self):
        return MassIntakeStatus(approved=bool(self.approved), changed_at=None)

    def approve_mass_intake(self, now):
        self.calls.append(("approve", now))
        self.approved = True

    def revoke_mass_intake(self, now):
        self.calls.append(("revoke", now))
        self.approved = False


def make_job(**changes):
    return Job.model_validate(
        dict(
            id="job-1",
            kind="prices",
            key="MSFT",
            company_id="c-a",
            provider="fake",
            priority=3,
            next_run=NOW,
            trigger="schedule",
            status="failed",
            attempts=2,
            last_success=STAMP,
            last_attempt=NOW,
            error="transient",
        )
        | changes
    )


@pytest.fixture
def repository():
    return FakeRepository(
        companies=[make_company(), make_company("c-b", name="Beta Inc", cik="0000000901")],
        facts=[
            make_fact(),
            make_fact(concept="NetIncomeLoss", value=Decimal("0.00000001234567890123")),
            make_fact(
                concept="Assets",
                value={"reason": "not_reported"},
                filed_at=datetime(2026, 1, 5, tzinfo=UTC),
            ),
        ],
    )


@pytest.fixture
def ir():
    return FakeIr([make_ir(retroactive=True)])


@pytest.fixture
def jobs():
    return FakeJobs([make_job()])


@pytest.fixture
def services(repository, ir, jobs):
    return Services(repository=repository, jobs=jobs, ir=ir, clock=lambda: NOW)


@pytest.fixture
def client(services):
    with TestClient(create_app(services), base_url=LOOPBACK) as test_client:
        yield test_client
