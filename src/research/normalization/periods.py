"""Inclusive duration windows and calendars inferred without SEC fy/fp fields."""

import calendar
from collections import Counter
from datetime import date, timedelta

from research.domain import FinancialFact

from .models import NormalizationConfig, NormalizationModel, Period, PeriodKind, PeriodWindows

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
    observed: bool = True

    @property
    def year(self) -> int:
        return self.end.year


def _anniversary(day: date, year: int, weekly: bool) -> date:
    last = calendar.monthrange(year, day.month)[1]
    month_end = day.day == calendar.monthrange(day.year, day.month)[1]
    target = date(year, day.month, last if month_end and not weekly else min(day.day, last))
    if weekly:
        delta = (day.weekday() - target.weekday() + 3) % 7 - 3
        target += timedelta(days=delta)
    return target


def fiscal_calendar(
    facts: tuple[FinancialFact, ...],
    config: NormalizationConfig,
) -> tuple[FiscalYear, ...]:
    spans = Counter(
        (f.period_start, f.period_end)
        for f in facts
        if f.form in {"10-K", "10-K/A"}
        and f.period_start is not None
        and classify_period(f.period_start, f.period_end, config.windows) == "FY"
    )
    # Conflicting same-end windows: most independently reported tags, then latest start.
    by_end: dict[date, tuple[date, int]] = {}
    for (start, end), count in spans.items():
        assert start is not None
        if end not in by_end or (count, start) > (by_end[end][1], by_end[end][0]):
            by_end[end] = (start, count)
    observed = [FiscalYear(start=start, end=end) for end, (start, _) in by_end.items()]
    projected: dict[int, FiscalYear] = {}
    known_years = {span.year for span in observed}
    for span in sorted(observed, key=lambda span: span.end):
        weekly = (span.end - span.start).days + 1 in {364, 371}
        for delta in range(-config.fiscal_projection_years, config.fiscal_projection_years + 1):
            year = span.year + delta
            if year in known_years or not 2 <= year <= 9998:
                continue
            if delta == 1:
                start = span.end + timedelta(days=1)
                end = _anniversary(span.end, year, weekly)
            elif delta == -1:
                end = span.start - timedelta(days=1)
                start = _anniversary(end, year - 1, weekly) + timedelta(days=1)
            else:
                end = _anniversary(span.end, year, weekly)
                start = _anniversary(span.end, year - 1, weekly) + timedelta(days=1)
            # Only project where facts actually exist; a calendar is not a data observation.
            if any(start <= f.period_end <= end for f in facts):
                projected[year] = FiscalYear(start=start, end=end, observed=False)
    return tuple(sorted((*observed, *projected.values()), key=lambda span: (span.end, span.start)))


def make_period(
    start: date | None,
    end: date,
    calendar_: tuple[FiscalYear, ...],
    windows: PeriodWindows,
) -> Period:
    kind = classify_period(start, end, windows) or "other"
    matches = [span for span in calendar_ if span.start <= (start or end) <= end <= span.end]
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
