"""M2.19 read service: DB -> series (as of) -> normalization -> quality (synthetic, by hand).

XOM pattern (E80): old CIK 0000034088 until 2026-07-01, new holding 0002115436 from
2026-07-01 (Company "xom"). The comparability evidence (10-Q Q3/2026) is only recorded on
2026-11-03 21:00 UTC. Old facts are stored under "sec:0000034088" (ingest without Company
row), new facts under "xom". Fact counts are counted by hand from the fixtures below.
"""

import socket
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from research.domain import (
    Company,
    CompanyLink,
    CorporateAction,
    FinancialFact,
    HistoryContinuity,
    IssuerCikLink,
    PriceBar,
    PriceBasis,
    Provenance,
    Security,
)
from research.services import (
    SERVICE_VERSION,
    CompanyNotFound,
    IdentityConflict,
    SecurityNotFound,
    company_overview,
    find_security,
    security_prices,
)
from research.storage import DuckDBRepository, WriterService

OLD = "0000034088"
NEW = "0002115436"
CHANGE = date(2026, 7, 1)
T_CHANGE = datetime(2026, 7, 1, 21, tzinfo=UTC)
T_EVIDENCE = datetime(2026, 11, 3, 21, tzinfo=UTC)
BEFORE = date(2026, 9, 30)
AFTER = date(2026, 11, 30)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Read service must stay offline")

    monkeypatch.setattr(socket, "socket", forbidden)


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


def stamp(day):
    return datetime(day.year, day.month, day.day, 21, tzinfo=UTC)


def fact(company_id, cik, start, end, value, *, filed, seq, fp, form="10-Q"):
    accession = f"{cik}-{filed.year % 100:02d}-{seq:06d}"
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
        filed_at=stamp(filed),
        provenance=Provenance(
            snapshot_id=f"snapshot-{cik}",
            provider="sec",
            original_field="us-gaap:Revenues/USD",
            retrieved_at=stamp(filed),
            accession=accession,
            filed_at=stamp(filed),
        ),
    )


D = date


def old_facts(company_id=f"sec:{OLD}"):
    c = company_id
    return (  # 5 facts, all filed before 2026-09-30
        fact(c, OLD, D(2025, 7, 1), D(2025, 9, 30), 100, filed=D(2025, 10, 31), seq=1, fp="Q3"),
        fact(c, OLD, D(2025, 1, 1), D(2025, 9, 30), 300, filed=D(2025, 10, 31), seq=1, fp="Q3"),
        fact(
            c,
            OLD,
            D(2025, 1, 1),
            D(2025, 12, 31),
            400,
            filed=D(2026, 2, 20),
            seq=2,
            fp="FY",
            form="10-K",
        ),
        fact(c, OLD, D(2026, 1, 1), D(2026, 3, 31), 105, filed=D(2026, 5, 1), seq=3, fp="Q1"),
        fact(c, OLD, D(2025, 1, 1), D(2025, 3, 31), 95, filed=D(2026, 5, 1), seq=3, fp="Q1"),
    )


def new_facts(company_id="xom"):
    c = company_id
    return (  # 4 facts filed 2026-08-04, 4 facts filed 2026-11-03
        fact(c, NEW, D(2026, 4, 1), D(2026, 6, 30), 110, filed=D(2026, 8, 4), seq=1, fp="Q2"),
        fact(c, NEW, D(2026, 1, 1), D(2026, 6, 30), 215, filed=D(2026, 8, 4), seq=1, fp="Q2"),
        fact(c, NEW, D(2025, 4, 1), D(2025, 6, 30), 105, filed=D(2026, 8, 4), seq=1, fp="Q2"),
        fact(c, NEW, D(2025, 1, 1), D(2025, 6, 30), 200, filed=D(2026, 8, 4), seq=1, fp="Q2"),
        fact(c, NEW, D(2026, 7, 1), D(2026, 9, 30), 115, filed=D(2026, 11, 3), seq=2, fp="Q3"),
        fact(c, NEW, D(2026, 1, 1), D(2026, 9, 30), 330, filed=D(2026, 11, 3), seq=2, fp="Q3"),
        fact(c, NEW, D(2025, 7, 1), D(2025, 9, 30), 100, filed=D(2026, 11, 3), seq=2, fp="Q3"),
        fact(c, NEW, D(2025, 1, 1), D(2025, 9, 30), 300, filed=D(2026, 11, 3), seq=2, fp="Q3"),
    )


