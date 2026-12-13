"""Round trips and point-in-time selection with independent expected results."""

import json
import random
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from research.domain import (
    Company,
    CompanyLink,
    CorporateAction,
    Filing,
    MissingValue,
    PriceBar,
    PriceBasis,
    Provider,
    Security,
    SourceSnapshot,
    TickerAssignment,
    fact_key,
    facts_as_of,
)
from research.storage import DuckDBRepository, Repository, StorageError, WriterService

from .conftest import STAMP, make_fact


def test_round_trip_all_models_and_reopen(tmp_path):
    company = Company(id="company", name="Synthetic", cik="1", reporting_currency="USD")
    security = Security(
        id="security", company_id="company", share_class="common", trading_currency="USD"
    )
    assignment = TickerAssignment(
        security_id="security", ticker="SYN", exchange="XNAS", valid_from=date(2025, 1, 1)
    )
    link = CompanyLink(
        predecessor_id="old", successor_id="company", reason="Holding", origin="manual_confirmed"
    )
    snapshot = SourceSnapshot(
        id="snapshot",
        provider="sec",
        endpoint="https://example.invalid/facts",
        fetched_at=STAMP,
        sha256="ab" * 32,
        byte_count=2,
        raw_path="raw/ab/cd/placeholder",
        status="success",
        library_version="1.0",
        http_status=200,
    )
    filing = Filing(
        accession="0000000001-25-000001",
        cik="1",
        form="10-Q",
        period_end=date(2025, 9, 30),
        filed_at=STAMP,
        primary_document="report.htm",
        url="https://example.invalid/report.htm",
    )
    fact = make_fact()
    missing = make_fact(concept="Unknown", value=MissingValue(reason="not_applicable"))
    price = PriceBar(
        security_id="security",
        trading_day=date(2025, 10, 30),
        open="1.0200",
        high="2.000",
        low="1.010",
        close="1.500",
        volume=123,
        price_basis="unadjusted",
        currency="USD",
        delayed=True,
        provenance=fact.provenance,
    )
    split = CorporateAction(
        security_id="security",
        kind="split",
        ex_date=date(2025, 10, 30),
        split_numerator=2,
        split_denominator=1,
        provenance=fact.provenance,
    )
    dividend = CorporateAction(
        security_id="security",
        kind="cash_dividend",
        ex_date=date(2025, 10, 30),
        dividend="0.8300",
        currency="USD",
        provenance=fact.provenance,
    )
    path = tmp_path / "research.duckdb"
    with WriterService(path) as writer:
        repo: Repository = DuckDBRepository(writer)
        repo.write_batch(
            [
                company,
                security,
                assignment,
                link,
                snapshot,
                filing,
                fact,
                missing,
                price,
                split,
                dividend,
            ]
        )
    with WriterService(path) as writer:
        repo = DuckDBRepository(writer)
        assert repo.companies() == (company,)
        assert repo.securities("company") == (security,)
        assert repo.ticker_assignments("SYN", "XNAS") == (assignment,)
        assert repo.company_links("company") == (link,)
        assert repo.snapshots() == (snapshot,)
        assert repo.filings("0000000001") == (filing,)
        assert repo.facts("company") == (fact, missing)
        assert repo.prices("security", basis=PriceBasis.UNADJUSTED) == (price,)
        assert repo.corporate_actions("security") == (split, dividend)
        assert repo.facts("company")[0].filed_at.tzinfo is UTC
        assert repo.facts("company")[0].provenance == fact.provenance
        assert str(repo.prices("security", basis=PriceBasis.UNADJUSTED)[0].open) == "1.0200"
        assert str(repo.corporate_actions("security")[1].dividend) == "0.8300"


@pytest.mark.parametrize(
    "value",
    [
        "0",
        "-0.0000",
        "1E+308",
        "1E-100000",
        "9" * 100,
        "0." + "0" * 100 + "1234500",
        "-99999999999999999999999999999999999999.999999999",
    ],
)
def test_decimal_is_exact_including_exponent_and_scale(repository, value):
    repository.put(make_fact(value=value))
    actual = repository.facts("company")[0].value
    assert isinstance(actual, Decimal)
    assert actual.as_tuple() == Decimal(value).as_tuple()


def test_invalid_bypassed_decimal_fails_without_partial_batch(repository):
    # M2.1's finite-number validator rejects this finite Decimal too; preserve
    # that contract and reject bypasses rather than rounding or persisting it.
    with pytest.raises(ValidationError):
        make_fact(value="1E+100000")
    for invalid in [Decimal("NaN"), Decimal("Infinity"), Decimal("1E+100000"), 0.1]:
        forged = make_fact().model_copy(update={"value": invalid})
        with pytest.raises(StorageError):
            repository.write_batch([make_fact(concept="Valid"), forged])
        assert repository.facts("company") == ()


