"""Handgeschriebene Vertragsfälle; keine Provider- oder Produktionsdaten nötig."""

import json
import os
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from research.domain import (
    CONTRACT_VERSION,
    Company,
    CompanyLink,
    CorporateAction,
    Filing,
    FinancialFact,
    MissingValue,
    PriceBar,
    Provenance,
    Security,
    SourceSnapshot,
    TickerAssignment,
    fact_key,
    facts_as_of,
    revisions,
    validate_ticker_assignments,
)
from research.domain.queries import fact_known_at
from research.domain.schema import MODELS, export_schemas

STAMP = datetime(2025, 10, 30, 12, tzinfo=UTC)
ACCESSION = "0001628280-26-067844"


def provenance(**changes):
    return Provenance.model_validate(
        dict(
            snapshot_id="snapshot-1", provider="sec", original_field="Revenues", retrieved_at=STAMP
        )
        | changes
    )


def fact(**changes):
    return FinancialFact.model_validate(
        dict(
            company_id="ko",
            taxonomy="us-gaap",
            concept="Revenues",
            value="13380000000",
            unit="USD",
            currency="USD",
            period_start=date(2025, 7, 1),
            period_end=date(2025, 9, 30),
            fiscal_year=2025,
            fiscal_period="Q3",
            form="10-Q",
            accession=ACCESSION,
            filed_at=STAMP,
            provenance=provenance(),
        )
        | changes
    )


def snapshot(**changes):
    return SourceSnapshot.model_validate(
        dict(
            id="snapshot-1",
            provider="sec",
            endpoint="https://data.sec.gov/test.json",
            fetched_at=STAMP,
            sha256="ab" * 32,
            byte_count=123,
            raw_path="sec/snapshot-1.json",
            status="success",
        )
        | changes
    )


def price(**changes):
    return PriceBar.model_validate(
        dict(
            security_id="ko-common",
            trading_day=date(2025, 10, 30),
            open="65.10",
            high="66.20",
            low="64.90",
            close="66.00",
            volume=1234,
            price_basis="unadjusted",
            currency="USD",
            delayed=True,
            provenance=provenance(provider="yfinance"),
        )
        | changes
    )


def assignment(**changes):
    return TickerAssignment.model_validate(
        dict(
            security_id="msft-common",
            ticker="MSFT",
            exchange="NASDAQ",
            valid_from=date(2020, 1, 1),
            valid_to=date(2025, 1, 1),
        )
        | changes
    )


def test_company_normalizes_cik_and_holding_is_separate():
    msft = Company(id="msft", name="Microsoft", cik="789019", reporting_currency="USD")
    assert msft.cik == "0000789019"
    holding = Company(
        id="xom-new", name="Exxon Mobil Holding", cik="2115436", reporting_currency="USD"
    )
    assert holding.cik == "0002115436"
    link = CompanyLink(
        predecessor_id="xom-old",
        successor_id=holding.id,
        reason="Holding-Reorganisation",
        origin="official_filing",
    )
    assert link.predecessor_id != link.successor_id
    with pytest.raises(ValidationError):
        CompanyLink(predecessor_id="old", successor_id="new", reason="Vermutung", origin="yfinance")
    with pytest.raises(ValidationError):
        CompanyLink(
            predecessor_id="same", successor_id="same", reason="Fehler", origin="manual_confirmed"
        )


@pytest.mark.parametrize("cik", ["", "ABC", "12345678901", "１２３", "-1", True])
def test_invalid_cik(cik):
    with pytest.raises(ValidationError):
        Company(id="msft", name="Microsoft", cik=cik, reporting_currency="USD")


@pytest.mark.parametrize("currency", ["US", "usd", "ZZZ"])
def test_invalid_currency(currency):
    with pytest.raises(ValidationError):
        Company(id="msft", name="Microsoft", cik="789019", reporting_currency=currency)