def section(issuer, cik, start, end=None):
    return IssuerCikLink(
        issuer_id=issuer,
        cik=cik,
        valid_from=start,
        valid_to=end,
        origin="official_filing",
        evidence=f"8-K12B {issuer}",
    )


def comparable(x, y):
    return HistoryContinuity(
        from_issuer_id=x.issuer_id,
        from_cik=x.cik,
        to_issuer_id=y.issuer_id,
        to_cik=y.cik,
        comparable=True,
        same_reporting_entity=True,
        no_structural_break=True,
        reason="Redomiciliation 1:1",
        evidence="10-Q Q3/2026 Note 1, Rule 12g-3(a)",
    )


OLD_SECTION = section("xom", OLD, D(1990, 1, 1), CHANGE)
NEW_SECTION = section("xom", NEW, CHANGE)
BRIDGE = comparable(OLD_SECTION, NEW_SECTION)
XOM = Company(id="xom", name="Exxon-like Holding", cik=NEW, reporting_currency="USD")
COMMON = Security(id="xom-common", company_id="xom", share_class="common", trading_currency="USD")


def bar(day, close, retrieved, basis=PriceBasis.UNADJUSTED, security="xom-common"):
    return PriceBar(
        security_id=security,
        trading_day=day,
        open=Decimal(close),
        high=Decimal(close),
        low=Decimal(close),
        close=Decimal(close),
        volume=1000,
        price_basis=basis,
        currency="USD",
        delayed=False,
        provenance=Provenance(
            snapshot_id=f"prices-{retrieved.isoformat()}",
            provider="yfinance",
            original_field="Close",
            retrieved_at=retrieved,
        ),
    )


BARS = (
    bar(D(2026, 9, 28), "101.5", datetime(2026, 9, 28, 22, tzinfo=UTC)),
    # retrieved during the as-of day: a date includes the entire UTC day
    bar(D(2026, 9, 29), "102.25", datetime(2026, 9, 30, 20, tzinfo=UTC)),
    # retrieved after the as-of day: unknown on 2026-09-30
    bar(D(2026, 9, 30), "103", datetime(2026, 10, 1, 0, 0, 0, 1, tzinfo=UTC)),
    bar(
        D(2026, 9, 28),
        "99",
        datetime(2026, 9, 28, 22, tzinfo=UTC),
        basis=PriceBasis.SPLIT_AND_DIVIDEND_ADJUSTED,
    ),
)
SPLIT = CorporateAction(
    security_id="xom-common",
    kind="split",
    ex_date=D(2026, 9, 29),
    split_numerator=2,
    split_denominator=1,
    provenance=Provenance(
        snapshot_id="actions-1",
        provider="yfinance",
        original_field="Stock Splits",
        retrieved_at=datetime(2026, 9, 29, 22, tzinfo=UTC),
    ),
)


@pytest.fixture
def writer(tmp_path):
    with WriterService(tmp_path / "research.duckdb") as service:
        yield service


@pytest.fixture
def clock():
    return Clock(T_CHANGE)


@pytest.fixture
def repo(writer, clock):
    return DuckDBRepository(writer, clock=clock)


@pytest.fixture
def xom(repo, clock):
    """Sections recorded at the change, comparability only on 2026-11-03."""
    repo.write_batch(
        [XOM, COMMON, OLD_SECTION, NEW_SECTION, *old_facts(), *new_facts(), *BARS, SPLIT]
    )
    clock.now = T_EVIDENCE
    repo.put(BRIDGE)
    return repo


class ReadOnly:
    """Delegates reads; any write attempt fails the test."""

    def __init__(self, inner):
        self._inner = inner

    def put(self, model):
        raise AssertionError("read service must not write")

    def write_batch(self, models):
        raise AssertionError("read service must not write")

    def __getattr__(self, name):
        return getattr(self._inner, name)


