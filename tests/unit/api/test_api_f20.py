"""F20 (M2.8 review notes): discriminating fixtures, extreme as-of, naive clock, HEAD.

Every field gets a value that differs from all other fields, so swapped or constant
mappings fail. All values are hand specified.
"""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from research.api import Services, create_app
from research.ir import IrCoverage, IrCoverageStatus, IrQueryMode

from .conftest import (
    LOOPBACK,
    NOW,
    POST_HEADERS,
    FakeIr,
    FakeJobs,
    FakeRepository,
    make_company,
    make_fact,
    make_ir,
)

P = "/api/v1"
COVERAGE_DAY = date(2024, 2, 29)  # deliberately not the requested day


class DistinctIr(FakeIr):
    def coverage(self, company_id, day, *, mode):
        self.calls.append(("coverage", company_id, day, mode))
        return IrCoverage(
            company_id=company_id,
            day=COVERAGE_DAY,
            status=IrCoverageStatus.UNVERIFIED_ONLY,
            source_count=7,
            mode=IrQueryMode.AS_VALID_ON,
            retroactive_count=3,
            retroactively_removed_count=5,
        )


EPS = make_fact(
    concept="EarningsPerShareDiluted",
    value=Decimal("2.75"),
    unit="CHF/shares",
    currency="CHF",
    period_start=date(2025, 4, 1),
    period_end=date(2025, 6, 30),
    fiscal_period="Q2",
)
SOURCE = make_ir(
    url="https://ir.example.org/feed",
    kind="sitemap",
    valid_from=date(2025, 2, 3),
    valid_to=date(2025, 12, 31),
    note="Quelle A geprueft",
    mode=IrQueryMode.AS_VALID_ON,
    retroactive=False,
)


def _client(repository=None, ir=None, clock=lambda: NOW, jobs=None):
    services = Services(
        repository=repository or FakeRepository([make_company()], [EPS]),
        jobs=jobs or FakeJobs(),
        ir=ir or DistinctIr([SOURCE]),
        clock=clock,
    )
    return TestClient(create_app(services), base_url=LOOPBACK)


# --- discriminating fixtures (6 surviving mutations) -----------------------------------------


@pytest.mark.parametrize("host", ["LOCALHOST", "LocalHost:8000", "LOCALHOST:65535"])
def test_host_check_is_case_insensitive(host):
    with _client() as client:
        assert client.get(f"{P}/health", headers={"Host": host}).status_code == 200


def test_fact_unit_and_currency_are_mapped_separately():
    with _client() as client:
        (item,) = client.get(f"{P}/companies/c-a/facts").json()["items"]
    assert (item["unit"], item["currency"]) == ("CHF/shares", "CHF")
    assert item["value"] == "2.75"
    assert (item["period_start"], item["period_end"]) == ("2025-04-01", "2025-06-30")


def test_ir_source_item_is_mapped_field_by_field():
    with _client() as client:
        body = client.get(f"{P}/companies/c-a/ir-sources", params={"day": "2025-06-01"}).json()
    assert body["mode"] == "as_known_at" and body["day"] == "2025-06-01"
    assert body["items"] == [
        {
            "company_id": "c-a",
            "url": "https://ir.example.org/feed",
            "kind": "sitemap",
            "status": "verified",
            "origin": "sec_filing",
            "origin_reference": "0000000004-25-000004",
            "valid_from": "2025-02-03",
            "valid_to": "2025-12-31",
            "verified_at": "2025-10-30T12:00:00.123456Z",
            "verified_by": "manual",
            "note": "Quelle A geprueft",
            "recorded_at": "2025-10-30T12:00:00.123456Z",
            "mode": "as_valid_on",  # the item's own mode, not the query mode
            "retroactive": False,
        }
    ]
    assert body["coverage"] == {
        "company_id": "c-a",
        "day": "2024-02-29",  # from the coverage object, not the requested day
        "status": "unverified_only",
        "source_count": 7,
        "mode": "as_valid_on",
        "retroactive_count": 3,
        "retroactively_removed_count": 5,
    }


# --- extreme as_of / day: 422 instead of 500 -------------------------------------------------