def test_security_isin_check_digit_and_share_class():
    security = Security(
        id="msft-common",
        company_id="msft",
        share_class="common",
        isin="US5949181045",
        trading_currency="USD",
        mic="XNAS",
    )
    assert security.isin == "US5949181045"
    for isin in ["US5949181046", "US594918104", "US594918104X"]:
        with pytest.raises(ValidationError):
            Security(
                id="s", company_id="msft", share_class="common", isin=isin, trading_currency="USD"
            )


@pytest.mark.parametrize(
    "factory,field",
    [
        (snapshot, "fetched_at"),
        (provenance, "retrieved_at"),
        (provenance, "filed_at"),
        (fact, "filed_at"),
    ],
)
def test_naive_timestamps_rejected(factory, field):
    for naive in [datetime(2025, 1, 1), "2025-01-01T00:00:00"]:
        with pytest.raises(ValidationError):
            factory(**{field: naive})


def test_utc_normalization():
    offset = datetime(2025, 10, 30, 14, tzinfo=timezone(timedelta(hours=2)))
    assert snapshot(fetched_at=offset).fetched_at == STAMP
    assert snapshot(fetched_at=offset).fetched_at.tzinfo is UTC
    assert provenance(retrieved_at=offset).retrieved_at.tzinfo is UTC
    assert fact(filed_at=offset).filed_at.tzinfo is UTC


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://example.invalid/path?token=synthetic",
        "https://example.invalid/?page=1",
        "https://user:pass@example.invalid/path",
        "https://example.invalid/#token",
        "https://example.invalid/path?%74oken=synthetic",
    ],
)
def test_snapshot_rejects_secret_bearing_urls(endpoint):
    with pytest.raises(ValidationError):
        snapshot(endpoint=endpoint)


@pytest.mark.parametrize(
    "raw_path", ["../escape", "/absolute", "C:/absolute", "a/../b", "a\\b", "a//b", "."]
)
def test_snapshot_path_stays_relative_to_archive(raw_path):
    with pytest.raises(ValidationError):
        snapshot(raw_path=raw_path)


@pytest.mark.parametrize(
    "changes",
    [
        {"sha256": "a" * 63},
        {"sha256": "z" * 64},
        {"byte_count": -1},
        {"http_status": 99},
        {"http_status": 600},
        {"provider": "unknown"},
    ],
)
def test_snapshot_metadata_validation(changes):
    with pytest.raises(ValidationError):
        snapshot(**changes)


def test_snapshot_has_no_header_or_user_agent_fields():
    schema = SourceSnapshot.model_json_schema()
    assert set(schema["properties"]) == {
        "id",
        "provider",
        "endpoint",
        "fetched_at",
        "sha256",
        "byte_count",
        "raw_path",
        "status",
        "library_version",
        "http_status",
    }
    for forbidden in ["headers", "request_headers", "user_agent"]:
        with pytest.raises(ValidationError):
            snapshot(**{forbidden: "synthetic"})


def filing(**changes):
    return Filing.model_validate(
        dict(
            accession=ACCESSION,
            cik="789019",
            form="10-Q",
            period_end="2026-09-30",
            filed_at=STAMP,
            primary_document="report.htm",
            url="https://www.sec.gov/Archives/report.htm",
        )
        | changes
    )


def test_filing_accession_and_timestamps():
    assert filing().cik == "0000789019"
    with pytest.raises(ValidationError):
        filing(filed_at=datetime(2025, 1, 1))
    for accession in ["000162828026067844", "0001628280-2026-067844", "a001628280-26-067844"]:
        for factory in [filing, fact, provenance]:
            with pytest.raises(ValidationError):
                factory(accession=accession)


@pytest.mark.parametrize(
    "factory,field",
    [(fact, "value"), (price, "open"), (price, "high"), (price, "low"), (price, "close")],
)
def test_floats_rejected(factory, field):
    with pytest.raises(ValidationError):
        factory(**{field: 0.1})