# --- XOM look-back before/after the capture time ---------------------------------------------


def test_before_confirmation_two_series_current_is_new_cik(xom):
    result = company_overview(ReadOnly(xom), "xom", BEFORE)
    assert result.company_id == "xom"
    assert result.as_of == datetime(2026, 9, 30, 23, 59, 59, 999999, tzinfo=UTC)
    assert result.identity_basis == "issuer_cik_links"
    assert [(s.series, s.ciks, s.current, s.fact_count) for s in result.series] == [
        (0, (OLD,), False, 5),
        (1, (NEW,), True, 4),
    ]
    assert [s.series_id for s in result.series] == [f"sec:{OLD}", "xom"]
    current = result.series[1]
    assert [
        (g.issuer_id, g.cik, g.valid_from, g.valid_to, g.boundary) for g in current.segments
    ] == [("xom", NEW, CHANGE, None, "no_continuity")]
    assert current.segments[0].reason == "Keine Vergleichbarkeitsfeststellung"
    assert result.lookback_risk is False
    assert result.recorded_unknown == ()
    assert result.unassigned_fact_count == 0
    # current quality = youngest series only (E102)
    quality = result.quality
    assert quality is not None and result.quality_note is None
    assert quality.company_id == "xom"
    breaks = [f for f in quality.findings if f.rule_id == "history_break"]
    assert len(breaks) == 1
    measured = dict(breaks[0].measured)
    assert (measured["boundary"], measured["cik"]) == ("no_continuity", NEW)


def test_after_confirmation_one_series_with_both_ciks(xom):
    result = company_overview(xom, "xom", AFTER)
    assert [(s.series, s.ciks, s.current, s.fact_count) for s in result.series] == [
        (0, (OLD, NEW), True, 13)
    ]
    assert result.series[0].series_id == "series:xom:0"
    assert [g.boundary for g in result.series[0].segments] == ["start", "continued"]
    assert result.quality.company_id == "series:xom:0"
    assert not [f for f in result.quality.findings if f.rule_id.startswith("history_")]
    assert result.lookback_risk is False


def test_capture_time_is_inclusive_at_the_exact_instant(xom):
    on_instant = company_overview(xom, "xom", T_EVIDENCE)
    assert [s.ciks for s in on_instant.series] == [(OLD, NEW)]
    assert on_instant.as_of == T_EVIDENCE
    just_before = company_overview(xom, "xom", T_EVIDENCE - timedelta(microseconds=1))
    assert [s.ciks for s in just_before.series] == [(OLD,), (NEW,)]


def test_legacy_identity_rows_flag_lookback_risk(writer):
    repo = DuckDBRepository(writer, clock=Clock(T_CHANGE))
    repo.write_batch([XOM, *old_facts(), *new_facts()])
    with writer._cursor() as db:  # rows stored before migration 0009: recorded_at NULL
        db.execute(
            "INSERT INTO issuer_cik_link (issuer_id, cik, valid_from, valid_to, origin, "
            "evidence) VALUES ('xom', '0000034088', DATE '1990-01-01', DATE '2026-07-01', "
            "'official_filing', '8-K12B xom'), ('xom', '0002115436', DATE '2026-07-01', NULL, "
            "'official_filing', '8-K12B xom')"
        )
        db.execute(
            "INSERT INTO history_continuity (from_issuer_id, from_cik, to_issuer_id, to_cik, "
            "comparable, same_reporting_entity, no_structural_break, reason, evidence) VALUES "
            "('xom', '0000034088', 'xom', '0002115436', TRUE, TRUE, TRUE, "
            "'Redomiciliation 1:1', '10-Q Q3/2026 Note 1, Rule 12g-3(a)')"
        )
    result = company_overview(repo, "xom", BEFORE)
    # approximation by business validity: one series already on 2026-09-30, flagged
    assert [s.ciks for s in result.series] == [(OLD, NEW)]
    assert result.lookback_risk is True
    assert [(r.kind, r.key) for r in result.recorded_unknown] == [
        ("issuer_cik_link", ("xom", OLD, "1990-01-01")),
        ("issuer_cik_link", ("xom", NEW, "2026-07-01")),
        ("history_continuity", ("xom", OLD, "xom", NEW)),
    ]


