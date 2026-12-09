"""M2.13: filing schedule derived from observed period ends (hand-computed expectations)."""

import random
from datetime import UTC, date, datetime
from decimal import Decimal

from research.domain import FinancialFact, Provenance
from research.normalization.models import NormalizedValue, Period
from research.quality import evaluate
from research.quality import report as schedule_module
from research.quality.report import expected_schedule

from .conftest import result


def _ts(day):
    return datetime(day.year, day.month, day.day, 12, tzinfo=UTC)


def _fact(start, end, form, filed, accession, concept="revenue"):
    return FinancialFact(
        company_id="test",
        taxonomy="us-gaap",
        concept=concept,
        value=Decimal(1),
        unit="USD",
        currency="USD",
        period_start=start,
        period_end=end,
        fiscal_year=end.year,
        fiscal_period="FY",
        form=form,
        accession=accession,
        filed_at=_ts(filed),
        provenance=Provenance(
            snapshot_id="fixture", provider="sec", original_field=concept, retrieved_at=_ts(filed)
        ),
    )


_counter = iter(range(1, 10_000))


def _value(start, end, form, filed, *, kind="Q", issue=None, accession=None, metric="revenue"):
    accession = accession or f"0000000001-26-{next(_counter):06d}"
    return NormalizedValue(
        metric=metric,
        value=Decimal(1),
        unit="USD",
        status="reported",
        method="reported",
        period=Period(kind=kind, start=start, end=end, calendar_issue=issue),
        inputs=(_fact(start, end, form, filed, accession),),
        selected_tags=(f"us-gaap:{metric}",),
    )


def _fy(start, end, filed, form="10-K"):
    return _value(start, end, form, filed, kind="FY")


def _q(start, end, filed, form="10-Q", accession=None):
    return _value(start, end, form, filed, accession=accession)


def _plan(entries):
    return [(e.period_end, e.form, e.filed_at.date() if e.filed_at else None) for e in entries]


def _freshness(res, plan):
    output = evaluate(res, expected_filings=plan)
    part = next(p for p in output.components if p.name == "freshness")
    return dict(part.inputs), part.score


def _ko(*, q2=True, as_of=date(2026, 12, 1), extra=()):
    """KO-like: calendar FY, but quarters end 2026-04-03 / 07-03 / 10-02."""
    values = [
        _q(date(2025, 1, 1), date(2025, 3, 28), date(2025, 4, 25)),
        _q(date(2025, 3, 29), date(2025, 6, 27), date(2025, 7, 25)),
        _q(date(2025, 6, 28), date(2025, 9, 26), date(2025, 10, 24)),
        _fy(date(2025, 1, 1), date(2025, 12, 31), date(2026, 2, 20)),
        _q(date(2026, 1, 1), date(2026, 4, 3), date(2026, 4, 28)),
        _q(date(2026, 7, 4), date(2026, 10, 2), date(2026, 10, 28)),
        *extra,
    ]
    if q2:
        values.append(_q(date(2026, 4, 4), date(2026, 7, 3), date(2026, 7, 28)))
    return result(*values, as_of=_ts(as_of))


def test_ko_like_quarter_ends_are_not_overdue():
    res = _ko()
    plan = expected_schedule(res)
    assert _plan(plan) == [
        (date(2025, 12, 31), "10-K", date(2026, 2, 20)),
        (date(2026, 4, 3), "10-Q", date(2026, 4, 28)),
        (date(2026, 7, 3), "10-Q", date(2026, 7, 28)),
        (date(2026, 10, 2), "10-Q", date(2026, 10, 28)),
    ]
    assert [e.basis for e in plan] == [
        "observed_fiscal_year_end",
        "observed_period_end",
        "observed_period_end",
        "observed_period_end",
    ]
    inputs, score = _freshness(res, plan)
    assert inputs["due_filings"] == Decimal(4)
    assert inputs["overdue_filings"] == Decimal(0)
    assert score == Decimal(100)


def test_ko_like_real_gap_stays_overdue():
    res = _ko(q2=False)
    plan = expected_schedule(res)
    # Q2 nominal = 2026-04-03 + 3 months = 2026-07-03; not observed -> conservative latest
    # end inside the 14-day window: 2026-07-17 (deadline 45 days -> 2026-08-31 < as-of).
    assert _plan(plan) == [
        (date(2025, 12, 31), "10-K", date(2026, 2, 20)),
        (date(2026, 4, 3), "10-Q", date(2026, 4, 28)),
        (date(2026, 7, 17), "10-Q", None),
        (date(2026, 10, 2), "10-Q", date(2026, 10, 28)),
    ]
    assert plan[2].basis == "projected_from_observed_cadence"
    inputs, score = _freshness(res, plan)
    assert inputs["overdue_filings"] == Decimal(1)
    assert score == Decimal(75)


