"""M2.14b2b: Normalisierung und Qualität je Historienreihe (synthetische Handfälle).

XOM-Muster (E80): Redomiciliation 1:1, alter CIK 0000034088 bis 2026-07-01, neue
Holding 0002115436 ab 2026-07-01. Erwartungen sind von Hand gerechnet:
Q4/2025 = FY2025 400 - 9M/2025 300 = 100; TTM Q3/2026 = 100 + 105 + 110 + 115 = 430.
"""

import random
import socket
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from research.domain import (
    CompanyLink,
    FinancialFact,
    HistoryContinuity,
    IssuerCikLink,
    Provenance,
)
from research.domain.queries import NO_CONTINUITY_REASON
from research.history import build_series
from research.normalization import normalize
from research.quality import evaluate

OLD = "0000034088"
NEW = "0002115436"
CHANGE = date(2026, 7, 1)
AFTER_Q3 = date(2026, 11, 30)
BEFORE_Q3 = date(2026, 10, 15)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("History series must stay offline")

    monkeypatch.setattr(socket, "socket", forbidden)


def stamp(day):
    return datetime(day.year, day.month, day.day, 21, tzinfo=UTC)


def fact(cik, start, end, value, *, filed, seq, fp, form="10-Q", company_id=None):
    accession = f"{cik}-{filed.year % 100:02d}-{seq:06d}"
    return FinancialFact(
        company_id=company_id or f"sec:{cik}",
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


def old_facts(company_id=None):
    kw = {"company_id": company_id}
    return (
        # 10-Q Q3/2025
        fact(OLD, D(2025, 7, 1), D(2025, 9, 30), 100, filed=D(2025, 10, 31), seq=1, fp="Q3", **kw),
        fact(OLD, D(2025, 1, 1), D(2025, 9, 30), 300, filed=D(2025, 10, 31), seq=1, fp="Q3", **kw),
        # 10-K FY2025
        fact(
            OLD,
            D(2025, 1, 1),
            D(2025, 12, 31),
            400,
            filed=D(2026, 2, 20),
            seq=2,
            fp="FY",
            form="10-K",
            **kw,
        ),
        # 10-Q Q1/2026 mit Vergleichszahl Q1/2025
        fact(OLD, D(2026, 1, 1), D(2026, 3, 31), 105, filed=D(2026, 5, 1), seq=3, fp="Q1", **kw),
        fact(OLD, D(2025, 1, 1), D(2025, 3, 31), 95, filed=D(2026, 5, 1), seq=3, fp="Q1", **kw),
    )


def new_facts(q3_2025_comparative=100, company_id=None):
    kw = {"company_id": company_id}
    return (
        # 10-Q Q2/2026 der neuen Holding mit Vergleichszahlen
        fact(NEW, D(2026, 4, 1), D(2026, 6, 30), 110, filed=D(2026, 8, 4), seq=1, fp="Q2", **kw),
        fact(NEW, D(2026, 1, 1), D(2026, 6, 30), 215, filed=D(2026, 8, 4), seq=1, fp="Q2", **kw),
        fact(NEW, D(2025, 4, 1), D(2025, 6, 30), 105, filed=D(2026, 8, 4), seq=1, fp="Q2", **kw),
        fact(NEW, D(2025, 1, 1), D(2025, 6, 30), 200, filed=D(2026, 8, 4), seq=1, fp="Q2", **kw),
        # 10-Q Q3/2026 mit Vergleichszahlen Q3/2025 und 9M/2025
        fact(NEW, D(2026, 7, 1), D(2026, 9, 30), 115, filed=D(2026, 11, 3), seq=2, fp="Q3", **kw),
        fact(NEW, D(2026, 1, 1), D(2026, 9, 30), 330, filed=D(2026, 11, 3), seq=2, fp="Q3", **kw),
        fact(
            NEW,
            D(2025, 7, 1),
            D(2025, 9, 30),
            q3_2025_comparative,
            filed=D(2026, 11, 3),
            seq=2,
            fp="Q3",
            **kw,
        ),
        fact(NEW, D(2025, 1, 1), D(2025, 9, 30), 300, filed=D(2026, 11, 3), seq=2, fp="Q3", **kw),
    )


def section(issuer, cik, start, end=None):
    return IssuerCikLink(
        issuer_id=issuer,
        cik=cik,
        valid_from=start,
        valid_to=end,
        origin="official_filing",
        evidence=f"Beleg {issuer}/{cik}",
    )


XOM_SECTIONS = (section("xom", OLD, D(1990, 1, 1), CHANGE), section("xom", NEW, CHANGE))


def comparable(x, y, value=True):
    return HistoryContinuity(
        from_issuer_id=x.issuer_id,
        from_cik=x.cik,
        to_issuer_id=y.issuer_id,
        to_cik=y.cik,
        comparable=value,
        same_reporting_entity=value,
        no_structural_break=value,
        reason="Redomiciliation 1:1" if value else "nicht vergleichbar",
        evidence="10-Q Q3/2026 Note 1, Rule 12g-3(a)",
    )


XOM_CONTINUITY = (comparable(*XOM_SECTIONS),)


def link(p, s, kind, on):
    return CompanyLink(
        predecessor_id=p,
        successor_id=s,
        reason="Strukturereignis",
        origin="official_filing",
        kind=kind,
        effective_on=on,
    )


def revenue(result):
    return next(m for m in result.metrics if m.metric == "revenue")


def value_at(metric, start, end):
    return next(v for v in metric.values if v.period.start == start and v.period.end == end)


def origin_ciks(series, facts):
    return {origin.cik for f in facts for origin in series.origin_of(f)}


def xom(as_of, continuity=XOM_CONTINUITY, new=None, **kwargs):
    return build_series(
        "xom",
        XOM_SECTIONS,
        (),
        continuity,
        {OLD: old_facts(), NEW: new if new is not None else new_facts()},
        as_of,
        **kwargs,
    )


# (a) XOM-Fall ----------------------------------------------------------------


def test_comparable_redomiciliation_is_one_series_with_both_ciks():
    result = xom(AFTER_Q3)
    assert len(result.series) == 1
    series = result.current
    assert series is result.series[0]
    assert series.ciks == (OLD, NEW)
    assert [s.boundary for s in series.segments] == ["start", "continued"]
    assert series.boundary == "start"
    assert series.series_id == "series:xom:0"
    assert len(series.facts) == len(old_facts()) + len(new_facts())
    assert {f.company_id for f in series.facts} == {"series:xom:0"}
    assert result.unassigned == ()


def test_comparable_redomiciliation_builds_q3_ttm_from_old_quarters():
    series = xom(AFTER_Q3).current
    normalized = normalize(series.facts, AFTER_Q3)
    assert normalized.company_id == "series:xom:0"
    ttm = revenue(normalized).ttm
    assert ttm.value == Decimal(430)
    assert (ttm.period.start, ttm.period.end) == (D(2025, 10, 1), D(2026, 9, 30))
    assert origin_ciks(series, ttm.inputs) == {OLD, NEW}
    # Q4/2025 = FY2025 (alter CIK) - 9M/2025 (jüngste Revision: Vergleichszahl neuer CIK)
    q4 = value_at(revenue(normalized), D(2025, 10, 1), D(2025, 12, 31))
    assert q4.value == Decimal(100)
    q1 = value_at(revenue(normalized), D(2026, 1, 1), D(2026, 3, 31))
    assert origin_ciks(series, q1.inputs) == {OLD}


def test_original_company_id_cik_and_accession_remain_traceable():
    series = xom(AFTER_Q3).current
    normalized = normalize(series.facts, AFTER_Q3)
    q1 = value_at(revenue(normalized), D(2026, 1, 1), D(2026, 3, 31))
    (origin,) = series.origin_of(q1.inputs[0])
    assert origin.cik == OLD
    assert origin.fact.company_id == f"sec:{OLD}"
    assert origin.fact.accession == f"{OLD}-26-000003"
    assert origin.fact == old_facts()[3]
    assert q1.inputs[0].accession == f"{OLD}-26-000003"
    assert q1.inputs[0].provenance == old_facts()[3].provenance


def test_without_comparability_two_series_break_visible_and_no_ttm():
    result = xom(AFTER_Q3, continuity=())
    assert [s.ciks for s in result.series] == [(OLD,), (NEW,)]
    current = result.current
    assert current.ciks == (NEW,)
    assert current.boundary == "no_continuity"
    assert current.reason == NO_CONTINUITY_REASON
    assert current.series_id == f"sec:{NEW}"
    assert {f.company_id for f in current.facts} == {f"sec:{NEW}"}
    normalized = normalize(current.facts, AFTER_Q3)
    assert revenue(normalized).ttm.value is None
    used = [f for m in normalized.metrics for v in (*m.values, m.ttm) for f in v.inputs]
    assert used
    assert origin_ciks(current, used) == {NEW}
    quality = evaluate(normalized, history=current.segments)
    breaks = [f for f in quality.findings if f.rule_id == "history_break"]
    assert len(breaks) == 1
    measured = dict(breaks[0].measured)
    assert measured["boundary"] == "no_continuity"
    assert measured["reason"] == NO_CONTINUITY_REASON
    assert measured["cik"] == NEW
    assert breaks[0].period.end == CHANGE


def test_not_comparable_record_breaks_with_record_reason():
    result = xom(AFTER_Q3, continuity=(comparable(*XOM_SECTIONS, value=False),))
    assert len(result.series) == 2
    assert result.current.boundary == "not_comparable"
    assert result.current.reason == "nicht vergleichbar"


def test_comparable_series_has_no_break_finding():
    series = xom(AFTER_Q3).current
    quality = evaluate(normalize(series.facts, AFTER_Q3), history=series.segments)
    assert not [f for f in quality.findings if f.rule_id.startswith("history_")]


# (b) Fusion und Abspaltung --------------------------------------------------


def test_merger_breaks_even_with_comparability_record():
    a = section("a", "101", D(2020, 1, 1), CHANGE)
    b = section("b", "201", D(2020, 1, 1), CHANGE)
    c = section("c", "301", CHANGE)
    facts = {
        "101": old_facts(company_id="a"),
        "201": old_facts(company_id="b"),
        "301": new_facts(company_id="c"),
    }
    result = build_series(
        "c",
        (a, b, c),
        (link("a", "c", "merger", CHANGE), link("b", "c", "merger", CHANGE)),
        (comparable(a, c),),
        facts,
        AFTER_Q3,
    )
    assert len(result.series) == 3
    current = result.current
    assert current.ciks == ("0000000301",)
    assert current.boundary == "merger"
    assert {f.company_id for f in current.facts} == {"c"}
    assert revenue(normalize(current.facts, AFTER_Q3)).ttm.value is None


def test_spin_off_breaks_and_parent_facts_stay_out():
    parent = section("p", "101", D(2020, 1, 1))
    child = section("s", "201", CHANGE)
    result = build_series(
        "s",
        (parent, child),
        (link("p", "s", "spin_off", CHANGE),),
        (comparable(parent, child),),
        {"101": old_facts(company_id="p"), "201": new_facts(company_id="s")},
        AFTER_Q3,
    )
    current = result.current
    assert current.ciks == ("0000000201",)
    assert current.boundary == "spin_off"
    assert all(origin.cik == "0000000201" for origin in current.origins)
    assert len(current.facts) == len(new_facts())


# (c) Doppelte Vergleichszahl -------------------------------------------------


@pytest.mark.parametrize(
    "comparative,as_of,expected,cik",
    [
        (100, AFTER_Q3, 100, NEW),
        (100, BEFORE_Q3, 100, OLD),
        (101, AFTER_Q3, 101, NEW),
        (101, BEFORE_Q3, 100, OLD),
    ],
)
def test_duplicate_comparative_is_a_revision_later_filing_wins(comparative, as_of, expected, cik):
    series = xom(as_of, new=new_facts(q3_2025_comparative=comparative)).current
    q3 = value_at(revenue(normalize(series.facts, as_of)), D(2025, 7, 1), D(2025, 9, 30))
    assert q3.value == Decimal(expected)
    assert len(q3.inputs) == 1
    assert origin_ciks(series, q3.inputs) == {cik}


# (d) Stichtag ----------------------------------------------------------------


def test_as_of_before_change_knows_only_the_old_cik():
    as_of = D(2026, 6, 15)
    result = xom(as_of)
    assert [s.ciks for s in result.series] == [(OLD,)]
    current = result.current
    assert current.series_id == f"sec:{OLD}"
    assert current.segments[0].valid_to is None
    # All filings under the new CIK arrive after this cutoff.
    assert result.unassigned == ()


def test_change_day_makes_new_cik_visible():
    assert xom(CHANGE).current.ciks == (OLD, NEW)


def test_merger_link_after_as_of_is_not_known():
    a = section("a", "101", D(2020, 1, 1), CHANGE)
    c = section("c", "301", CHANGE)
    result = build_series(
        "c",
        (a, c),
        (link("a", "c", "merger", CHANGE),),
        (),
        {"101": old_facts(company_id="a"), "301": new_facts(company_id="c")},
        D(2026, 6, 30),
    )
    assert result.series == ()
    assert result.current is None


def test_recorded_comparability_counts_only_from_recording_time():
    recorded = {
        XOM_SECTIONS[0]: stamp(D(1990, 1, 1)),
        XOM_SECTIONS[1]: stamp(D(2026, 7, 1)),
        XOM_CONTINUITY[0]: stamp(D(2026, 11, 20)),
    }
    before = xom(D(2026, 11, 10), recorded_at=recorded)
    assert [s.ciks for s in before.series] == [(OLD,), (NEW,)]
    assert before.current.boundary == "no_continuity"
    after = xom(D(2026, 11, 25), recorded_at=recorded)
    assert after.current.ciks == (OLD, NEW)


def test_unrecorded_confirmation_is_conservatively_unknown():
    recorded = {XOM_SECTIONS[0]: stamp(D(1990, 1, 1)), XOM_SECTIONS[1]: stamp(CHANGE)}
    result = xom(AFTER_Q3, recorded_at=recorded)
    assert len(result.series) == 2
    assert result.current.boundary == "no_continuity"


def test_recorded_section_after_as_of_is_unknown():
    recorded = {
        XOM_SECTIONS[0]: stamp(D(1990, 1, 1)),
        XOM_SECTIONS[1]: stamp(D(2026, 12, 1)),
        XOM_CONTINUITY[0]: stamp(D(2026, 12, 1)),
    }
    result = xom(AFTER_Q3, recorded_at=recorded)
    assert [s.ciks for s in result.series] == [(OLD,)]


# (e) Regression: Emittent ohne Wechsel --------------------------------------


@pytest.mark.parametrize("company_id", [None, "xom-intern"])
def test_issuer_without_change_is_identical_to_direct_call(company_id):
    facts = old_facts(company_id=company_id)
    result = build_series(
        "xom", (section("xom", OLD, D(1990, 1, 1)),), (), (), {OLD: facts}, D(2026, 6, 15)
    )
    (series,) = result.series
    assert series.facts == facts
    assert series.series_id == (company_id or f"sec:{OLD}")
    direct = normalize(facts, D(2026, 6, 15))
    via_series = normalize(series.facts, D(2026, 6, 15))
    assert via_series == direct
    assert evaluate(via_series, history=series.segments) == evaluate(direct)


def test_cik_keys_accept_integers_and_short_strings():
    result = build_series(
        "xom", (section("xom", OLD, D(1990, 1, 1)),), (), (), {34088: old_facts()}, AFTER_Q3
    )
    assert result.current.ciks == (OLD,)


def test_one_cik_with_several_company_ids_is_rejected():
    mixed = (*old_facts(), *old_facts(company_id="other"))
    with pytest.raises(ValueError):
        build_series("xom", XOM_SECTIONS, (), (), {OLD: mixed}, AFTER_Q3)


# (f) Eigenschaft: keine Fakten aus fremden CIKs ------------------------------


def random_universe(rng):
    issuers = ["a", "b"]
    ciks = {"a": ["0000000101", "0000000102"], "b": ["0000000201", "0000000202"]}
    sections = []
    for issuer in issuers:
        count = rng.choice([1, 2])
        if count == 1:
            # Nachfolger b kann erst mit dem Wechsel entstehen (Fortsetzung über Emittenten).
            start = rng.choice([D(2024, 1, 1), CHANGE]) if issuer == "b" else D(2024, 1, 1)
            end = rng.choice([None, CHANGE]) if issuer == "a" else None
            sections.append(section(issuer, ciks[issuer][0], start, end))
        else:
            sections.append(section(issuer, ciks[issuer][0], D(2024, 1, 1), CHANGE))
            sections.append(section(issuer, ciks[issuer][1], CHANGE))
    links = []
    if rng.random() < 0.6:
        kind = rng.choice([None, "merger", "spin_off", "reorganization", "other"])
        on = rng.choice([None, CHANGE])
        links.append(link("a", "b", kind, on))
    pairs = [(x, y) for x in sections for y in sections if x != y]
    continuity = []
    # Natürliche Übergänge (eigener CIK-Wechsel, a → b) bevorzugt belegen.
    natural = [(x, y) for x, y in zip(sections, sections[1:], strict=False)]
    for x, y in natural:
        if rng.random() < 0.6:
            continuity.append(comparable(x, y))
    pairs = [pair for pair in pairs if pair not in natural]
    for x, y in rng.sample(pairs, k=min(len(pairs), rng.randint(0, 3))):
        continuity.append(comparable(x, y, value=rng.random() < 0.8))
    facts = {}
    for index, cik in enumerate(c for issuer in issuers for c in ciks[issuer]):
        rows = []
        for year in (2025, 2026):
            for q, (start, end) in enumerate(
                [((1, 1), (3, 31)), ((4, 1), (6, 30)), ((7, 1), (9, 30))], start=1
            ):
                if rng.random() < 0.7:
                    rows.append(
                        fact(
                            cik,
                            D(year, *start),
                            D(year, *end),
                            rng.randint(1, 500),
                            filed=D(year, end[0] + 1, 10 + index),
                            seq=year * 10 + q,
                            fp=f"Q{q}",
                        )
                    )
            if rng.random() < 0.7 and year == 2025:
                rows.append(
                    fact(
                        cik,
                        D(year, 1, 1),
                        D(year, 12, 31),
                        rng.randint(500, 2000),
                        filed=D(year + 1, 2, 10 + index),
                        seq=year * 10 + 9,
                        fp="FY",
                        form="10-K",
                    )
                )
        facts[cik] = tuple(rows)
    return sections, links, continuity, facts


def test_property_no_normalized_value_comes_from_a_cik_outside_its_series():
    rng = random.Random(20261208)
    checked = 0
    merged = 0
    across = 0
    for _ in range(400):
        sections, links, continuity, facts = random_universe(rng)
        for issuer in ("a", "b"):
            try:
                result = build_series(issuer, sections, links, continuity, facts, AFTER_Q3)
            except ValueError:
                continue
            for series in result.series:
                allowed = set(series.ciks)
                merged += len(allowed) > 1
                across += len({s.issuer_id for s in series.segments}) > 1
                assert {o.cik for o in series.origins} <= allowed
                assert len(series.origins) == len(series.facts)
                normalized = normalize(series.facts, AFTER_Q3)
                for metric in normalized.metrics:
                    for value in (*metric.values, metric.ttm):
                        for used in value.inputs:
                            origins = series.origin_of(used)
                            assert origins
                            assert {o.cik for o in origins} <= allowed
                            checked += 1
    assert checked > 500
    assert merged > 30
    assert across >= 3  # Abdeckungsuntergrenze des Generators, keine Fachaussage


def test_undated_link_to_successor_without_known_section_is_not_known():
    # Nachfolger s entsteht erst 2027; zum Stichtag ist der undatierte Link unbekannt und
    # macht den belegten eigenen CIK-Wechsel von xom nicht mehrdeutig.
    later = section("s", "0000000901", D(2027, 1, 1))
    result = build_series(
        "xom",
        (*XOM_SECTIONS, later),
        (link("xom", "s", None, None),),
        XOM_CONTINUITY,
        {OLD: old_facts(), NEW: new_facts()},
        AFTER_Q3,
    )
    assert [s.ciks for s in result.series] == [(OLD, NEW)]
    assert result.current.segments[1].boundary == "continued"


# Review 1 (B1/H1): eine CIK in mehreren Reihen --------------------------------

REUSED = "0000000777"
OTHER = "0000000888"
REUSE_SECTIONS = (
    section("r", REUSED, D(2022, 1, 1), D(2024, 6, 1)),
    section("r", OTHER, D(2024, 6, 1), D(2025, 9, 1)),
    section("r", REUSED, D(2025, 9, 1)),
)


def reused_fact(filed, seq):
    return fact(REUSED, D(2023, 1, 1), D(2023, 3, 31), seq, filed=filed, seq=seq, fp="Q1")


REUSED_FACTS = {
    "before": reused_fact(D(2024, 5, 31), 1),
    "boundary_day": reused_fact(D(2024, 6, 1), 2).model_copy(update={"concept": "OtherRevenues"}),
    "gap": reused_fact(D(2025, 1, 15), 3),
    "restart_day": reused_fact(D(2025, 9, 1), 4),
    "after": reused_fact(D(2026, 3, 1), 5),
}


def reused_series():
    return build_series(
        "r",
        REUSE_SECTIONS,
        (),
        (),
        {
            REUSED: tuple(REUSED_FACTS.values()),
            OTHER: (
                fact(OTHER, D(2024, 7, 1), D(2024, 9, 30), 9, filed=D(2024, 11, 1), seq=9, fp="Q3"),
            ),
        },
        AFTER_Q3,
    )


def originals(series):
    return [origin.fact for origin in series.origins]


def test_cik_in_several_series_is_assigned_by_filing_day():
    result = reused_series()
    assert [s.ciks for s in result.series] == [(REUSED,), (OTHER,), (REUSED,)]
    first, middle, last = result.series
    assert originals(first) == [REUSED_FACTS["before"]]
    assert originals(last) == [REUSED_FACTS["restart_day"], REUSED_FACTS["after"]]
    assert [f for _, f in result.unassigned] == [REUSED_FACTS["boundary_day"], REUSED_FACTS["gap"]]
    assert {cik for cik, _ in result.unassigned} == {REUSED}
    assert [o.cik for o in middle.origins] == [OTHER]


@pytest.mark.parametrize("event", ["start", "end", "reuse", "capture"])
def test_reused_cik_and_gap_are_outside_the_earlier_issuers_only_series(event):
    start, end, restart = D(2024, 1, 1), D(2024, 6, 1), D(2025, 9, 1)
    old = section("former", REUSED, start, end)
    new = section("later", REUSED, restart)
    early = reused_fact(D(2023, 12, 31), 10)
    owned = reused_fact(start, 11)
    gap = reused_fact(end, 12)
    reused = reused_fact(restart, 13)
    capture = stamp(restart) + timedelta(days=1)
    recorded = {old: stamp(D(2023, 12, 30)), new: capture}
    inputs = {REUSED: (early, owned, gap, reused)}

    # One fact key across four filings. Jan 1 belongs to the old issuer, Jun 1
    # is in the gap, and Sep 1 belongs to the new issuer once its link is known.
    boundary, old_origins, new_origins, latest_outside_old = {
        "start": (stamp(start), ([], [owned], [owned]), ([], [], []), (early,) * 3),
        "end": (stamp(end), ([owned],) * 3, ([], [], []), (early, gap, gap)),
        "reuse": (stamp(restart), ([owned],) * 3, ([], [], []), (gap, reused, reused)),
        "capture": (capture, ([owned],) * 3, ([], [reused], [reused]), (reused,) * 3),
    }[event]
    for i, delta in enumerate((-1, 0, 1)):
        cutoff = boundary + timedelta(microseconds=delta)
        earlier = build_series("former", (old, new), (), (), inputs, cutoff, recorded_at=recorded)
        later = build_series("later", (old, new), (), (), inputs, cutoff, recorded_at=recorded)
        assert [o.fact for s in earlier.series for o in s.origins] == old_origins[i]
        assert [o.fact for s in later.series for o in s.origins] == new_origins[i]
        assert earlier.unassigned == ((REUSED, latest_outside_old[i]),)


@pytest.mark.parametrize("repeat_recorded_late", [False, True])
def test_continuity_stops_when_a_repeated_transition_becomes_visible(repeat_recorded_late):
    a1 = section("r", OLD, D(2022, 1, 1), D(2023, 1, 1))
    b1 = section("r", NEW, D(2023, 1, 1), D(2024, 1, 1))
    a2 = section("r", OLD, D(2024, 1, 1), D(2025, 1, 1))
    b2 = section("r", NEW, D(2025, 1, 1))
    record = comparable(a1, b1)
    first = datetime.combine(b1.valid_from, datetime.min.time(), tzinfo=UTC)
    capture = first + timedelta(days=2)
    repeat = datetime.combine(b2.valid_from, datetime.min.time(), tzinfo=UTC)
    repeat_capture = repeat + timedelta(days=1) if repeat_recorded_late else capture
    records = {
        a1: first - timedelta(days=1),
        b1: first,
        a2: capture,
        b2: repeat_capture,
        record: capture,
    }
    one_bridge = ["start", "continued", "no_continuity"]
    split = ["start", "ambiguous_continuation", "no_continuity", "ambiguous_continuation"]
    for boundary, expected in (
        (first, (["start"], ["start", "no_continuity"], ["start", "no_continuity"])),
        (capture, (["start", "no_continuity"], ["start", "continued"], ["start", "continued"])),
        (max(repeat, repeat_capture), (one_bridge, split, split)),
    ):
        for delta, boundaries in zip((-1, 0, 1), expected, strict=True):
            cutoff = boundary + timedelta(microseconds=delta)
            result = build_series(
                "r", (a1, b1, a2, b2), (), (record,), {}, cutoff, recorded_at=records
            )
            assert [s.boundary for row in result.series for s in row.segments] == boundaries
            if boundaries == split:
                assert len(result.series) == 4
                for index in (1, 3):
                    reason = result.series[index].reason
                    assert reason and "Wiederholter CIK-Übergang" in reason


def test_series_keep_only_known_facts_and_resolve_comparatives_within_each_series():
    original = REUSED_FACTS["before"]
    old_revision = original.model_copy(update={"value": Decimal(110)})
    new_filing = REUSED_FACTS["after"]
    observed = new_filing.filed_at + timedelta(microseconds=1)
    comparison = original.model_copy(
        update={
            "value": Decimal(210),
            "accession": new_filing.accession,
            "filed_at": new_filing.filed_at,
            "provenance": new_filing.provenance.model_copy(update={"retrieved_at": observed}),
        }
    )
    for cutoff, expected in [(new_filing.filed_at, None), (observed, comparison)]:
        result = build_series(
            "r", REUSE_SECTIONS, (), (), {REUSED: (original, old_revision, comparison)}, cutoff
        )
        first, _, last = result.series
        assert originals(first) == [original, old_revision]
        assert originals(last) == ([] if expected is None else [expected])
        assert result.unassigned == ()
        selected = value_at(
            revenue(normalize(first.facts, cutoff)), original.period_start, original.period_end
        )
        assert selected.value == 110
        if expected is not None:
            selected = value_at(
                revenue(normalize(last.facts, cutoff)), original.period_start, original.period_end
            )
            assert selected.value == 210


def test_unassigned_facts_keep_latest_known_revision_across_and_within_accessions():
    gap = REUSED_FACTS["gap"]
    different_accession = reused_fact(D(2024, 8, 1), 2)
    observed = stamp(D(2026, 10, 1)) + timedelta(microseconds=19)
    correction = gap.model_copy(
        update={
            "value": Decimal(110),
            "provenance": gap.provenance.model_copy(update={"retrieved_at": observed}),
        }
    )
    rows = (gap, different_accession, correction)
    for delta, expected in [(-1, gap), (0, correction), (1, correction)]:
        cutoff = observed + timedelta(microseconds=delta)
        result = build_series("r", REUSE_SECTIONS, (), (), {REUSED: rows}, cutoff)
        assert result.unassigned == ((REUSED, expected),)
        assert all(not series.facts for series in result.series)


@pytest.mark.parametrize(
    "changes",
    [
        {"concept": "OtherRevenues"},
        {"unit": "EUR", "currency": "EUR"},
        {"period_start": D(2023, 1, 2)},
        {"period_end": D(2023, 3, 30)},
    ],
)
def test_unassigned_facts_keep_distinct_keys(changes):
    gap = REUSED_FACTS["gap"]
    other = gap.model_copy(update=changes)
    result = build_series("r", REUSE_SECTIONS, (), (), {REUSED: (gap, other)}, AFTER_Q3)
    assert result.unassigned == ((REUSED, gap), (REUSED, other))


def test_unassigned_filing_starts_counting_at_its_retrieval():
    gap = REUSED_FACTS["gap"]
    observed = stamp(D(2026, 10, 1))
    delayed = gap.model_copy(
        update={"provenance": gap.provenance.model_copy(update={"retrieved_at": observed})}
    )
    for delta, expected in [(-1, ()), (0, ((REUSED, delayed),)), (1, ((REUSED, delayed),))]:
        cutoff = observed + timedelta(microseconds=delta)
        result = build_series("r", REUSE_SECTIONS, (), (), {REUSED: (delayed,)}, cutoff)
        assert result.unassigned == expected


def test_series_sharing_a_cik_get_distinct_series_ids():
    first, middle, last = reused_series().series
    assert first.series_id == "series:r:0"
    assert last.series_id == "series:r:2"
    assert middle.series_id == f"sec:{OTHER}"
    assert {f.company_id for f in first.facts} == {"series:r:0"}
    assert {f.company_id for f in last.facts} == {"series:r:2"}
    assert normalize(first.facts, AFTER_Q3).company_id != normalize(last.facts, AFTER_Q3).company_id
    assert first.origin_of(first.facts[0])[0].fact.company_id == f"sec:{REUSED}"


# M2.14b2f (F21): Erfassungszeit unbekannt -----------------------------------


def test_unknown_capture_time_keeps_approximation_and_is_flagged():
    recorded = {
        XOM_SECTIONS[0]: stamp(D(1990, 1, 1)),
        XOM_SECTIONS[1]: stamp(CHANGE),
        XOM_CONTINUITY[0]: None,  # Altbestand ohne recorded_at
    }
    result = xom(D(2026, 9, 30), recorded_at=recorded)
    assert result.current.ciks == (OLD, NEW)
    assert result.recorded_unknown == XOM_CONTINUITY
    assert result.lookback_risk is True


def test_fully_recorded_run_has_no_lookback_flag():
    recorded = {
        XOM_SECTIONS[0]: stamp(D(1990, 1, 1)),
        XOM_SECTIONS[1]: stamp(CHANGE),
        XOM_CONTINUITY[0]: stamp(D(2026, 11, 3)),
    }
    for as_of in (D(2026, 9, 30), D(2026, 11, 3), AFTER_Q3):
        result = xom(as_of, recorded_at=recorded)
        assert result.recorded_unknown == ()
        assert result.lookback_risk is False
    assert len(xom(D(2026, 9, 30), recorded_at=recorded).series) == 2
    assert len(xom(D(2026, 11, 3), recorded_at=recorded).series) == 1


def test_without_recorded_mapping_every_used_entry_is_flagged():
    assert xom(AFTER_Q3).recorded_unknown == (*XOM_SECTIONS, *XOM_CONTINUITY)
    assert xom(AFTER_Q3).lookback_risk is True
    # Vor dem Wechsel: nur der alte Abschnitt wird genutzt; Vergleichbarkeit ohne
    # sichtbaren Nachfolgeabschnitt bleibt unberücksichtigt.
    assert xom(D(2026, 6, 15)).recorded_unknown == (XOM_SECTIONS[0],)


def test_unknown_capture_time_of_a_link_is_flagged_only_when_used():
    a = section("a", "101", D(2020, 1, 1), CHANGE)
    c = section("c", "301", CHANGE)
    merger = link("a", "c", "merger", CHANGE)
    recorded = {a: stamp(D(2020, 1, 1)), c: stamp(CHANGE), merger: None}
    facts = {"101": old_facts(company_id="a"), "301": new_facts(company_id="c")}
    used = build_series("c", (a, c), (merger,), (), facts, AFTER_Q3, recorded_at=recorded)
    assert used.current.boundary == "merger"
    assert used.recorded_unknown == (merger,)
    early = build_series("c", (a, c), (merger,), (), facts, D(2026, 6, 30), recorded_at=recorded)
    assert early.recorded_unknown == ()
    assert early.lookback_risk is False


# M2.14b2f (F23) --------------------------------------------------------------


def test_same_company_id_in_several_series_gets_distinct_series_ids():
    result = build_series(
        "xom",
        XOM_SECTIONS,
        (),
        (),
        {OLD: old_facts(company_id="xom"), NEW: new_facts(company_id="xom")},
        AFTER_Q3,
    )
    first, second = result.series
    assert first.series_id == "series:xom:0"
    assert second.series_id == "series:xom:1"
    assert {f.company_id for f in first.facts} == {"series:xom:0"}
    assert {f.company_id for f in second.facts} == {"series:xom:1"}
    assert (
        normalize(first.facts, AFTER_Q3).company_id != normalize(second.facts, AFTER_Q3).company_id
    )
    assert {o.fact.company_id for o in (*first.origins, *second.origins)} == {"xom"}
    # Revisionen derselben Reihe fallen weiterhin zusammen; nichts wechselt die Reihe.
    assert origin_ciks(first, first.facts) == {OLD}
    assert origin_ciks(second, second.facts) == {NEW}


def test_link_effective_on_the_as_of_day_is_known():
    a = section("a", "101", D(2020, 1, 1), CHANGE)
    c = section("c", "301", CHANGE)
    facts = {"101": old_facts(company_id="a"), "301": new_facts(company_id="c")}
    on_day = build_series("c", (a, c), (link("a", "c", "merger", CHANGE),), (), facts, CHANGE)
    assert on_day.current.ciks == ("0000000301",)
    assert on_day.current.boundary == "merger"
    assert len(on_day.series) == 2
    next_day = link("a", "c", "merger", D(2026, 7, 2))
    early = build_series("c", (a, c), (next_day,), (), facts, CHANGE)
    assert [s.ciks for s in early.series] == [("0000000301",)]
    assert early.current.boundary == "start"


def test_evening_eastern_acceptance_counts_for_the_eastern_day():
    # 2024-06-01 01:30 UTC = 2024-05-31 21:30 EDT: Annahme noch am Vortag (ET).
    evening = reused_fact(D(2024, 5, 31), 6).model_copy(
        update={"filed_at": datetime(2024, 6, 1, 1, 30, tzinfo=UTC)}
    )
    # 2025-09-01 03:59 UTC = 2025-08-31 23:59 EDT: vor dem Neustart des Abschnitts.
    late = reused_fact(D(2025, 8, 31), 7).model_copy(
        update={"filed_at": datetime(2025, 9, 1, 3, 59, tzinfo=UTC)}
    )
    # 2025-12-01 04:30 UTC = 2025-11-30 23:30 EST (Winterzeit, UTC-5).
    winter = reused_fact(D(2025, 11, 30), 8).model_copy(
        update={"filed_at": datetime(2025, 12, 1, 4, 30, tzinfo=UTC)}
    )
    result = build_series("r", REUSE_SECTIONS, (), (), {REUSED: (evening, late, winter)}, AFTER_Q3)
    first, _, last = result.series
    assert originals(first) == [evening]
    assert [f for _, f in result.unassigned] == [late]
    assert originals(last) == [winter]


def test_date_only_filing_at_midnight_utc_keeps_its_calendar_day():
    # Reiner Datumswert (00:00 UTC) = SEC-Einreichungsdatum, keine Umrechnung nach ET.
    boundary = reused_fact(D(2024, 6, 1), 9).model_copy(
        update={"filed_at": datetime(2024, 6, 1, tzinfo=UTC)}
    )
    restart = reused_fact(D(2025, 9, 1), 10).model_copy(
        update={"filed_at": datetime(2025, 9, 1, tzinfo=UTC)}
    )
    result = build_series("r", REUSE_SECTIONS, (), (), {REUSED: (boundary, restart)}, AFTER_Q3)
    first, _, last = result.series
    assert originals(first) == []
    assert [f for _, f in result.unassigned] == [boundary]
    assert originals(last) == [restart]
