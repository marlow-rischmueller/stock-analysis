"""Inclusive duration windows and calendars inferred without SEC fy/fp fields."""

import calendar
from collections import Counter
from datetime import date, timedelta

from research.domain import FinancialFact

from .models import (
    CalendarIssue,
    NormalizationConfig,
    NormalizationModel,
    Period,
    PeriodKind,
    PeriodWindows,
)

DEFAULT_WINDOWS = PeriodWindows()


def classify_period(
    start: date | None,
    end: date,
    windows: PeriodWindows = DEFAULT_WINDOWS,
) -> PeriodKind | None:
    if start is None:
        return "instant"
    days = (end - start).days + 1
    ranges: tuple[tuple[PeriodKind, int, int], ...] = (
        ("Q", windows.q_min, windows.q_max),
        ("H1", windows.h1_min, windows.h1_max),
        ("9M", windows.m9_min, windows.m9_max),
        ("FY", windows.fy_min, windows.fy_max),
    )
    for kind, lower, upper in ranges:
        if lower <= days <= upper:
            return kind
    return None


class FiscalYear(NormalizationModel):
    start: date
    end: date
    year: int
    observed: bool = True
    issue: CalendarIssue | None = None


def _year_label(end: date, config: NormalizationConfig) -> int:
    return end.year - (end.month == 1 and end.day <= config.fiscal_year_january_cutoff_day)


def anniversary(day: date, year: int, weekly: bool) -> date:
    """Same fiscal date in ``year``: month end stays month end; 52/53-week years use the
    nearest same weekday (within +-3 days)."""
    last = calendar.monthrange(year, day.month)[1]
    month_end = day.day == calendar.monthrange(day.year, day.month)[1]
    target = date(year, day.month, last if month_end and not weekly else min(day.day, last))
    if weekly:
        delta = (day.weekday() - target.weekday() + 3) % 7 - 3
        target += timedelta(days=delta)
    return target


_anniversary = anniversary  # pre-M2.17 private name, kept for compatibility


def fiscal_calendar(
    facts: tuple[FinancialFact, ...],
    config: NormalizationConfig,
) -> tuple[FiscalYear, ...]:
    spans = sorted(
        {
            (f.period_start, f.period_end)
            for f in facts
            if f.form in {"10-K", "10-K/A"}
            and f.period_start is not None
            and classify_period(f.period_start, f.period_end, config.windows) == "FY"
        }
    )
    observed = [
        FiscalYear(start=start, end=end, year=_year_label(end, config))
        for start, end in spans
        if start is not None
    ]
    transitions: set[tuple[date, date]] = set()
    for previous, following in zip(observed, observed[1:], strict=False):
        start = previous.end + timedelta(days=1)
        end = following.start - timedelta(days=1)
        if 0 < (end - start).days + 1 < config.windows.fy_min:
            transitions.add((start, end))
    for fact in facts:
        fact_start, fact_end = fact.period_start, fact.period_end
        if (
            fact_start is None
            or fact.form not in {"10-K", "10-K/A", "10-KT", "10-KT/A"}
            or not 0 < (fact_end - fact_start).days + 1 < config.windows.fy_min
        ):
            continue
        # Annual filings also contain ordinary quarterly comparisons: those inside
        # a known full FY are not transition filings.
        if any(span.start <= fact_start <= fact_end <= span.end for span in observed):
            continue
        if fact.form in {"10-KT", "10-KT/A"} or any(
            fact_start == span.end + timedelta(days=1) or fact_end == span.start - timedelta(days=1)
            for span in observed
        ):
            transitions.add((fact_start, fact_end))
    blocked = [
        FiscalYear(start=start, end=end, year=_year_label(end, config), issue="fiscal_year_change")
        for start, end in sorted(transitions)
    ]
    collisions = Counter(span.year for span in observed)
    observed = [
        span.model_copy(update={"issue": "ambiguous_fiscal_year"})
        if collisions[span.year] > 1
        else span
        for span in observed
    ]
    projected: dict[tuple[date, date], FiscalYear] = {}
    known_years = {span.year for span in observed}
    for span in sorted(observed, key=lambda span: span.end):
        if span.issue is not None:
            continue
        weekly = (span.end - span.start).days + 1 in {364, 371}
        for delta in range(-config.fiscal_projection_years, config.fiscal_projection_years + 1):
            year = span.end.year + delta
            if delta == 0 or not 2 <= year <= 9998:
                continue
            if delta == 1:
                start = span.end + timedelta(days=1)
                end = anniversary(span.end, year, weekly)
            elif delta == -1:
                end = span.start - timedelta(days=1)
                start = anniversary(end, year - 1, weekly) + timedelta(days=1)
            else:
                end = anniversary(span.end, year, weekly)
                start = anniversary(span.end, year - 1, weekly) + timedelta(days=1)
            label = _year_label(end, config)
            if label in known_years or any(
                other.start <= end and start <= other.end for other in (*observed, *blocked)
            ):
                continue
            # Only project where facts actually exist; a calendar is not a data observation.
            if any(start <= f.period_end <= end for f in facts):
                projected[(start, end)] = FiscalYear(
                    start=start, end=end, year=label, observed=False
                )
    candidates = (*observed, *projected.values())
    collisions = Counter(span.year for span in candidates)
    resolved = [
        span.model_copy(update={"issue": "ambiguous_fiscal_year"})
        if collisions[span.year] > 1
        else span
        for span in candidates
    ]
    return tuple(sorted((*resolved, *blocked), key=lambda span: (span.end, span.start)))


def make_period(
    start: date | None,
    end: date,
    calendar_: tuple[FiscalYear, ...],
    windows: PeriodWindows,
) -> Period:
    kind = classify_period(start, end, windows) or "other"
    issues = [
        span.issue
        for span in calendar_
        if span.issue is not None and span.start <= end and (start or end) <= span.end
    ]
    if issues:
        issue: CalendarIssue = (
            "ambiguous_fiscal_year" if "ambiguous_fiscal_year" in issues else "fiscal_year_change"
        )
        return Period(kind=kind, start=start, end=end, calendar_issue=issue)
    matches = [
        span
        for span in calendar_
        if span.issue is None and span.start <= (start or end) <= end <= span.end
    ]
    # An observed period always takes precedence over a projection.
    matches.sort(key=lambda span: (not span.observed, span.end))
    span = matches[0] if matches else None
    year = span.year if span else None
    quarter = None
    if span and kind == "Q":
        elapsed = classify_period(span.start, end, windows)
        quarter = {"Q": 1, "H1": 2, "9M": 3, "FY": 4}.get(elapsed or "")
    if kind in {"FY", "H1", "9M"} and span and start != span.start:
        year = None
    return Period(kind=kind, start=start, end=end, fiscal_year=year, quarter=quarter)