def test_52_53_week_year_with_14_week_quarter():
    # FY2022: 2021-09-26..2022-09-24 (364 days, Saturday). FY2023 has 53 weeks:
    # Q1 14 weeks to 2022-12-31, then 13 weeks each to 2023-04-01, 07-01, 09-30.
    values = [
        _fy(date(2021, 9, 26), date(2022, 9, 24), date(2022, 10, 28)),
        _q(date(2022, 9, 25), date(2022, 12, 31), date(2023, 2, 3)),
        _q(date(2023, 1, 1), date(2023, 4, 1), date(2023, 5, 5)),
        _q(date(2023, 4, 2), date(2023, 7, 1), date(2023, 8, 4)),
        _value(None, date(2023, 9, 30), "10-K", date(2023, 11, 3), kind="instant"),
    ]
    res = result(*values, as_of=_ts(date(2023, 11, 10)))
    plan = expected_schedule(res)
    assert _plan(plan) == [
        (date(2022, 9, 24), "10-K", date(2022, 10, 28)),
        (date(2022, 12, 31), "10-Q", date(2023, 2, 3)),
        (date(2023, 4, 1), "10-Q", date(2023, 5, 5)),
        (date(2023, 7, 1), "10-Q", date(2023, 8, 4)),
        (date(2023, 9, 30), "10-K", date(2023, 11, 3)),
    ]
    inputs, _ = _freshness(res, plan)
    assert inputs["overdue_filings"] == Decimal(0)


def _boundary(day):
    values = [
        _fy(date(2025, 1, 1), date(2025, 12, 31), date(2026, 2, 20)),
        _q(date(2026, 1, 1), date(2026, 3, 31) if day is None else day, date(2026, 5, 1)),
    ]
    return result(*values, as_of=_ts(date(2026, 6, 1)))


def test_window_boundary_inside_is_matched():
    # Nominal Q1 end 2026-03-31; +14 days is still inside the default window.
    plan = expected_schedule(_boundary(date(2026, 4, 14)))
    assert _plan(plan)[1] == (date(2026, 4, 14), "10-Q", date(2026, 5, 1))


def test_window_boundary_outside_is_not_assessable():
    res = _boundary(date(2026, 4, 15))
    plan, reason = schedule_module.schedule_assessment(res)
    assert plan == ()
    assert reason is not None and "unexpected_period_end" in reason
    assert expected_schedule(res) == ()


def test_fiscal_year_change_after_anchor_is_not_assessable():
    values = [
        _fy(date(2024, 1, 1), date(2024, 12, 31), date(2025, 2, 20)),
        _q(date(2025, 1, 1), date(2025, 3, 31), date(2025, 5, 1)),
        _value(
            date(2025, 1, 1),
            date(2025, 6, 30),
            "10-KT",
            date(2025, 8, 15),
            kind="H1",
            issue="fiscal_year_change",
        ),
    ]
    res = result(*values, as_of=_ts(date(2025, 12, 1)))
    plan, reason = schedule_module.schedule_assessment(res)
    assert plan == ()
    assert reason is not None and "fiscal_year_change" in reason


def test_new_fiscal_year_after_transition_is_regular_anchor():
    values = [
        _fy(date(2024, 1, 1), date(2024, 12, 31), date(2025, 2, 20)),
        _value(
            date(2025, 1, 1),
            date(2025, 6, 30),
            "10-KT",
            date(2025, 8, 15),
            kind="H1",
            issue="fiscal_year_change",
        ),
        _fy(date(2025, 7, 1), date(2026, 6, 30), date(2026, 8, 20)),
        _q(date(2026, 7, 1), date(2026, 9, 30), date(2026, 11, 2)),
    ]
    res = result(*values, as_of=_ts(date(2026, 12, 1)))
    assert _plan(expected_schedule(res)) == [
        (date(2026, 6, 30), "10-K", date(2026, 8, 20)),
        (date(2026, 9, 30), "10-Q", date(2026, 11, 2)),
    ]


def test_amendment_counts_once_with_earliest_filing():
    amended = _q(date(2026, 1, 1), date(2026, 4, 3), date(2026, 6, 1), form="10-Q/A")
    res = _ko(extra=(amended,))
    plan = expected_schedule(res)
    assert len(plan) == 4
    assert _plan(plan)[1] == (date(2026, 4, 3), "10-Q", date(2026, 4, 28))


def test_amendment_alone_satisfies_expectation():
    values = [
        _fy(date(2025, 1, 1), date(2025, 12, 31), date(2026, 2, 20)),
        _q(date(2026, 1, 1), date(2026, 4, 3), date(2026, 6, 1), form="10-Q/A"),
    ]
    res = result(*values, as_of=_ts(date(2026, 6, 15)))
    assert _plan(expected_schedule(res))[1] == (date(2026, 4, 3), "10-Q", date(2026, 6, 1))