def test_financial_value_and_period():
    assert fact().value == Decimal("13380000000")
    assert fact(period_start=None).period_start is None
    assert fact(value="0").value == Decimal("0")
    for changes in [
        {"period_start": "2025-10-01"},
        {"value": "NaN"},
        {"value": "Infinity"},
        {"value": True},
        {"value": None},
    ]:
        with pytest.raises(ValidationError):
            fact(**changes)


def test_missing_values_are_distinct_from_zero():
    for reason in ["not_reported", "not_applicable", "source_error"]:
        missing = MissingValue(reason=reason)
        assert missing != 0
        assert fact(value=missing).value == missing
        assert "value" not in missing.model_dump()
    with pytest.raises(ValidationError):
        MissingValue(reason="unknown")
    with pytest.raises(ValidationError):
        MissingValue(reason="not_reported", value=0)


def test_price_requires_explicit_basis():
    payload = price().model_dump()
    del payload["price_basis"]
    with pytest.raises(ValidationError):
        PriceBar.model_validate(payload)
    for basis in ["unadjusted", "split_adjusted", "split_and_dividend_adjusted"]:
        assert price(price_basis=basis).price_basis == basis
    assert price(open=None, volume=None).open is None
    with pytest.raises(ValidationError):
        price(volume=-1)


def action(**changes):
    return CorporateAction.model_validate(
        dict(
            security_id="msft-common",
            kind="split",
            ex_date="2025-01-01",
            split_numerator=2,
            split_denominator=1,
            provenance=provenance(),
        )
        | changes
    )


def test_corporate_action_fields_depend_on_kind():
    assert action().split_numerator == 2
    assert action(
        kind="cash_dividend",
        split_numerator=None,
        split_denominator=None,
        dividend="0.8300",
        currency="USD",
    ).dividend == Decimal("0.8300")
    for changes in [
        {"split_numerator": 0},
        {"split_denominator": 0},
        {"split_numerator": None},
        {"split_denominator": True},
        {"dividend": "1", "currency": "USD"},
        {
            "kind": "cash_dividend",
            "split_numerator": None,
            "split_denominator": None,
            "dividend": "1",
        },
        {"kind": "cash_dividend", "dividend": "1", "currency": "USD"},
        {
            "kind": "cash_dividend",
            "split_numerator": None,
            "split_denominator": None,
            "dividend": 0.1,
            "currency": "USD",
        },
    ]:
        with pytest.raises(ValidationError):
            action(**changes)


def test_as_of_excludes_future_restatements_and_includes_exact_boundary():
    original = fact(accession="0001628280-25-000001")
    revised_at = datetime(2026, 2, 1, tzinfo=UTC)
    restated = fact(value="13400000000", filed_at=revised_at)
    facts = [restated, original]
    assert facts_as_of(facts, datetime(2025, 12, 31, 23, 59, 59, tzinfo=UTC)) == (original,)
    assert facts_as_of(facts, revised_at) == (restated,)
    assert facts_as_of(facts, STAMP - timedelta(microseconds=1)) == ()
    assert facts == [restated, original]
    with pytest.raises(ValueError):
        facts_as_of(facts, datetime(2025, 12, 31))


def test_domain_fact_visibility_requires_filing_and_retrieval():
    boundary = STAMP + timedelta(microseconds=19)
    earlier = boundary - timedelta(microseconds=1)
    original = fact(value="100")
    correction = fact(value="110", provenance=provenance(retrieved_at=boundary))
    later_filing = fact(value="120", filed_at=boundary + timedelta(microseconds=1))
    assert not fact_known_at(correction, earlier)
    assert fact_known_at(correction, boundary)
    assert not fact_known_at(later_filing, boundary)
    facts = (original, correction, later_filing)
    assert facts_as_of(facts, earlier) == (original,)
    assert facts_as_of(facts, boundary) == (correction,)
    assert facts_as_of(facts, later_filing.filed_at) == (later_filing,)


