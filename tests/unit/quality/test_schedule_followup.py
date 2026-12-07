"""M2.17: follow-ups to the M2.13 filing schedule (hand-computed expectations)."""

from datetime import date
from decimal import Decimal

from research.quality import evaluate
from research.quality.report import expected_schedule

from .conftest import result
from .test_schedule import _fy, _plan, _q, _ts, _value


def _deadlines(res, plan):
    output = evaluate(res, expected_filings=plan)
    return dict(next(p for p in output.components if p.name == "freshness").inputs)


def _calendar_after_short_q1(as_of):
    # Calendar FY 2024 (month end); Q1 2025 closes on Friday 2025-03-28; Q2 missing.
    return result(
        _fy(date(2024, 1, 1), date(2024, 12, 31), date(2025, 2, 14)),
        _q(date(2025, 1, 1), date(2025, 3, 28), date(2025, 5, 2)),
        as_of=_ts(as_of),
    )


def test_month_end_calendar_projects_from_calendar_month_end_not_observed_end():
    res = _calendar_after_short_q1(date(2025, 9, 1))
    plan = expected_schedule(res)
    # Q2 = calendar quarter end 2025-06-30 (not 2025-03-28 + 3 months = 2025-06-28).
    assert _plan(plan) == [
        (date(2024, 12, 31), "10-K", date(2025, 2, 14)),
        (date(2025, 3, 28), "10-Q", date(2025, 5, 2)),
        (date(2025, 6, 30), "10-Q", None),
    ]
    assert plan[2].basis == "projected_calendar_month_end"
    inputs = _deadlines(res, plan)
    # 10-Q deadline 45 days: 2025-06-30 + 45 = 2025-08-14.
    assert inputs["filing_2.deadline"] == "2025-08-14"
    assert inputs["overdue_filings"] == Decimal(1)


def test_month_end_calendar_gap_not_due_before_calendar_deadline():
    # As of 2025-08-13 the Q2 deadline (2025-08-14) has not passed yet.
    res = _calendar_after_short_q1(date(2025, 8, 13))
    inputs = _deadlines(res, expected_schedule(res))
    assert inputs["overdue_filings"] == Decimal(0)
    assert inputs["due_filings"] == Decimal(2)


def _dei(end, form, filed, accession):
    value = _value(None, end, form, filed, kind="instant", accession=accession)
    fact = value.inputs[0].model_copy(
        update={"taxonomy": "dei", "concept": "EntityCommonStockSharesOutstanding"}
    )
    return value.model_copy(update={"metric": "shares_outstanding", "inputs": (fact,)})


def test_instant_only_filing_ignores_cover_page_date():
    # Q2 10-Q without durations: balance sheet instants 2025-12-31 (comparative) and
    # 2026-06-30, plus a dei cover-page date 2026-07-28. Its own period end is 2026-06-30.
    q2 = "0000000001-26-917002"
    res = result(
        _fy(date(2025, 1, 1), date(2025, 12, 31), date(2026, 2, 13)),
        _q(date(2026, 1, 1), date(2026, 3, 31), date(2026, 5, 6)),
        _value(None, date(2025, 12, 31), "10-Q", date(2026, 8, 5), kind="instant", accession=q2),
        _value(None, date(2026, 6, 30), "10-Q", date(2026, 8, 5), kind="instant", accession=q2),
        _dei(date(2026, 7, 28), "10-Q", date(2026, 8, 5), q2),
        as_of=_ts(date(2026, 9, 1)),
    )
    assert _plan(expected_schedule(res)) == [
        (date(2025, 12, 31), "10-K", date(2026, 2, 13)),
        (date(2026, 3, 31), "10-Q", date(2026, 5, 6)),
        (date(2026, 6, 30), "10-Q", date(2026, 8, 5)),
    ]


def test_filing_with_only_cover_page_instants_is_ignored():
    # Only a dei date (2026-07-10, inside the Q2 window) -> no own period end; Q2 stays
    # unobserved and projected to the calendar quarter end.
    res = result(
        _fy(date(2025, 1, 1), date(2025, 12, 31), date(2026, 2, 13)),
        _q(date(2026, 1, 1), date(2026, 3, 31), date(2026, 5, 6)),
        _dei(date(2026, 7, 10), "10-Q", date(2026, 8, 5), "0000000001-26-917003"),
        as_of=_ts(date(2026, 9, 1)),
    )
    plan = expected_schedule(res)
    assert _plan(plan) == [
        (date(2025, 12, 31), "10-K", date(2026, 2, 13)),
        (date(2026, 3, 31), "10-Q", date(2026, 5, 6)),
        (date(2026, 6, 30), "10-Q", None),
    ]
    assert plan[2].basis == "projected_calendar_month_end"