# --- versions, determinism, no writes --------------------------------------------------------


def test_versions_and_byte_identical_repetition(xom, writer):
    first = company_overview(xom, "xom", AFTER)
    assert SERVICE_VERSION == "1.0.3"
    assert first.versions.model_dump() == {
        "service": "1.0.3",
        "normalization": "1.1.1",
        "quality": "1.5.1",
        "history": "1.1.3",
    }
    again = company_overview(DuckDBRepository(writer), "xom", AFTER)
    assert again.model_dump_json() == first.model_dump_json()


def test_result_is_frozen_and_closed(xom):
    result = company_overview(xom, "xom", AFTER)
    with pytest.raises(ValueError):
        result.company_id = "other"
    with pytest.raises(ValueError):
        type(result).model_validate({**result.model_dump(), "extra": 1})


def test_naive_as_of_is_rejected(xom):
    with pytest.raises(ValueError):
        company_overview(xom, "xom", datetime(2026, 9, 30, 12))


# --- prices and corporate actions at the as-of ------------------------------------------------


def test_single_security_prices_at_as_of_unadjusted_by_default(xom):
    result = company_overview(xom, "xom", BEFORE)
    assert result.security_id == "xom-common"
    assert result.security_note is None
    assert result.price_basis == PriceBasis.UNADJUSTED
    # 09-28 and 09-29 (retrieved 09-30 20:00, same day) visible; 09-30 retrieved 10-01
    assert result.price_count == 2
    assert result.action_count == 1
    adjusted = company_overview(
        xom, "xom", BEFORE, price_basis=PriceBasis.SPLIT_AND_DIVIDEND_ADJUSTED
    )
    assert adjusted.price_count == 1


def test_several_securities_need_an_explicit_choice(xom):
    xom.put(Security(id="xom-pref", company_id="xom", share_class="pref", trading_currency="USD"))
    result = company_overview(xom, "xom", AFTER)
    assert (result.security_id, result.security_note) == (None, "multiple_securities")
    assert result.price_count == 0 and result.action_count == 0
    chosen = company_overview(xom, "xom", AFTER, security_id="xom-pref")
    assert (chosen.security_id, chosen.price_count) == ("xom-pref", 0)
    with pytest.raises(SecurityNotFound):
        company_overview(xom, "xom", AFTER, security_id="other-common")


def test_security_prices_filter_basis_as_of_and_day_range(xom):
    assert find_security(xom, "xom-common") == COMMON
    with pytest.raises(SecurityNotFound):
        find_security(xom, "missing")
    known = security_prices(
        xom, "xom-common", datetime(2026, 9, 30, 20, tzinfo=UTC), basis=PriceBasis.UNADJUSTED
    )
    assert [b.trading_day for b in known] == [D(2026, 9, 28), D(2026, 9, 29)]
    ranged = security_prices(
        xom,
        "xom-common",
        datetime(2026, 12, 1, tzinfo=UTC),
        basis=PriceBasis.UNADJUSTED,
        start=D(2026, 9, 29),
        end=D(2026, 9, 30),
    )
    assert [(b.trading_day, b.close) for b in ranged] == [
        (D(2026, 9, 29), Decimal("102.25")),
        (D(2026, 9, 30), Decimal("103")),
    ]


# --- identity variants -----------------------------------------------------------------------


def test_successor_company_joins_predecessor_series(repo, clock):
    old_co = Company(id="old-co", name="Old Co", cik=OLD, reporting_currency="USD")
    new_co = Company(id="new-co", name="New Co", cik=NEW, reporting_currency="USD")
    old = section("old-co", OLD, D(1990, 1, 1), CHANGE)
    new = section("new-co", NEW, CHANGE)
    link = CompanyLink(
        predecessor_id="old-co",
        successor_id="new-co",
        reason="Holding",
        origin="official_filing",
        kind="reorganization",
        effective_on=CHANGE,
    )
    repo.write_batch(
        [
            old_co,
            new_co,
            old,
            new,
            link,
            comparable(old, new),
            *old_facts("old-co"),
            *new_facts("new-co"),
        ]
    )
    result = company_overview(repo, "new-co", AFTER)
    assert [(s.ciks, s.series_id, s.fact_count) for s in result.series] == [
        ((OLD, NEW), "series:new-co:0", 13)
    ]
    assert [(g.issuer_id, g.boundary) for g in result.series[0].segments] == [
        ("old-co", "start"),
        ("new-co", "continued"),
    ]
    assert (result.security_id, result.security_note) == (None, "no_security")