def test_revision_order_and_ties_are_explicit():
    early = fact(accession="0001628280-25-000001")
    higher = fact(accession="0001628280-25-000002", value="2")
    last = fact(accession="0001628280-25-000002", value="3")
    other = fact(company_id="other")
    items = [higher, other, early, last]
    assert fact_key(early) == (
        "ko",
        "us-gaap",
        "Revenues",
        "USD",
        date(2025, 7, 1),
        date(2025, 9, 30),
    )
    assert revisions(items, fact_key(early)) == (early, higher, last)
    assert (
        revisions(items, ("missing", "us-gaap", "Revenues", "USD", None, date(2025, 9, 30))) == ()
    )
    assert facts_as_of(items, STAMP) == (last, other)


@pytest.mark.parametrize(
    "changes",
    [
        {"company_id": "other"},
        {"taxonomy": "custom"},
        {"concept": "Sales"},
        {"unit": "EUR"},
        {"period_start": None},
        {"period_end": "2025-10-01"},
    ],
)
def test_fact_keys_keep_distinct_series(changes):
    original = fact()
    other = fact(**changes)
    assert facts_as_of([original, other], STAMP) == (original, other)


def test_ticker_overlap_half_open_intervals():
    old = assignment()
    next_assignment = assignment(valid_from=date(2025, 1, 1), valid_to=None)
    assert validate_ticker_assignments([next_assignment, old]) is None
    with pytest.raises(ValueError):
        validate_ticker_assignments([old, assignment(valid_from=date(2024, 12, 31))])
    with pytest.raises(ValueError):
        validate_ticker_assignments([assignment(valid_to=None), next_assignment])
    with pytest.raises(ValueError):
        validate_ticker_assignments([old, assignment(security_id="different")])
    assert validate_ticker_assignments([old, assignment(exchange="OTHER")]) is None
    assert validate_ticker_assignments([old, assignment(ticker="OTHER")]) is None
    for end in [date(2019, 1, 1), date(2020, 1, 1)]:
        with pytest.raises(ValidationError):
            assignment(valid_to=end)


def specimens():
    return [
        Company(id="msft", name="Microsoft", cik="789019", reporting_currency="USD"),
        Security(id="s", company_id="msft", share_class="common", trading_currency="USD"),
        CompanyLink(
            predecessor_id="old", successor_id="new", reason="Holding", origin="manual_confirmed"
        ),
        assignment(),
        snapshot(),
        provenance(),
        filing(),
        fact(value="13380000000.00100"),
        fact(value=MissingValue(reason="not_applicable")),
        MissingValue(reason="not_reported"),
        price(),
        action(),
    ]


def test_all_models_frozen_forbid_extra_and_round_trip():
    for model in specimens():
        assert type(model).model_validate_json(model.model_dump_json()) == model
        field = next(iter(type(model).model_fields))
        with pytest.raises(ValidationError):
            setattr(model, field, getattr(model, field))
        with pytest.raises(ValidationError):
            type(model).model_validate(model.model_dump() | {"unexpected": "x"})
    payload = json.loads(fact(value="13380000000.00100").model_dump_json())
    assert payload["value"] == "13380000000.00100"
    assert json.loads(price().model_dump_json())["open"] == "65.10"


def test_schema_snapshots_and_cli(tmp_path):
    assert CONTRACT_VERSION == "1.2.0"
    checked_in = Path(__file__).resolve().parents[3] / "src/research/domain/schemas"
    export_schemas(tmp_path)
    assert {p.stem for p in tmp_path.glob("*.json")} == {model.__name__ for model in MODELS}
    for model in MODELS:
        actual = json.loads((tmp_path / f"{model.__name__}.json").read_text(encoding="utf-8"))
        assert actual == json.loads((checked_in / f"{model.__name__}.json").read_text("utf-8"))
        assert actual["x-contract-version"] == "1.2.0"
        assert actual["additionalProperties"] is False
    result = subprocess.run(
        [sys.executable, "-m", "research.domain.schema", "--out", str(tmp_path / "cli")],
        capture_output=True,
        text=True,
        env=dict(os.environ, PYTHONPATH="src"),
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "cli/Company.json").read_bytes() == (tmp_path / "Company.json").read_bytes()
