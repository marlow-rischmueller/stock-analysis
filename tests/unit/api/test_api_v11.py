"""M2.19 API 1.1.0: securities, prices and quality on a temporary DuckDB (hand values).

XOM pattern as in tests/unit/services: comparability evidence recorded 2026-11-03 21:00 UTC.
"""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from research.api import Services, create_app
from research.domain import (
    Company,
    CorporateAction,
    FinancialFact,
    HistoryContinuity,
    IssuerCikLink,
    PriceBar,
    PriceBasis,
    Provenance,
    Security,
)
from research.storage import DuckDBRepository, WriterService

from .conftest import LOOPBACK, NOW, FakeIr, FakeJobs

P = "/api/v1"
OLD = "0000034088"
NEW = "0002115436"
CHANGE = date(2026, 7, 1)
T_CHANGE = datetime(2026, 7, 1, 21, tzinfo=UTC)
T_EVIDENCE = datetime(2026, 11, 3, 21, tzinfo=UTC)


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


def fact(company_id, cik, start, end, value, filed, fp, form="10-Q"):
    accession = f"{cik}-{filed.year % 100:02d}-{filed.month:06d}"
    when = datetime(filed.year, filed.month, filed.day, 21, tzinfo=UTC)
    return FinancialFact(
        company_id=company_id,
        taxonomy="us-gaap",
        concept="Revenues",
        value=Decimal(value),
        unit="USD",
        currency="USD",
        period_start=start,
        period_end=end,
        fiscal_year=end.year,
        fiscal_period=fp,
        form=form,
        accession=accession,
        filed_at=when,
        provenance=Provenance(
            snapshot_id=f"snapshot-{cik}",
            provider="sec",
            original_field="us-gaap:Revenues/USD",
            retrieved_at=when,
            accession=accession,
            filed_at=when,
        ),
    )


D = date
FACTS = (
    fact(f"sec:{OLD}", OLD, D(2025, 1, 1), D(2025, 12, 31), 400, D(2026, 2, 20), "FY", "10-K"),
    fact(f"sec:{OLD}", OLD, D(2026, 1, 1), D(2026, 3, 31), 105, D(2026, 5, 1), "Q1"),
    fact("xom", NEW, D(2026, 4, 1), D(2026, 6, 30), 110, D(2026, 8, 4), "Q2"),
)
OLD_SECTION = IssuerCikLink(
    issuer_id="xom",
    cik=OLD,
    valid_from=D(1990, 1, 1),
    valid_to=CHANGE,
    origin="official_filing",
    evidence="8-K12B",
)
NEW_SECTION = IssuerCikLink(
    issuer_id="xom", cik=NEW, valid_from=CHANGE, origin="official_filing", evidence="8-K12B"
)
BRIDGE = HistoryContinuity(
    from_issuer_id="xom",
    from_cik=OLD,
    to_issuer_id="xom",
    to_cik=NEW,
    comparable=True,
    same_reporting_entity=True,
    no_structural_break=True,
    reason="Redomiciliation 1:1",
    evidence="10-Q Q3/2026 Note 1",
)
COMMON = Security(
    id="xom-common",
    company_id="xom",
    share_class="common",
    trading_currency="USD",
    isin="US30231G1022",
    mic="XNYS",
)
RETRIEVED = datetime(2026, 9, 29, 22, 15, 30, 250000, tzinfo=UTC)


def bar(day, close, retrieved=RETRIEVED, basis=PriceBasis.UNADJUSTED, **changes):
    values = dict(
        security_id="xom-common",
        trading_day=day,
        open=Decimal("10.5"),
        high=Decimal("11.75"),
        low=Decimal("9.25"),
        close=Decimal(close),
        volume=4321,
        price_basis=basis,
        currency="USD",
        delayed=True,
        provenance=Provenance(
            snapshot_id="prices-1",
            provider="yfinance",
            original_field="Close",
            retrieved_at=retrieved,
        ),
    )
    return PriceBar.model_validate(values | changes)


BARS = (
    bar(D(2026, 9, 28), "1E+1"),
    bar(D(2026, 9, 29), "10.00000012"),
    bar(D(2026, 9, 30), "10.25", retrieved=datetime(2026, 10, 1, 9, tzinfo=UTC)),
    bar(D(2026, 9, 28), "5", basis=PriceBasis.SPLIT_AND_DIVIDEND_ADJUSTED),
)
EARLY_BAR = bar(
    D(2026, 9, 30),
    "11",
    provenance=BARS[0].provenance.model_copy(update={"snapshot_id": "early-prices"}),
)


