"""M2.14b3: the same capture-time boundaries through storage, service and HTTP."""

from datetime import UTC, date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from research.api import Services, create_app
from research.domain import IssuerCikLink, PriceBasis, Security
from research.services import (
    CompanyNotFound,
    SecurityNotFound,
    company_overview,
    find_security,
    security_prices,
)
from research.storage import DuckDBRepository, WriterService

from .conftest import LOOPBACK, FakeIr, FakeJobs, make_company, make_fact

P = "/api/v1"
CUTOFF = datetime(2026, 8, 1, 23, 59, 59, 999999, tzinfo=UTC)
SECOND = timedelta(seconds=1)
OFFSET = timezone(timedelta(hours=5, minutes=30))
COMPANY = make_company()
ANCHOR = make_company("anchor", cik="42", lei=None)
SECURITY = Security(
    id="candidate", company_id=ANCHOR.id, share_class="common", trading_currency="USD"
)
KNOWN_SECURITY = Security(
    id="known-security", company_id=COMPANY.id, share_class="common", trading_currency="USD"
)
BASIS = PriceBasis.UNADJUSTED


@pytest.fixture(
    params=[
        pytest.param((CUTOFF - SECOND, CUTOFF, True), id="older"),
        pytest.param((CUTOFF, CUTOFF, True), id="equal"),
        pytest.param((CUTOFF + SECOND, CUTOFF, False), id="later-one-second"),
        pytest.param((CUTOFF, CUTOFF.astimezone(OFFSET), True), id="offset-equal"),
        pytest.param((CUTOFF + SECOND, CUTOFF.astimezone(OFFSET), False), id="offset-later"),
        pytest.param((None, CUTOFF, False), id="legacy-null"),
    ]
)
def scenario(tmp_path, request):
    captured, cutoff, visible = request.param
    with WriterService(tmp_path / "master.duckdb") as writer:
        now = CUTOFF - timedelta(days=1)
        repo = DuckDBRepository(writer, clock=lambda: now)
        repo.write_batch(
            [
                ANCHOR,
                KNOWN_SECURITY,
                IssuerCikLink(
                    issuer_id=ANCHOR.id,
                    cik=COMPANY.cik,
                    valid_from=date(2000, 1, 1),
                    origin="official_filing",
                    evidence="fixture",
                ),
                make_fact(),
            ]
        )
        if captured is None:
            with writer._cursor() as db:
                db.execute(
                    "INSERT INTO company (id, name, cik, reporting_currency, lei, sector) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    [
                        COMPANY.id,
                        COMPANY.name,
                        COMPANY.cik,
                        COMPANY.reporting_currency,
                        COMPANY.lei,
                        COMPANY.sector,
                    ],
                )
                db.execute(
                    "INSERT INTO security (id, company_id, share_class, trading_currency) "
                    "VALUES (?, ?, ?, ?)",
                    [
                        SECURITY.id,
                        SECURITY.company_id,
                        SECURITY.share_class,
                        SECURITY.trading_currency,
                    ],
                )
        else:
            now = captured.astimezone(OFFSET)
            repo.write_batch([COMPANY, SECURITY])
        yield repo, cutoff, visible


def test_repository_matrix(scenario):
    repo, cutoff, visible = scenario
    assert repo.companies(as_of=cutoff) == ((ANCHOR, COMPANY) if visible else (ANCHOR,))
    assert repo.securities(ANCHOR.id, as_of=cutoff) == ((SECURITY,) if visible else ())
    assert repo.companies() == (ANCHOR, COMPANY)
    assert repo.securities(ANCHOR.id) == (SECURITY,)
    with pytest.raises(ValueError, match="timezone-aware"):
        repo.companies(as_of=cutoff.replace(tzinfo=None))
    with pytest.raises(ValueError, match="timezone-aware"):
        repo.securities(ANCHOR.id, as_of=cutoff.replace(tzinfo=None))