def test_company_without_identity_links_uses_master_data(repo):
    solo = Company(id="solo", name="Solo Inc", cik="0000000777", reporting_currency="USD")
    repo.write_batch([solo, *new_facts("solo")])
    result = company_overview(repo, "solo", AFTER)
    assert result.identity_basis == "company_master"
    assert result.series == ()
    assert result.lookback_risk is False
    assert result.quality.company_id == "solo"


def test_reused_cik_selects_revisions_after_splitting_the_series(repo):
    restored = D(2026, 9, 1)
    original = old_facts("xom")[0]
    corrected = original.model_copy(update={"value": Decimal(110)})
    comparison = original.model_copy(
        update={
            "value": Decimal(200),
            "accession": f"{OLD}-26-000010",
            "filed_at": T_EVIDENCE,
            "provenance": original.provenance.model_copy(
                update={"retrieved_at": T_EVIDENCE, "snapshot_id": "comparison"}
            ),
        }
    )
    later_download = T_EVIDENCE + timedelta(days=1, microseconds=19)
    corrected_comparison = comparison.model_copy(
        update={
            "value": Decimal(-210),
            "provenance": comparison.provenance.model_copy(
                update={"retrieved_at": later_download, "snapshot_id": "corrected-comparison"}
            ),
        }
    )
    repo.write_batch(
        [
            XOM.model_copy(update={"cik": OLD}),
            OLD_SECTION,
            section("xom", OLD, restored),
            original,
            corrected,
            comparison,
            corrected_comparison,
        ]
    )

    # One period, one winning revision per series. The comparative belongs to the new
    # series because its filing lies after the break, even though its period is older.
    for delta, negative in [(-1, False), (0, True), (1, True)]:
        overview = company_overview(repo, "xom", later_download + timedelta(microseconds=delta))
        assert [(s.segments[0].valid_from, s.current, s.fact_count) for s in overview.series] == [
            (OLD_SECTION.valid_from, False, 1),
            (restored, True, 1),
        ]
        assert overview.unassigned_fact_count == 0
        assert overview.quality is not None
        findings = [f for f in overview.quality.findings if f.rule_id == "negative"]
        assert bool(findings) == negative
        if negative:
            assert {p.snapshot_id for f in findings for p in f.provenance} == {
                "corrected-comparison"
            }


def test_overview_counts_one_unassigned_fact_when_a_gap_filing_is_corrected(repo):
    restart = D(2026, 9, 1)
    original = fact(
        "xom", OLD, D(2026, 4, 1), D(2026, 6, 30), 100, filed=D(2026, 8, 3), seq=1, fp="Q2"
    )
    observed = T_EVIDENCE + timedelta(microseconds=23)
    correction = original.model_copy(
        update={
            "value": Decimal(110),
            "provenance": original.provenance.model_copy(
                update={"retrieved_at": observed, "snapshot_id": "gap-correction"}
            ),
        }
    )
    repo.write_batch(
        [
            XOM.model_copy(update={"cik": OLD}),
            OLD_SECTION,
            section("xom", OLD, restart),
            original,
            correction,
        ]
    )

    # August lies strictly between the sections. Both observations refer to one
    # accession, concept and period, so the gap represents one fact at every cutoff.
    for delta in (-1, 0, 1):
        overview = company_overview(repo, "xom", observed + timedelta(microseconds=delta))
        assert [series.fact_count for series in overview.series] == [0, 0]
        assert overview.unassigned_fact_count == 1