@pytest.fixture
def setup(tmp_path):
    with WriterService(tmp_path / "api.duckdb") as writer:
        clock = Clock(T_CHANGE)
        repository = DuckDBRepository(writer, clock=clock)
        repository.write_batch(
            [
                Company(id="xom", name="Exxon-like", cik=NEW, reporting_currency="USD"),
                Company(id="empty", name="Empty Inc", cik="0000000321", reporting_currency="USD"),
                COMMON,
                OLD_SECTION,
                NEW_SECTION,
                *FACTS,
                *BARS,
            ]
        )
        clock.now = T_EVIDENCE
        repository.put(BRIDGE)
        services = Services(repository=repository, jobs=FakeJobs(), ir=FakeIr(), clock=lambda: NOW)
        with TestClient(create_app(services), base_url=LOOPBACK) as client:
            yield client, writer


@pytest.fixture
def client(setup):
    return setup[0]


# --- securities ------------------------------------------------------------------------------


def test_securities_of_company(client):
    response = client.get(f"{P}/companies/xom/securities")
    assert response.status_code == 200
    assert response.headers["X-API-Contract-Version"] == "1.1.1"
    assert response.json() == {
        "company_id": "xom",
        "items": [
            {
                "id": "xom-common",
                "company_id": "xom",
                "share_class": "common",
                "trading_currency": "USD",
                "isin": "US30231G1022",
                "mic": "XNYS",
            }
        ],
    }
    assert client.get(f"{P}/companies/empty/securities").json()["items"] == []


@pytest.mark.parametrize("path", ["/securities", "/quality"])
def test_unknown_company_is_404(client, path):
    response = client.get(f"{P}/companies/nope{path}")
    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "company_not_found", "message": "Company not found."}
    }


# --- prices ----------------------------------------------------------------------------------


def test_prices_as_of_with_exact_decimal_strings_and_provenance(client):
    response = client.get(
        f"{P}/securities/xom-common/prices",
        params={"basis": "unadjusted", "as_of": "2026-09-30T23:59:59Z"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["security_id"] == "xom-common"
    assert body["basis"] == "unadjusted"
    assert datetime.fromisoformat(body["as_of"]) == datetime(2026, 9, 30, 23, 59, 59, tzinfo=UTC)
    assert (body["from_day"], body["to_day"]) == (None, None)
    # 09-30 retrieved 10-01: unknown on 09-30; adjusted bar never mixed in
    assert [i["trading_day"] for i in body["items"]] == ["2026-09-28", "2026-09-29"]
    assert body["items"][0] == {
        "security_id": "xom-common",
        "trading_day": "2026-09-28",
        "open": "10.5",
        "high": "11.75",
        "low": "9.25",
        "close": "10",  # 1E+1 in fixed notation
        "volume": 4321,
        "price_basis": "unadjusted",
        "currency": "USD",
        "delayed": True,
        "provenance": {
            "snapshot_id": "prices-1",
            "provider": "yfinance",
            "original_field": "Close",
            "retrieved_at": "2026-09-29T22:15:30.250000Z",
            "accession": None,
            "filed_at": None,
        },
    }
    assert body["items"][1]["close"] == "10.00000012"


def test_prices_exclude_day_after_utc_cutoff_even_if_retrieved(setup):
    client, writer = setup
    repository = DuckDBRepository(writer)
    repository.put(EARLY_BAR)
    response = client.get(
        f"{P}/securities/xom-common/prices",
        params={"basis": "unadjusted", "as_of": "2026-09-30T00:15:30.250000+02:00"},
    )
    assert response.status_code == 200
    assert [item["trading_day"] for item in response.json()["items"]] == [
        "2026-09-28",
        "2026-09-29",
    ]


def test_prices_default_as_of_is_clock_and_day_range_is_inclusive(client):
    body = client.get(
        f"{P}/securities/xom-common/prices",
        params={"basis": "unadjusted", "from": "2026-09-29", "to": "2026-09-30"},
    ).json()
    assert datetime.fromisoformat(body["as_of"]) == NOW
    assert (body["from_day"], body["to_day"]) == ("2026-09-29", "2026-09-30")
    assert [(i["trading_day"], i["close"]) for i in body["items"]] == [
        ("2026-09-29", "10.00000012"),
        ("2026-09-30", "10.25"),
    ]
    adjusted = client.get(
        f"{P}/securities/xom-common/prices", params={"basis": "split_and_dividend_adjusted"}
    ).json()
    assert [(i["trading_day"], i["close"], i["price_basis"]) for i in adjusted["items"]] == [
        ("2026-09-28", "5", "split_and_dividend_adjusted")
    ]


@pytest.mark.parametrize(
    "params",
    [
        {},  # basis is mandatory (explicit price basis)
        {"basis": "adjusted"},
        {"basis": "unadjusted", "from": "2026-09-30", "to": "2026-09-29"},
        {"basis": "unadjusted", "as_of": "2026-09-30T12:00:00"},
        {"basis": "unadjusted", "as_of": "9999-12-31T23:59:59-00:01"},
        {"basis": "unadjusted", "as_of": "2026-12-10T09:30:00.000001Z"},
    ],
)
def test_invalid_price_parameters_are_422(client, params):
    response = client.get(f"{P}/securities/xom-common/prices", params=params)
    assert response.status_code == 422, params
    assert response.json()["error"]["code"] == "invalid_request"


def test_prices_as_of_two_days_after_the_clock_is_accepted(client):
    response = client.get(
        f"{P}/securities/xom-common/prices",
        params={"basis": "unadjusted", "as_of": "2026-12-10T09:30:00Z"},
    )
    assert response.status_code == 200


def test_unknown_security_is_404(client):
    response = client.get(f"{P}/securities/nope/prices", params={"basis": "unadjusted"})
    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "security_not_found", "message": "Security not found."}
    }