def test_restatements_boundary_revision_order_and_retrieval_time(repository):
    original = make_fact()
    revised_at = datetime(2026, 2, 1, tzinfo=UTC)
    restatement = make_fact(value="130", filed_at=revised_at, accession="0000000001-26-000001")
    repository.write_batch([restatement, original])
    assert repository.facts_as_of("company", STAMP - timedelta(microseconds=1)) == ()
    assert repository.facts_as_of("company", STAMP) == (original,)
    assert repository.facts_as_of("company", datetime(2025, 12, 31, tzinfo=UTC)) == (original,)
    assert repository.facts_as_of("company", revised_at) == (restatement,)
    assert repository.revisions(fact_key(original)) == (original, restatement)
    assert repository.revisions(("absent", *fact_key(original)[1:])) == ()
    with pytest.raises(ValueError):
        repository.facts_as_of("company", datetime(2025, 12, 31))


@pytest.mark.parametrize("offset", [-5, 0, 5.5])
@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_facts_require_both_timestamps_before_revision_selection(repository, offset, delta):
    observed = STAMP + timedelta(days=1, microseconds=21)
    original = make_fact(value="100")
    corrected = make_fact(
        value="110",
        provenance=original.provenance.model_copy(
            update={"snapshot_id": "correction", "retrieved_at": observed}
        ),
    )
    later_filing = make_fact(value="120", filed_at=observed + timedelta(microseconds=1))
    other_concept = make_fact(concept="Assets")
    rows = (original, corrected, later_filing, other_concept)
    repository.write_batch(rows)
    cutoff = (observed + timedelta(microseconds=delta)).astimezone(
        timezone(timedelta(hours=offset))
    )

    # 100 is already known. 110 requires the new download, 120 the later filing.
    expected = {-1: original, 0: corrected, 1: later_filing}[delta]
    assert repository.facts_as_of("company", cutoff) == (expected, other_concept)
    assert repository.facts_as_of("company", cutoff, concepts=["Revenues"]) == (expected,)
    assert facts_as_of(rows, cutoff) == (expected, other_concept)
    assert (
        repository.facts_as_of("company", cutoff, concepts=["Revenues"], include_revisions=True)
        == (original, corrected, later_filing)[: delta + 2]
    )
    assert repository.facts("company") == rows


@pytest.mark.parametrize("missing", [True, False], ids=["absent", "null"])
def test_facts_as_of_excludes_legacy_row_without_retrieval_time(tmp_path, missing):
    original = make_fact(value="100")
    legacy = make_fact(value="110")
    provenance = legacy.provenance.model_dump(mode="json")
    if missing:
        del provenance["retrieved_at"]
    else:
        provenance["retrieved_at"] = None
    with WriterService(tmp_path / "legacy.duckdb") as writer:
        repo = DuckDBRepository(writer)
        repo.write_batch([original, legacy])
        writer._write(
            lambda conn: conn.execute(
                "UPDATE financial_fact SET provenance = ? WHERE value = '110'",
                [json.dumps(provenance)],
            )
        )
        assert repo.facts_as_of("company", STAMP) == (original,)
        assert repo.facts_as_of("company", STAMP, include_revisions=True) == (original,)


def test_current_facts_keep_revisions_and_ignore_the_clock(tmp_path):
    original = make_fact(value="100")
    corrected = make_fact(
        value="110",
        provenance=original.provenance.model_copy(
            update={"retrieved_at": STAMP + timedelta(microseconds=1)}
        ),
    )
    with WriterService(tmp_path / "current.duckdb") as writer:
        repo = DuckDBRepository(writer, clock=lambda: STAMP)
        repo.write_batch([original, corrected])
        assert repo.facts("company") == (original, corrected)
        assert repo.facts_as_of("company", STAMP) == (original,)


def test_ties_last_insert_wins_first_visible_key_orders_results(repository):
    future_first = make_fact(concept="First", filed_at=datetime(2026, 1, 1, tzinfo=UTC))
    second = make_fact(concept="Second")
    lower = make_fact(concept="First", accession="0000000001-25-000000")
    higher = make_fact(concept="First", value="2")
    last = make_fact(concept="First", value="3")
    repository.write_batch([future_first, second, lower, higher, last])
    assert repository.facts_as_of("company", STAMP) == (second, last)
    assert repository.revisions(fact_key(last)) == (lower, higher, last, future_first)
    repository.put(higher)  # A repeated download must not become a new tie winner.
    assert repository.facts_as_of("company", STAMP) == (second, last)