@pytest.mark.parametrize(
    "as_of",
    [
        "9999-12-31T23:59:59-00:01",  # UTC would be year 10000
        "0001-01-01T00:00:00+00:01",  # UTC would be year 0
    ],
)
def test_as_of_outside_the_utc_range_is_422(as_of):
    with _client() as client:
        response = client.get(f"{P}/companies/c-a/facts", params={"as_of": as_of})
    assert response.status_code == 422
    assert response.json() == {
        "error": {"code": "invalid_request", "message": "Invalid request parameters."}
    }
    assert as_of not in response.text


@pytest.mark.parametrize("as_of", ["0001-01-01T00:00:00Z", "2026-12-10T09:30:00Z"])
def test_as_of_at_the_limits_is_accepted(as_of):
    with _client() as client:
        response = client.get(f"{P}/companies/c-a/facts", params={"as_of": as_of})
    assert response.status_code == 200
    assert datetime.fromisoformat(response.json()["as_of"]) == datetime.fromisoformat(as_of)


@pytest.mark.parametrize(
    "as_of",
    [
        "2026-12-10T09:30:00.000001Z",  # clock 2026-12-08 09:30 UTC + 2 days + 1 microsecond
        "2026-12-10T10:30:00.000001+01:00",
        "9999-12-31T23:59:59Z",
    ],
)
def test_as_of_more_than_two_days_after_the_clock_is_422(as_of):
    with _client() as client:
        response = client.get(f"{P}/companies/c-a/facts", params={"as_of": as_of})
    assert response.status_code == 422
    assert response.json() == {
        "error": {"code": "invalid_request", "message": "Invalid request parameters."}
    }


def test_ir_day_needs_a_following_day():
    # E91: the as-of day ends at the following day 00:00 UTC, so 9999-12-31 has no end.
    with _client() as client:
        assert (
            client.get(f"{P}/companies/c-a/ir-sources", params={"day": "9999-12-31"}).status_code
            == 422
        )
        assert (
            client.get(f"{P}/companies/c-a/ir-sources", params={"day": "9999-12-30"}).status_code
            == 200
        )


# --- naive clock: error instead of silent local time -----------------------------------------


def test_naive_clock_fails_instead_of_assuming_local_time():
    jobs = FakeJobs()
    naive = datetime(2026, 12, 8, 9, 30)
    with _client(clock=lambda: naive, jobs=jobs) as client:
        for path in ("/companies/c-a/facts", "/companies/c-a/ir-sources"):
            response = client.get(f"{P}{path}")
            assert response.status_code == 500, path
            assert response.json()["error"]["code"] == "internal_error"
        approve = client.post(f"{P}/mass-intake/approve", headers=POST_HEADERS)
        assert approve.status_code == 500
        # an explicit as_of is checked against the clock (future bound), so it fails too
        explicit = client.get(f"{P}/companies/c-a/facts", params={"as_of": "2026-01-01T00:00:00Z"})
        assert explicit.status_code == 500
    assert jobs.calls == []


def test_aware_clock_with_offset_reaches_jobs_unchanged():
    jobs = FakeJobs()
    with _client(jobs=jobs) as client:
        assert client.post(f"{P}/mass-intake/approve", headers=POST_HEADERS).status_code == 200
    assert jobs.calls == [("approve", NOW)]
    assert NOW.tzinfo is UTC


# --- HEAD: documented as not supported (405) -------------------------------------------------


@pytest.mark.parametrize("path", ["/health", "/companies", "/companies/c-a/facts"])
def test_head_is_method_not_allowed_with_contract_header(path):
    with _client() as client:
        response = client.head(f"{P}{path}")
    assert response.status_code == 405
    assert response.headers["X-API-Contract-Version"] == "1.1.0"


def test_options_is_method_not_allowed_with_generic_error():
    with _client() as client:
        response = client.options(f"{P}/health")
    assert response.status_code == 405
    assert response.json() == {
        "error": {"code": "method_not_allowed", "message": "Method not allowed."}
    }


def test_head_with_foreign_host_is_rejected_first():
    with _client() as client:
        response = client.head(f"{P}/health", headers={"Host": "evil.example"})
    assert response.status_code == 400
