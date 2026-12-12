"""M2.8 integration: the API on a temporary DuckDB with the real services."""

from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient

from research.api import Services, create_app
from research.domain import SourceSnapshot
from research.ir import IrRegistry, IrSource
from research.jobs import Company as JobCompany
from research.jobs import JobRequest, JobStore
from research.storage import DuckDBRepository, WriterService

from .conftest import LOOPBACK, NOW, POST_HEADERS, STAMP, make_company, make_fact

P = "/api/v1"
URL = "https://investor.example.com/rss"


@pytest.fixture
def real_client(tmp_path):
    with WriterService(tmp_path / "api.duckdb") as writer:
        repository = DuckDBRepository(writer, clock=lambda: datetime(2025, 1, 1, tzinfo=UTC))
        repository.write_batch(
            [
                make_company(),
                SourceSnapshot(
                    id="snap-1",
                    provider="sec",
                    endpoint="https://example.invalid/facts",
                    fetched_at=STAMP,
                    sha256="ab" * 32,
                    byte_count=2,
                    raw_path="raw/ab/cd/placeholder",
                    status="success",
                ),
                make_fact(),
            ]
        )
        registry = IrRegistry(writer)
        registry.add(
            IrSource(
                company_id="c-a",
                url=URL,
                kind="rss",
                status="verified",
                origin="manual",
                valid_from=date(2025, 1, 1),
                verified_at=datetime(2025, 1, 2, tzinfo=UTC),
                verified_by="manual",
                note="manuell geprueft",
                recorded_at=datetime(2025, 1, 2, tzinfo=UTC),
            )
        )
        store = JobStore(writer)
        store.set_company(JobCompany(id="MSFT", ticker="MSFT"))
        store.enqueue(
            [
                JobRequest(
                    kind="prices", key="MSFT", company_id="MSFT", provider="fake", next_run=NOW
                )
            ]
        )
        services = Services(repository=repository, jobs=store, ir=registry, clock=lambda: NOW)
        with TestClient(create_app(services), base_url=LOOPBACK) as client:
            yield client


def test_real_services_end_to_end(real_client):
    assert [c["id"] for c in real_client.get(f"{P}/companies").json()["items"]] == ["c-a"]
    facts = real_client.get(f"{P}/companies/c-a/facts").json()["items"]
    assert [(f["concept"], f["value"]) for f in facts] == [("Revenues", "1000.50")]
    before = real_client.get(
        f"{P}/companies/c-a/facts", params={"as_of": "2025-10-01T00:00:00Z"}
    ).json()
    assert before["items"] == []  # filed 2025-10-30: unknown on 2025-10-01
    ir = real_client.get(f"{P}/companies/c-a/ir-sources", params={"day": "2025-06-01"}).json()
    assert [s["url"] for s in ir["items"]] == [URL]
    assert ir["coverage"]["status"] == "verified" and ir["coverage"]["source_count"] == 1
    jobs = real_client.get(f"{P}/jobs").json()["items"]
    assert [(j["kind"], j["key"], j["status"]) for j in jobs] == [("prices", "MSFT", "queued")]
    status = real_client.get(f"{P}/jobs/status", params={"kind": "prices", "key": "MSFT"})
    assert status.json()["status"] == "queued"


def test_real_mass_intake_roundtrip(real_client):
    assert real_client.get(f"{P}/mass-intake").json() == {"approved": False, "changed_at": None}
    approved = real_client.post(f"{P}/mass-intake/approve", headers=POST_HEADERS).json()
    assert approved == {"approved": True, "changed_at": "2026-12-08T09:30:00Z"}
    revoked = real_client.post(f"{P}/mass-intake/revoke", headers=POST_HEADERS).json()
    assert revoked["approved"] is False and revoked["changed_at"] == "2026-12-08T09:30:00Z"