def test_overview_company_and_security_matrix(scenario):
    repo, cutoff, visible = scenario
    anchor = company_overview(repo, ANCHOR.id, cutoff)
    assert (anchor.security_id, anchor.security_note) == (
        (SECURITY.id, None) if visible else (None, "no_security")
    )
    assert sum(series.fact_count for series in anchor.series) == int(visible)
    if visible:
        assert company_overview(repo, COMPANY.id, cutoff).security_id == KNOWN_SECURITY.id
        assert (
            company_overview(repo, ANCHOR.id, cutoff, security_id=SECURITY.id).security_id
            == SECURITY.id
        )
    else:
        with pytest.raises(CompanyNotFound):
            company_overview(repo, COMPANY.id, cutoff)
        with pytest.raises(SecurityNotFound):
            company_overview(repo, ANCHOR.id, cutoff, security_id=SECURITY.id)


@pytest.mark.parametrize("security", [SECURITY, KNOWN_SECURITY], ids=["security", "parent"])
def test_security_lookup_and_prices_matrix(scenario, security):
    repo, cutoff, visible = scenario
    assert find_security(repo, security.id) == security
    if visible:
        assert find_security(repo, security.id, as_of=cutoff) == security
        assert security_prices(repo, security.id, cutoff, basis=BASIS) == ()
    else:
        with pytest.raises(SecurityNotFound):
            find_security(repo, security.id, as_of=cutoff)
        with pytest.raises(SecurityNotFound):
            security_prices(repo, security.id, cutoff, basis=BASIS)


@pytest.mark.parametrize(
    "path,params,error",
    [
        (f"/companies/{COMPANY.id}/facts", {}, "company_not_found"),
        (f"/companies/{COMPANY.id}/quality", {}, "company_not_found"),
        (
            f"/securities/{SECURITY.id}/prices",
            {"basis": BASIS},
            "security_not_found",
        ),
        (
            f"/securities/{KNOWN_SECURITY.id}/prices",
            {"basis": BASIS},
            "security_not_found",
        ),
        (f"/companies/{COMPANY.id}/ir-sources", {"mode": "as_known_at"}, "company_not_found"),
        (f"/companies/{COMPANY.id}/ir-sources", {"mode": "as_valid_on"}, "company_not_found"),
    ],
)
def test_api_as_of_matrix(scenario, path, params, error):
    repo, cutoff, visible = scenario
    services = Services(
        repository=repo, jobs=FakeJobs(), ir=FakeIr(), clock=lambda: CUTOFF + SECOND
    )
    if path.endswith("/ir-sources"):
        # E91: day includes its entire UTC day, even for an equivalent offset instant.
        query = params | {"day": cutoff.astimezone(UTC).date().isoformat()}
    else:
        query = params | {"as_of": cutoff.isoformat()}
    with TestClient(create_app(services), base_url=LOOPBACK) as client:
        response = client.get(P + path, params=query)
        assert response.status_code == (200 if visible else 404)
        if not visible:
            assert response.json()["error"]["code"] == error


@pytest.mark.parametrize(
    "path,params",
    [
        (f"/companies/{COMPANY.id}/facts", {}),
        (f"/companies/{COMPANY.id}/quality", {}),
        (f"/securities/{SECURITY.id}/prices", {"basis": BASIS}),
        (f"/companies/{COMPANY.id}/ir-sources", {}),
    ],
)
def test_default_cutoff_uses_the_api_clock(scenario, path, params):
    repo, _, visible = scenario
    services = Services(repository=repo, jobs=FakeJobs(), ir=FakeIr(), clock=lambda: CUTOFF)
    with TestClient(create_app(services), base_url=LOOPBACK) as client:
        assert client.get(P + path, params=params).status_code == (200 if visible else 404)


def test_api_current_lists_and_quality_security_selection(scenario):
    repo, cutoff, visible = scenario
    services = Services(repository=repo, jobs=FakeJobs(), ir=FakeIr(), clock=lambda: CUTOFF)
    with TestClient(create_app(services), base_url=LOOPBACK) as client:
        assert [c["id"] for c in client.get(P + "/companies").json()["items"]] == [
            ANCHOR.id,
            COMPANY.id,
        ]
        assert client.get(f"{P}/companies/{COMPANY.id}").status_code == 200
        assert [
            s["id"] for s in client.get(f"{P}/companies/{ANCHOR.id}/securities").json()["items"]
        ] == [SECURITY.id]
        response = client.get(
            f"{P}/companies/{ANCHOR.id}/quality", params={"as_of": cutoff.isoformat()}
        )
        assert response.status_code == 200
        result = response.json()
        assert result["security_id"] == (SECURITY.id if visible else None)
        assert sum(series["fact_count"] for series in result["series"]) == int(visible)