# --- quality ---------------------------------------------------------------------------------


def test_quality_overview_counts_only_market_events_visible_at_cutoff(setup):
    client, writer = setup
    repository = DuckDBRepository(writer)
    before = CorporateAction(
        security_id=COMMON.id,
        ex_date=D(2026, 9, 28),
        kind="cash_dividend",
        dividend=Decimal("0.5"),
        currency="USD",
        provenance=BARS[0].provenance,
    )
    on_day = before.model_copy(update={"ex_date": D(2026, 9, 29)})
    repository.write_batch([before, on_day])
    url = f"{P}/companies/xom/quality"
    params = {"as_of": "2026-09-29T22:15:30.250000Z"}
    baseline = client.get(url, params=params)
    assert baseline.status_code == 200
    assert baseline.json()["quality"] is not None

    repository.write_batch([EARLY_BAR, before.model_copy(update={"ex_date": D(2026, 9, 30)})])
    response = client.get(url, params=params)
    assert response.status_code == 200
    body = response.json()
    assert body["quality"] == baseline.json()["quality"]
    assert (body["price_count"], body["action_count"]) == (2, 2)


@pytest.mark.parametrize("params", [{}, {"as_of": "2026-10-01T22:00:00Z"}])
def test_quality_counts_same_gap_fact_from_two_filings_once(tmp_path, params):
    first = fact("xom", OLD, D(2025, 1, 1), D(2025, 12, 31), 400, D(2026, 8, 4), "FY")
    second = fact("xom", OLD, D(2025, 1, 1), D(2025, 12, 31), 400, D(2026, 9, 4), "FY")
    resumed = IssuerCikLink(
        issuer_id="xom",
        cik=OLD,
        valid_from=D(2026, 10, 1),
        origin="manual_confirmed",
        evidence="CIK resumed in October",
    )
    with WriterService(tmp_path / "gap.duckdb") as writer:
        repository = DuckDBRepository(writer, clock=lambda: T_CHANGE)
        repository.write_batch(
            [
                Company(id="xom", name="Exxon-like", cik=OLD, reporting_currency="USD"),
                OLD_SECTION,
                resumed,
                first,
                second,
            ]
        )
        services = Services(repository=repository, jobs=FakeJobs(), ir=FakeIr(), clock=lambda: NOW)
        with TestClient(create_app(services), base_url=LOOPBACK) as client:
            response = client.get(f"{P}/companies/xom/quality", params=params)
    assert response.status_code == 200
    assert response.json()["unassigned_fact_count"] == 1


