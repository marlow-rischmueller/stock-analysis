"""M2.8 endpoints: hand specified responses of the read-only API on /api/v1."""

from datetime import UTC, date, datetime, timedelta, timezone

from fastapi.testclient import TestClient

from research.api import API_CONTRACT_VERSION, Services, create_app
from research.ir import IrQueryMode

from .conftest import LOOPBACK, NOW, POST_HEADERS, PROV_FILED, RETRIEVED, STAMP

P = "/api/v1"


def test_health_has_exactly_status_and_versions_and_header(client):
    response = client.get(f"{P}/health")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"status", "contract_version", "software_version"}
    assert body["status"] == "ok"
    assert body["contract_version"] == "1.1.0" == API_CONTRACT_VERSION
    assert isinstance(body["software_version"], str) and body["software_version"]
    assert response.headers["X-API-Contract-Version"] == "1.1.0"


def test_companies_list_and_detail(client):
    body = client.get(f"{P}/companies").json()
    assert [c["id"] for c in body["items"]] == ["c-a", "c-b"]
    assert body["items"][0] == {
        "id": "c-a",
        "name": "Alpha Corp",
        "cik": "0000000900",
        "reporting_currency": "USD",
        "lei": "5493001KJTIIGC8Y1R12",
        "sector": "Technology",
    }
    detail = client.get(f"{P}/companies/c-b")
    assert detail.status_code == 200
    assert detail.json()["name"] == "Beta Inc"
    assert detail.headers["X-API-Contract-Version"] == "1.1.0"


def test_unknown_company_is_404_with_generic_error_on_every_company_route(client):
    for path in ("", "/facts", "/ir-sources"):
        response = client.get(f"{P}/companies/nope{path}")
        assert response.status_code == 404
        assert response.json() == {
            "error": {"code": "company_not_found", "message": "Company not found."}
        }
        assert response.headers["X-API-Contract-Version"] == "1.1.0"


def test_facts_decimal_as_exact_string_and_utc_timestamps(client):
    body = client.get(f"{P}/companies/c-a/facts").json()
    assert body["company_id"] == "c-a"
    # B1: no history in 1.0.0; default point in time is the injected clock
    assert datetime.fromisoformat(body["as_of"]) == NOW
    by_concept = {f["concept"]: f for f in body["items"]}
    assert set(by_concept) == {"Revenues", "NetIncomeLoss", "Assets"}
    revenues = by_concept["Revenues"]
    assert revenues["value"] == "1000.50"
    assert revenues["missing_reason"] is None
    # fixed notation, never exponent form or float rounding
    assert by_concept["NetIncomeLoss"]["value"] == "0.00000001234567890123"
    assert by_concept["Assets"]["value"] is None
    assert by_concept["Assets"]["missing_reason"] == "not_reported"
    filed = datetime.fromisoformat(revenues["filed_at"])
    assert filed == STAMP and filed.utcoffset() is not None  # microseconds kept
    prov = revenues["provenance"]
    assert prov["snapshot_id"] == "snap-1" and prov["provider"] == "sec"
    assert prov["original_field"] == "Revenues"
    assert datetime.fromisoformat(prov["retrieved_at"]) == RETRIEVED  # != filed_at
    assert prov["accession"] == "0000000003-25-000003"
    assert datetime.fromisoformat(prov["filed_at"]) == PROV_FILED
    assert revenues["accession"] == "0000000001-25-000001"
    assert (revenues["fiscal_year"], revenues["fiscal_period"]) == (2025, "Q3")
    assert revenues["period_start"] == "2025-01-01" and revenues["period_end"] == "2025-09-30"


def test_facts_without_as_of_use_clock_and_pass_concept_filter(client, repository):
    body = client.get(f"{P}/companies/c-a/facts", params={"concept": "Assets"}).json()
    assert [f["concept"] for f in body["items"]] == ["Assets"]
    assert body["items"][0]["missing_reason"] == "not_reported"
    # B1: always the point-in-time query, filter delegated, never the revision history
    assert repository.as_of_calls == [("c-a", NOW, ["Assets"])]
    client.get(f"{P}/companies/c-a/facts")
    assert repository.as_of_calls[-1] == ("c-a", NOW, None)


def test_facts_as_of_uses_point_in_time_query(client, repository):
    response = client.get(
        f"{P}/companies/c-a/facts",
        params={"as_of": "2025-12-31T00:00:00Z", "concept": "Revenues"},
    )
    assert response.status_code == 200
    assert repository.as_of_calls == [("c-a", datetime(2025, 12, 31, tzinfo=UTC), ["Revenues"])]
    body = response.json()
    assert datetime.fromisoformat(body["as_of"]) == datetime(2025, 12, 31, tzinfo=UTC)
    assert [f["concept"] for f in body["items"]] == ["Revenues"]
    # later-filed fact (Assets, 2026-01-05) is not known on 2025-12-31 without a filter either
    body = client.get(f"{P}/companies/c-a/facts", params={"as_of": "2025-12-31T00:00:00Z"}).json()
    assert sorted(f["concept"] for f in body["items"]) == ["NetIncomeLoss", "Revenues"]
    assert repository.as_of_calls[-1][2] is None


