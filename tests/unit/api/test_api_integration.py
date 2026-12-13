"""M2.8 integration: the API on a temporary DuckDB with the real services."""

from datetime import UTC, date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from research.api import Services, create_app
from research.domain import IssuerCikLink, SourceSnapshot
from research.ir import IrRegistry, IrSource
from research.jobs import Company as JobCompany
from research.jobs import JobRequest, JobStore
from research.storage import DuckDBRepository, WriterService

from .conftest import LOOPBACK, NOW, POST_HEADERS, STAMP, make_company, make_fact

P = "/api/v1"
URL = "https://investor.example.com/rss"


@pytest.mark.parametrize("with_section", [False, True], ids=["master", "series"])
def test_facts_and_quality_see_correction_only_from_its_retrieval(tmp_path, with_section):
    observed = STAMP + timedelta(days=10, microseconds=19)
    original = make_fact(value="100")
    correction = make_fact(
        value="-110",
        provenance=original.provenance.model_copy(
            update={"snapshot_id": "correction", "retrieved_at": observed}
        ),
    )
    with WriterService(tmp_path / "correction.duckdb") as writer:
        repository = DuckDBRepository(writer, clock=lambda: STAMP)
        company = make_company()
        repository.write_batch([company, original, correction, make_fact(concept="Assets")])
        if with_section:
            repository.put(
                IssuerCikLink(
                    issuer_id=company.id,
                    cik=company.cik,
                    valid_from=date(2025, 1, 1),
                    origin="manual_confirmed",
                    evidence="Fixture",
                )
            )
        services = Services(
            repository=repository, jobs=JobStore(writer), ir=IrRegistry(writer), clock=lambda: NOW
        )
        with TestClient(create_app(services), base_url=LOOPBACK) as client:
            for delta, expected in [(-1, "100"), (0, "-110"), (1, "-110"), (None, "-110")]:
                params = {}
                if delta is not None:
                    cutoff = (observed + timedelta(microseconds=delta)).astimezone(
                        timezone(timedelta(hours=5, minutes=30))
                    )
                    params["as_of"] = cutoff.isoformat()
                base = f"{P}/companies/{company.id}"
                response = client.get(f"{base}/facts", params=params | {"concept": "Revenues"})
                assert response.status_code == 200
                assert [item["value"] for item in response.json()["items"]] == [expected]
                quality = client.get(f"{base}/quality", params=params)
                assert quality.status_code == 200
                negative = [
                    f for f in quality.json()["quality"]["findings"] if f["rule_id"] == "negative"
                ]
                assert bool(negative) == (expected == "-110")
                if negative:
                    assert {p["snapshot_id"] for f in negative for p in f["provenance"]} == {
                        "correction"
                    }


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