def test_quality_before_confirmation_shows_break_and_current_series(client):
    response = client.get(f"{P}/companies/xom/quality", params={"as_of": "2026-09-30T23:59:59Z"})
    assert response.status_code == 200
    body = response.json()
    assert body["company_id"] == "xom"
    assert datetime.fromisoformat(body["as_of"]) == datetime(2026, 9, 30, 23, 59, 59, tzinfo=UTC)
    assert body["versions"] == {
        "service": "1.0.3",
        "normalization": "1.1.1",
        "quality": "1.5.1",
        "history": "1.1.3",
    }
    assert body["identity_basis"] == "issuer_cik_links"
    assert body["lookback_risk"] is False and body["recorded_unknown"] == []
    assert [(s["series"], s["ciks"], s["current"], s["fact_count"]) for s in body["series"]] == [
        (0, [OLD], False, 2),
        (1, [NEW], True, 1),
    ]
    assert body["series"][1]["segments"] == [
        {
            "issuer_id": "xom",
            "cik": NEW,
            "valid_from": "2026-07-01",
            "valid_to": None,
            "boundary": "no_continuity",
            "reason": "Keine Vergleichbarkeitsfeststellung",
            "gap_days": 0,
        }
    ]
    assert body["unassigned_fact_count"] == 0
    assert (body["security_id"], body["security_note"]) == ("xom-common", None)
    assert (body["price_basis"], body["price_count"], body["action_count"]) == (
        "unadjusted",
        2,
        0,
    )
    assert body["quality_note"] is None
    quality = body["quality"]
    assert quality["quality_version"] == "1.5.1"
    assert quality["weights_validated"] is False
    assert isinstance(quality["coverage"], str)
    assert isinstance(quality["valuation_blocked"], bool)
    assert all(isinstance(reason, str) for reason in quality["blocking_reasons"])
    (finding,) = [f for f in quality["findings"] if f["rule_id"] == "history_break"]
    assert finding["severity"] == "warning"
    assert finding["status"] == "not_comparable"
    assert isinstance(finding["reason"], str) and finding["reason"]
    measured = {m["key"]: m["value"] for m in finding["measured"]}
    assert measured["boundary"] == "no_continuity" and measured["cik"] == NEW
    assert finding["period"]["end"] == "2026-07-01"


def test_quality_default_as_of_is_clock_one_series(client):
    body = client.get(f"{P}/companies/xom/quality").json()
    assert datetime.fromisoformat(body["as_of"]) == NOW
    assert [(s["ciks"], s["series_id"]) for s in body["series"]] == [([OLD, NEW], "series:xom:0")]
    assert not [f for f in body["quality"]["findings"] if f["rule_id"] == "history_break"]
    # evidence of findings: unchanged provenance of the stored facts
    stored = [
        {
            "snapshot_id": f.provenance.snapshot_id,
            "provider": "sec",
            "original_field": "us-gaap:Revenues/USD",
            "retrieved_at": f.filed_at.isoformat().replace("+00:00", "Z"),
            "accession": f.accession,
            "filed_at": f.filed_at.isoformat().replace("+00:00", "Z"),
        }
        for f in FACTS
    ]
    evidence = [e for item in body["quality"]["findings"] for e in item["provenance"]]
    assert evidence
    assert all(e in stored for e in evidence)


def test_quality_shows_lookback_risk_of_legacy_rows(setup):
    client, writer = setup
    with writer._cursor() as db:
        db.execute(
            "INSERT INTO issuer_cik_link (issuer_id, cik, valid_from, origin, evidence) "
            "VALUES ('empty', '0000000321', DATE '2001-01-01', 'manual_confirmed', 'Altbestand')"
        )
    body = client.get(f"{P}/companies/empty/quality").json()
    assert body["lookback_risk"] is True
    assert body["recorded_unknown"] == [
        {"kind": "issuer_cik_link", "key": ["empty", "0000000321", "2001-01-01"]}
    ]
    assert body["security_note"] == "no_security"


@pytest.mark.parametrize(
    ("as_of", "status"),
    [
        ("9999-12-31T23:59:59-00:01", 422),
        ("0001-01-01T00:00:00+00:01", 422),
        ("9999-12-31T23:59:59Z", 422),  # more than two days after the clock
        ("2026-12-10T09:30:00.000001Z", 422),
        ("2026-12-10T09:30:00Z", 200),
        ("0001-01-01T00:00:00Z", 404),  # valid cutoff, before the company was recorded
    ],
)
def test_quality_as_of_range(client, as_of, status):
    response = client.get(f"{P}/companies/empty/quality", params={"as_of": as_of})
    assert response.status_code == status
    if status == 404:
        assert response.json()["error"]["code"] == "company_not_found"