def test_generated_sql_and_domain_equivalence_to_reference(repository):
    rng = random.Random(20261205)
    items = []
    provenance = make_fact().provenance
    for index in range(160):
        retrieved = STAMP + timedelta(days=rng.randrange(5), microseconds=rng.randrange(2))
        missing = index % 11 == 0
        # Give missing rows unique accessions so storage deduplication cannot collapse them.
        accession_no = index + 10 if missing else rng.randrange(3)
        items.append(
            make_fact(
                company_id="other" if index % 7 == 0 else "company",
                taxonomy="custom" if index % 3 == 0 else "us-gaap",
                concept=rng.choice(["A", "B", "C"]),
                unit="shares" if index % 4 == 0 else "USD",
                period_start=None if index % 5 == 0 else date(2025, 1, 1),
                period_end=date(2025, rng.choice([6, 9]), 30),
                value=MissingValue(reason="not_reported") if missing else str(index),
                accession=f"0000000001-25-{accession_no:06}",
                filed_at=STAMP + timedelta(days=rng.randrange(5)),
                provenance=provenance.model_copy(update={"retrieved_at": retrieved}),
            )
        )
    repository.write_batch(items)
    for day in range(-1, 7):
        cutoff = (STAMP + timedelta(days=day)).astimezone(timezone(timedelta(hours=2)))
        for company in ["company", "other", "absent"]:
            selected = [item for item in items if item.company_id == company]
            known = [
                (index, item)
                for index, item in enumerate(selected)
                if max(item.filed_at, item.provenance.retrieved_at) <= cutoff
            ]
            expected = tuple(
                max(
                    (pair for pair in known if fact_key(pair[1]) == key),
                    key=lambda pair: (pair[1].filed_at, pair[1].accession, pair[0]),
                )[1]
                for key in dict.fromkeys(fact_key(item) for _, item in known)
            )
            assert facts_as_of(selected, cutoff) == expected
            assert repository.facts_as_of(company, cutoff) == expected
            assert repository.facts_as_of(company, cutoff, concepts=["A", "C"]) == tuple(
                item for item in expected if item.concept in {"A", "C"}
            )
            assert repository.facts_as_of(company, cutoff, concepts=[]) == ()


def test_idempotence_retains_first_provenance(repository):
    original = make_fact()
    downloaded_again = make_fact(
        provenance=original.provenance.model_copy(
            update={"snapshot_id": "new-download", "retrieved_at": STAMP + timedelta(days=5)}
        )
    )
    repository.write_batch([original, original, downloaded_again])
    assert repository.facts("company") == (original,)
    repository.put(make_fact(value="124"))
    assert len(repository.revisions(fact_key(original))) == 2


def test_idempotence_is_by_source_accession_value_and_fact_key(repository):
    original = make_fact(value="123.4500")
    same = make_fact(value="123.45", fiscal_year=2026)
    different_source = make_fact(
        provenance=original.provenance.model_copy(update={"provider": Provider.MANUAL})
    )
    repository.write_batch([original, same, different_source])
    assert repository.facts("company") == (original, different_source)


def test_primary_key_conflict_rolls_back_middle_of_batch(repository):
    company = Company(id="c", name="Original", cik="1", reporting_currency="USD")
    repository.put(company)
    with pytest.raises(StorageError):
        repository.write_batch(
            [
                make_fact(),
                company.model_copy(update={"name": "Conflicting"}),
                make_fact(concept="After"),
            ]
        )
    assert repository.facts("company") == ()
    assert repository.companies() == (company,)
    repository.put(make_fact())
    assert len(repository.facts("company")) == 1


def test_model_reinsert_is_idempotent_and_ticker_overlap_rejected(repository):
    company = Company(id="c", name="Original", cik="1", reporting_currency="USD")
    repository.write_batch([company, company])
    assert repository.companies() == (company,)
    first = TickerAssignment(
        security_id="s",
        ticker="S",
        exchange="X",
        valid_from=date(2024, 1, 1),
        valid_to=date(2025, 1, 1),
    )
    following = first.model_copy(update={"valid_from": date(2025, 1, 1), "valid_to": None})
    repository.write_batch([first, following, first])
    with pytest.raises(StorageError):
        repository.put(first.model_copy(update={"valid_from": date(2024, 6, 1)}))
    assert repository.ticker_assignments("S", "X") == (first, following)


def test_concept_injection_is_literal_and_basis_is_required(repository):
    attack = "Revenue'); DROP TABLE company; --"
    normal, injected = make_fact(), make_fact(concept=attack)
    repository.write_batch([normal, injected])
    assert repository.facts_as_of("company", STAMP, concepts=[attack]) == (injected,)
    assert repository.facts_as_of("company' OR 1=1 --", STAMP) == ()
    assert repository.companies() == ()
    with pytest.raises(TypeError):
        repository.prices("security")
    with pytest.raises(ValueError):
        repository.prices("security", basis="unknown")