def test_two_close_facts_only_one_assignment():
    near = _q(date(2026, 1, 1), date(2026, 4, 5), date(2026, 4, 29))
    res = _ko(extra=(near,))
    plan = expected_schedule(res)
    assert len(plan) == 4
    assert [e.period_end for e in plan].count(date(2026, 4, 3)) == 1
    assert date(2026, 4, 5) not in [e.period_end for e in plan]


def test_equidistant_candidates_are_ambiguous():
    values = [
        _fy(date(2025, 1, 1), date(2025, 12, 31), date(2026, 2, 20)),
        _q(date(2026, 1, 1), date(2026, 3, 29), date(2026, 4, 29)),
        _q(date(2026, 1, 1), date(2026, 4, 2), date(2026, 4, 30)),
    ]
    res = result(*values, as_of=_ts(date(2026, 6, 1)))
    plan, reason = schedule_module.schedule_assessment(res)
    assert plan == ()
    assert reason is not None and "ambiguous" in reason


def test_calendar_month_end_behaviour_unchanged():
    values = [
        _q(date(2024, 1, 1), date(2024, 3, 31), date(2024, 5, 1)),
        _q(date(2024, 4, 1), date(2024, 6, 30), date(2024, 8, 1)),
        _q(date(2024, 7, 1), date(2024, 9, 30), date(2024, 11, 1)),
        _fy(date(2024, 1, 1), date(2024, 12, 31), date(2025, 2, 20)),
        _q(date(2025, 1, 1), date(2025, 3, 31), date(2025, 5, 1)),
        _q(date(2025, 7, 1), date(2025, 9, 30), date(2025, 11, 1)),
    ]
    res = result(*values, as_of=_ts(date(2025, 12, 1)))
    plan = expected_schedule(res)
    # Same ends as the previous calendar-month-end projection; missing Q2 keeps 06-30.
    assert _plan(plan) == [
        (date(2024, 12, 31), "10-K", date(2025, 2, 20)),
        (date(2025, 3, 31), "10-Q", date(2025, 5, 1)),
        (date(2025, 6, 30), "10-Q", None),
        (date(2025, 9, 30), "10-Q", date(2025, 11, 1)),
    ]
    inputs, _ = _freshness(res, plan)
    assert inputs["overdue_filings"] == Decimal(1)


def test_schedule_is_deterministic_under_input_order():
    res = _ko(extra=(_q(date(2026, 1, 1), date(2026, 4, 5), date(2026, 4, 29)),))
    baseline = expected_schedule(res)
    values = [v for m in res.metrics for v in m.values]
    for seed in range(5):
        random.Random(seed).shuffle(values)
        shuffled = result(*values, as_of=res.as_of)
        assert expected_schedule(shuffled) == baseline


def test_report_states_schedule_reason(tmp_path):
    res = _boundary(date(2026, 4, 15))
    _, reason = schedule_module.schedule_assessment(res)
    assert reason is not None
    lines = schedule_module.schedule_lines(res)
    assert any("nicht bewertbar" in line and "unexpected_period_end" in line for line in lines)


def test_filing_with_comparative_and_cover_instants_counts_for_own_period():
    # Real 10-Qs also carry instants at the previous quarter end and a cover-page date.
    # The filing's own period is the latest reported duration end (2026-06-30).
    q2 = "0000000001-26-900002"
    values = [
        _fy(date(2025, 1, 1), date(2025, 12, 31), date(2026, 2, 13)),
        _q(date(2026, 1, 1), date(2026, 3, 31), date(2026, 5, 6)),
        _value(None, date(2026, 3, 31), "10-Q", date(2026, 8, 5), kind="instant", accession=q2),
        _q(date(2026, 4, 1), date(2026, 6, 30), date(2026, 8, 5), accession=q2),
        _value(None, date(2026, 7, 28), "10-Q", date(2026, 8, 5), kind="instant", accession=q2),
    ]
    res = result(*values, as_of=_ts(date(2026, 9, 1)))
    assert _plan(expected_schedule(res)) == [
        (date(2025, 12, 31), "10-K", date(2026, 2, 13)),
        (date(2026, 3, 31), "10-Q", date(2026, 5, 6)),
        (date(2026, 6, 30), "10-Q", date(2026, 8, 5)),
    ]


def test_twelve_month_duration_from_10q_is_no_fiscal_year_anchor():
    # A trailing-12-month value reported in a 10-Q is not a fiscal year end.
    values = [
        _fy(date(2025, 1, 1), date(2025, 12, 31), date(2026, 2, 6)),
        _q(date(2026, 1, 1), date(2026, 3, 31), date(2026, 4, 30)),
        _fy(date(2025, 4, 1), date(2026, 3, 31), date(2026, 4, 30), form="10-Q"),
    ]
    res = result(*values, as_of=_ts(date(2026, 6, 1)))
    assert _plan(expected_schedule(res)) == [
        (date(2025, 12, 31), "10-K", date(2026, 2, 6)),
        (date(2026, 3, 31), "10-Q", date(2026, 4, 30)),
    ]