def test_ir_sources_defaults_known_mode_and_clock_day(client, ir):
    body = client.get(f"{P}/companies/c-a/ir-sources").json()
    assert ir.calls[0] == ("active", "c-a", date(2026, 12, 8), False, IrQueryMode.AS_KNOWN_AT)
    assert body["company_id"] == "c-a"
    assert body["mode"] == "as_known_at"
    assert body["day"] == "2026-12-08"


def test_ir_sources_valid_mode_passes_retroactive_and_coverage(client, ir):
    response = client.get(
        f"{P}/companies/c-a/ir-sources",
        params={"day": "2025-06-01", "mode": "as_valid_on", "include_unverified": "true"},
    )
    assert response.status_code == 200
    assert ir.calls[0] == ("active", "c-a", date(2025, 6, 1), True, IrQueryMode.AS_VALID_ON)
    body = response.json()
    assert body["mode"] == "as_valid_on" and body["day"] == "2025-06-01"
    item = body["items"][0]
    assert item["url"] == "https://investor.example.com/rss"
    assert item["retroactive"] is True and item["mode"] == "as_known_at"
    assert item["status"] == "verified" and item["verified_by"] == "manual"
    assert item["origin"] == "sec_filing" and item["origin_reference"] == "0000000004-25-000004"
    assert datetime.fromisoformat(item["verified_at"]) == STAMP
    assert item["valid_from"] == "2025-01-01" and item["valid_to"] is None
    assert datetime.fromisoformat(item["recorded_at"]) == STAMP
    assert body["coverage"] == {
        "company_id": "c-a",
        "day": "2025-06-01",
        "status": "verified",
        "source_count": 1,
        "mode": "as_valid_on",
        "retroactive_count": 1,
        "retroactively_removed_count": 2,
    }


def test_jobs_list_status_and_mass_intake_status(client, jobs):
    items = client.get(f"{P}/jobs").json()["items"]
    assert items == [
        {
            "id": "job-1",
            "kind": "prices",
            "key": "MSFT",
            "company_id": "c-a",
            "provider": "fake",
            "priority": 3,
            "next_run": "2026-12-08T09:30:00Z",
            "trigger": "schedule",
            "status": "failed",
            "attempts": 2,
            "last_attempt": "2026-12-08T09:30:00Z",
            "last_success": "2025-10-30T12:00:00.123456Z",
            "error": "transient",
        }
    ]
    status = client.get(f"{P}/jobs/status", params={"kind": "prices", "key": "MSFT"})
    assert status.json() == {
        "kind": "prices",
        "key": "MSFT",
        "status": "failed",
        "last_attempt": "2026-12-08T09:30:00Z",
        "last_success": "2025-10-30T12:00:00.123456Z",
        "next_run": "2026-12-09T22:05:00Z",
        "error": "provider_circuit",
    }
    assert client.get(f"{P}/mass-intake").json() == {"approved": False, "changed_at": None}


def test_mass_intake_approve_and_revoke_use_injected_clock(client, jobs):
    approved = client.post(f"{P}/mass-intake/approve", headers=POST_HEADERS)
    assert approved.status_code == 200
    assert approved.json() == {"approved": True, "changed_at": None}
    assert jobs.calls[-1] == ("approve", NOW)
    revoked = client.post(f"{P}/mass-intake/revoke", headers=POST_HEADERS, json={})
    assert revoked.status_code == 200
    assert revoked.json()["approved"] is False
    assert jobs.calls[-1] == ("revoke", NOW)


def test_invalid_parameters_are_422_without_echo(client):
    bad = "not-a-date-zzz"
    for path, params in (
        ("/companies/c-a/facts", {"as_of": bad}),
        ("/companies/c-a/facts", {"as_of": "2025-12-31T00:00:00"}),  # naive: no zone
        ("/companies/c-a/ir-sources", {"day": bad}),
        ("/companies/c-a/ir-sources", {"mode": bad}),
        ("/jobs/status", {"kind": bad, "key": "x"}),
        ("/jobs/status", {"kind": "prices"}),
    ):
        response = client.get(f"{P}{path}", params=params)
        assert response.status_code == 422, (path, params)
        assert response.json()["error"]["code"] == "invalid_request"
        assert bad not in response.text


def test_default_day_and_as_of_are_utc_even_for_offset_clock(repository, ir, jobs):
    # 2026-12-08 23:30 at UTC-05:00 is 2026-12-09 04:30 UTC (E91: day in UTC)
    late = datetime(2026, 12, 8, 23, 30, tzinfo=timezone(timedelta(hours=-5)))
    services = Services(repository=repository, jobs=jobs, ir=ir, clock=lambda: late)
    with TestClient(create_app(services), base_url=LOOPBACK) as client:
        body = client.get(f"{P}/companies/c-a/ir-sources").json()
        client.get(f"{P}/companies/c-a/facts")
    assert body["day"] == "2026-12-09"
    assert ir.calls[0][2] == date(2026, 12, 9)
    assert repository.as_of_calls[-1][1] == datetime(2026, 12, 9, 4, 30, tzinfo=UTC)