def test_issuer_without_section_at_as_of_has_no_quality(repo):
    late = Company(id="late", name="Late Inc", cik="0000000555", reporting_currency="USD")
    repo.write_batch([late, section("late", "0000000555", D(2027, 1, 1))])
    result = company_overview(repo, "late", AFTER)
    assert result.identity_basis == "issuer_cik_links"
    assert result.quality is None
    assert result.quality_note == "no_cik_section_at_as_of"


def test_facts_of_one_cik_under_two_company_ids_are_a_conflict(xom):
    xom.write_batch(new_facts(f"sec:{NEW}")[:1])
    with pytest.raises(IdentityConflict):
        company_overview(xom, "xom", AFTER)


def test_unknown_company(xom):
    with pytest.raises(CompanyNotFound):
        company_overview(xom, "nope", AFTER)


# --- fix-1: only identity known at as_of selects family, CIKs and facts -----------------------


def _db(tmp_path, name, batches):
    """Database with (capture time, models) batches written in this order."""
    clock = Clock(T_CHANGE)
    writer = WriterService(tmp_path / f"{name}.duckdb")
    repo = DuckDBRepository(writer, clock=clock)
    for when, models in batches:
        clock.now = when
        repo.write_batch(models)
    return writer, repo


def _same_as_oracle(tmp_path, batches, company_id, as_of):
    """Full database vs. oracle holding only batches recorded up to as_of."""
    cutoff = (
        as_of
        if isinstance(as_of, datetime)
        else datetime(as_of.year, as_of.month, as_of.day, 23, 59, 59, 999999, tzinfo=UTC)
    )
    full_writer, full = _db(tmp_path, "full", batches)
    oracle_writer, oracle = _db(tmp_path, "oracle", [b for b in batches if b[0] <= cutoff])
    try:
        result = company_overview(full, company_id, as_of)
        assert (
            result.model_dump_json()
            == company_overview(oracle, company_id, as_of).model_dump_json()
        )
        return result
    finally:
        full_writer.close()
        oracle_writer.close()


def test_predecessor_section_recorded_after_as_of_selects_no_facts(tmp_path):
    batches = [
        (T_CHANGE, [XOM, NEW_SECTION, *old_facts(), *new_facts()]),
        (T_EVIDENCE, [OLD_SECTION]),
    ]
    result = _same_as_oracle(tmp_path, batches, "xom", BEFORE)
    assert result.unassigned_fact_count == 0
    assert [(s.ciks, s.fact_count) for s in result.series] == [((NEW,), 4)]


def test_company_link_recorded_after_as_of_does_not_extend_the_family(tmp_path):
    old_co = Company(id="old-co", name="Old Co", cik=OLD, reporting_currency="USD")
    new_co = Company(id="new-co", name="New Co", cik=NEW, reporting_currency="USD")
    old = section("old-co", OLD, D(1990, 1, 1), CHANGE)
    new = section("new-co", NEW, CHANGE)
    link = CompanyLink(
        predecessor_id="old-co",
        successor_id="new-co",
        reason="Holding",
        origin="official_filing",
        kind="reorganization",
        effective_on=CHANGE,
    )
    batches = [
        (T_CHANGE, [old_co, new_co, old, new, *old_facts("old-co"), *new_facts("new-co")]),
        (T_EVIDENCE, [link, comparable(old, new)]),
    ]
    result = _same_as_oracle(tmp_path, batches, "new-co", BEFORE)
    assert result.unassigned_fact_count == 0
    assert [s.ciks for s in result.series] == [(NEW,)]


@pytest.mark.parametrize("with_undated_predecessor", [False, True])
def test_future_section_cannot_select_facts(repo, with_undated_predecessor):
    old = Company(id="old", name="Old Co", cik=OLD, reporting_currency="USD")
    new = Company(id="new", name="New Co", cik=NEW, reporting_currency="USD")
    models = [old, new, section(new.id, NEW, D(2027, 1, 1))]
    if with_undated_predecessor:
        models.extend(
            [
                section(old.id, OLD, D(1990, 1, 1)),
                CompanyLink(
                    predecessor_id=old.id,
                    successor_id=new.id,
                    origin="manual_confirmed",
                    reason="Undatierter Übergang",
                ),
                *old_facts(old.id),
                *old_facts(),
            ]
        )
    else:
        models.extend([*new_facts(new.id), *new_facts(f"sec:{NEW}")])
    repo.write_batch(models)
    # A CIK of a future section cannot trigger a conflict. With an undated link
    # and no visible successor section, the predecessor CIK is excluded as well.
    result = company_overview(repo, new.id, D(2026, 12, 31))
    assert result.identity_basis == "issuer_cik_links"
    assert result.series == ()
    assert result.unassigned_fact_count == 0
    with pytest.raises(IdentityConflict):
        company_overview(repo, new.id, D(2027, 1, 1))


def test_conflict_only_from_identity_known_at_as_of(tmp_path):
    xom_old = Company(id="xom-old", name="Old Holding", cik=OLD, reporting_currency="USD")
    batches = [
        (T_CHANGE, [XOM, xom_old, NEW_SECTION, *old_facts(), *old_facts("xom-old"), *new_facts()]),
        (T_EVIDENCE, [OLD_SECTION]),
    ]
    result = _same_as_oracle(tmp_path, batches, "xom", BEFORE)  # no IdentityConflict
    assert [s.ciks for s in result.series] == [(NEW,)]
    writer, repo = _db(tmp_path, "later", batches)
    try:
        with pytest.raises(IdentityConflict):  # known from 2026-11-03 21:00 on
            company_overview(repo, "xom", T_EVIDENCE)
    finally:
        writer.close()


def test_own_section_counts_only_from_its_capture_time_inclusive(repo, clock):
    own = Company(id="own", name="Own Inc", cik="0000000444", reporting_currency="USD")
    repo.write_batch([own, *new_facts("own")])
    clock.now = T_EVIDENCE
    repo.put(section("own", "0000000444", D(2000, 1, 1)))
    before = company_overview(repo, "own", T_EVIDENCE - timedelta(microseconds=1))
    assert (before.identity_basis, before.series) == ("company_master", ())
    on_instant = company_overview(repo, "own", T_EVIDENCE)
    assert on_instant.identity_basis == "issuer_cik_links"
    assert [s.ciks for s in on_instant.series] == [("0000000444",)]


def test_facts_of_a_successor_outside_the_family_are_not_loaded(repo):
    parent = Company(id="parent", name="Parent", cik="0000000610", reporting_currency="USD")
    spin = Company(id="spin", name="Spin", cik="0000000620", reporting_currency="USD")
    repo.write_batch(
        [
            parent,
            spin,
            section("parent", "0000000610", D(2000, 1, 1)),
            section("spin", "0000000620", CHANGE),
            CompanyLink(
                predecessor_id="parent",
                successor_id="spin",
                reason="Abspaltung",
                origin="official_filing",
                kind="spin_off",
                effective_on=CHANGE,
            ),
            *new_facts("spin"),
        ]
    )
    result = company_overview(repo, "parent", AFTER)
    assert [s.ciks for s in result.series] == [("0000000610",)]
    assert result.unassigned_fact_count == 0


def test_successor_sections_make_an_undated_link_ambiguous(repo):
    # p: P1 -> P2 comparable; undated link p -> s2 whose only section starts 2005 is placed
    # at P1 (E85): P1 then has two continuations -> P2 ambiguous. Without s2's sections the
    # undated link would be invisible (build_series) and P1 -> P2 wrongly continued.
    p1 = section("p", "0000000101", D(2000, 1, 1), D(2010, 1, 1))
    p2 = section("p", "0000000102", D(2010, 1, 1))
    repo.write_batch(
        [
            Company(id="p", name="P", cik="0000000102", reporting_currency="USD"),
            Company(id="s2", name="S2", cik="0000000201", reporting_currency="USD"),
            p1,
            p2,
            comparable(p1, p2),
            section("s2", "0000000201", D(2005, 1, 1)),
            CompanyLink(
                predecessor_id="p",
                successor_id="s2",
                reason="Ausgliederung",
                origin="manual_confirmed",
            ),
        ]
    )
    result = company_overview(repo, "p", AFTER)
    assert [(s.ciks, [g.boundary for g in s.segments]) for s in result.series] == [
        (("0000000101",), ["start"]),
        (("0000000102",), ["ambiguous_continuation"]),
    ]
