"""Deterministic per-period tag selection and conservative, traceable arithmetic."""

from collections.abc import Iterable
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal, localcontext
from pathlib import Path

from research.domain import FinancialFact, MissingValue, facts_as_of

from .models import (
    Mapping,
    MetricMapping,
    MetricResult,
    NormalizationConfig,
    NormalizationResult,
    NormalizedValue,
    Period,
    Status,
)
from .periods import FiscalYear, fiscal_calendar, make_period

type Series = dict[Period, NormalizedValue]


def load_mapping(path: Path | None = None) -> Mapping:
    """The only I/O in the normalization core: read the versioned mapping JSON."""
    return Mapping.model_validate_json(
        (path or Path(__file__).with_name("mapping_v1_1.json")).read_bytes()
    )


def _cutoff(as_of: date | datetime) -> datetime:
    if isinstance(as_of, datetime):
        if as_of.tzinfo is None or as_of.utcoffset() is None:
            raise ValueError("As-of must be timezone-aware")
        return as_of.astimezone(UTC)
    return datetime.combine(as_of, time.max, tzinfo=UTC)


def _tag(fact: FinancialFact) -> str:
    return f"{fact.taxonomy}:{fact.concept}"


def _missing(
    definition: MetricMapping,
    period: Period,
    na: bool,
    reason: str = "not_reported",
) -> NormalizedValue:
    return NormalizedValue(
        metric=definition.metric,
        period=period,
        unit=definition.unit,
        status="not_applicable" if na else "not_reported",
        reason="sector_profile" if na else reason,
    )


def _present(value: NormalizedValue) -> bool:
    return value.value is not None


def _unit_matches(fact: FinancialFact, definition: MetricMapping) -> bool:
    currency = "USD" if definition.unit_type in {"monetary", "per_share"} else None
    return fact.unit == definition.unit and fact.currency == currency


def _store(series: Series, value: NormalizedValue) -> None:
    period = value.period
    if period.kind == "Q" and period.end is not None and _present(value):
        # A newly resolved boundary replaces its earlier undated gap slot.
        placeholders = [
            p
            for p in series
            if p.kind == "Q"
            and p.end is None
            and p.fiscal_year == period.fiscal_year
            and p.quarter == period.quarter
        ]
        for placeholder in placeholders:
            del series[placeholder]
    series[period] = value


def _sum_exact(values: tuple[Decimal, ...]) -> Decimal:
    # Align all decimal places before summing, independent of the ambient context.
    exponents = [v.as_tuple().exponent for v in values]
    assert all(isinstance(e, int) for e in exponents)
    lowest = min(int(e) for e in exponents)
    with localcontext() as context:
        context.prec = max(
            28, max(v.adjusted() for v in values) - lowest + len(str(len(values))) + 3
        )
        return sum(values, Decimal(0))


def _derived(
    definition: MetricMapping,
    period: Period,
    inputs: tuple[NormalizedValue, ...],
    formula: str,
    *,
    subtract: bool,
    assumptions: tuple[str, ...] = (),
) -> NormalizedValue:
    decimals = tuple(v.value for v in inputs)
    assert all(isinstance(v, Decimal) for v in decimals)
    # copy_negate is exact even under a small caller-supplied Decimal context.
    operands = tuple(
        v.copy_negate() if subtract and i else v
        for i, v in enumerate(decimals)
        if isinstance(v, Decimal)
    )
    facts: list[FinancialFact] = []
    for value in inputs:
        for fact in value.inputs:
            if fact not in facts:
                facts.append(fact)
    return NormalizedValue(
        metric=definition.metric,
        period=period,
        unit=definition.unit,
        status="derived",
        method="derived",
        value=_sum_exact(operands),
        formula=formula,
        selected_tags=tuple(dict.fromkeys(t for v in inputs for t in v.selected_tags)),
        inputs=tuple(facts),
        assumptions=tuple(
            dict.fromkeys((*assumptions, *(a for v in inputs for a in v.assumptions)))
        ),
    )


def _compatible(values: tuple[NormalizedValue, ...]) -> bool:
    return (
        bool(values)
        and all(_present(v) for v in values)
        and len({(v.metric, v.unit, v.selected_tags) for v in values}) == 1
    )


def _period_sort(period: Period) -> tuple[date, str, date, int]:
    return (period.end or date.max, period.kind, period.start or date.min, period.quarter or 0)


def _select(
    definition: MetricMapping,
    periods: tuple[Period, ...],
    facts: tuple[FinancialFact, ...],
    calendar_: tuple[FiscalYear, ...],
    config: NormalizationConfig,
    na: bool,
) -> Series:
    selected = {
        period: _missing(definition, period, na, period.calendar_issue or "not_reported")
        for period in periods
    }
    candidates: dict[Period, list[FinancialFact]] = {}
    for fact in facts:
        if _tag(fact) not in definition.tags:
            continue
        period = make_period(fact.period_start, fact.period_end, calendar_, config.windows)
        if (definition.period_type == "instant") != (period.kind == "instant"):
            continue
        candidates.setdefault(period, []).append(fact)
    for period, group in candidates.items():
        if period.calendar_issue == "ambiguous_fiscal_year":
            selected[period] = _missing(definition, period, na, period.calendar_issue)
            continue
        if period.kind == "other":
            selected[period] = _missing(definition, period, na, "unsupported_period")
            continue
        compatible = [
            f for f in group if _unit_matches(f, definition) and isinstance(f.value, Decimal)
        ]
        if not compatible:
            reason = (
                "unit_conflict"
                if any(not _unit_matches(f, definition) for f in group)
                else "not_reported"
            )
            selected[period] = _missing(definition, period, na, reason)
            continue
        # facts_as_of already resolved revisions; priority applies only within this exact period.
        fact = min(compatible, key=lambda f: definition.tags.index(_tag(f)))
        assert not isinstance(fact.value, MissingValue)
        selected[period] = NormalizedValue(
            metric=definition.metric,
            period=period,
            unit=definition.unit,
            value=fact.value,
            status="reported",
            method="reported",
            selected_tags=(_tag(fact),),
            inputs=(fact,),
        )
    return selected


def _cross_metric(
    all_series: dict[str, Series],
    definitions: dict[str, MetricMapping],
    target: str,
    left: str,
    right: str,
    na_metrics: frozenset[str],
    *,
    subtract: bool = True,
    reported_only: bool = False,
) -> None:
    if target in na_metrics or not {target, left, right} <= all_series.keys():
        return
    output = all_series[target]
    for period, lhs in all_series[left].items():
        rhs = all_series[right].get(period)
        current = output.get(period)
        if (
            _present(lhs)
            and rhs is not None
            and _present(rhs)
            and (not reported_only or lhs.status == rhs.status == "reported")
            and lhs.unit == rhs.unit == definitions[target].unit
            and (current is None or not _present(current))
        ):
            _store(
                output,
                _derived(
                    definitions[target],
                    period,
                    (lhs, rhs),
                    f"{left} {'-' if subtract else '+'} {right}",
                    subtract=subtract,
                ),
            )


def _equity(
    series: dict[str, Series],
    definitions: dict[str, MetricMapping],
    published: tuple[FinancialFact, ...],
    config: NormalizationConfig,
    na_metrics: frozenset[str],
    *,
    inclusive_fallback: bool = False,
) -> None:
    # Both directions require original reported inputs, so no circular inference is possible.
    _cross_metric(
        series,
        definitions,
        "equity",
        "equity_including_noncontrolling",
        "noncontrolling_interest",
        na_metrics,
        reported_only=True,
    )
    _cross_metric(
        series,
        definitions,
        "equity_including_noncontrolling",
        "equity",
        "noncontrolling_interest",
        na_metrics,
        subtract=False,
        reported_only=True,
    )
    if inclusive_fallback and {"equity", "equity_including_noncontrolling"} <= series.keys():
        assumption = "no_noncontrolling_interest_reported"
        nci_tags = set(config.noncontrolling_interest_tags)
        nci_tags.discard(
            "us-gaap:StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"
        )
        if "noncontrolling_interest" in definitions:
            nci_tags.update(definitions["noncontrolling_interest"].tags)
        for period, inclusive in series["equity_including_noncontrolling"].items():
            current = series["equity"].get(period)
            if (
                "equity" not in na_metrics
                and inclusive.status == "reported"
                and (current is None or not _present(current))
                and not any(
                    _tag(f) in nci_tags and f.period_start is None and f.period_end == period.end
                    for f in published
                )
            ):
                _store(
                    series["equity"],
                    _derived(
                        definitions["equity"],
                        period,
                        (inclusive,),
                        f"equity_including_noncontrolling (assumption: {assumption})",
                        subtract=False,
                        assumptions=(assumption,),
                    ),
                )
    target = "equity_including_noncontrolling"
    if target in na_metrics or not {target, "equity"} <= series.keys():
        return
    detection_tags = set(config.noncontrolling_interest_tags)
    # Mapping overrides must also guard assumptions if they introduce another NCI tag.
    for metric in (target, "noncontrolling_interest"):
        if metric in definitions:
            detection_tags.update(definitions[metric].tags)
    if any(_tag(f) in detection_tags for f in published):
        return
    assumption = "no_noncontrolling_interest_reported"
    for period, equity in series["equity"].items():
        current = series[target].get(period)
        if equity.status == "reported" and (current is None or not _present(current)):
            _store(
                series[target],
                _derived(
                    definitions[target],
                    period,
                    (equity,),
                    f"equity (assumption: {assumption})",
                    subtract=False,
                    assumptions=(assumption,),
                ),
            )


def _quarter_candidate(
    definition: MetricMapping,
    current: Series,
    span: FiscalYear,
    number: int,
    config: NormalizationConfig,
) -> NormalizedValue | None:
    if definition.unit_type not in {"monetary", "pure"}:
        return None
    values = tuple(current.values())
    upper_kind = {2: "H1", 3: "9M", 4: "FY"}[number]
    lower_kind = {2: "Q", 3: "H1", 4: "9M"}[number]
    upper = [
        v
        for v in values
        if v.period.kind == upper_kind
        and v.period.start == span.start
        and v.period.fiscal_year == span.year
        and _present(v)
    ]
    lower = [
        v
        for v in values
        if v.period.kind == lower_kind
        and v.period.start == span.start
        and v.period.fiscal_year == span.year
        and _present(v)
    ]
    for high in upper:
        for low in lower:
            assert low.period.end is not None and high.period.end is not None
            start = low.period.end + timedelta(days=1)
            period = make_period(start, high.period.end, (span,), config.windows)
            if period.kind == "Q" and period.quarter == number and _compatible((high, low)):
                return _derived(
                    definition,
                    period,
                    (high, low),
                    {2: "H1 - Q1", 3: "9M - H1", 4: "FY - 9M"}[number],
                    subtract=True,
                )
    if number != 4:
        return None
    # Alternative Q4: only a complete, adjacent Q1..Q3 chain starting at the FY start.
    qs = [
        next(
            (
                v
                for v in values
                if v.period.kind == "Q"
                and v.period.quarter == q
                and v.period.fiscal_year == span.year
                and _present(v)
            ),
            None,
        )
        for q in (1, 2, 3)
    ]
    if any(q is None for q in qs):
        return None
    discrete = tuple(q for q in qs if q is not None)
    for high in upper:
        assert discrete[-1].period.end is not None and high.period.end is not None
        period = make_period(
            discrete[-1].period.end + timedelta(days=1), high.period.end, (span,), config.windows
        )
        if (
            discrete[0].period.start == span.start
            and _adjacent(discrete)
            and _compatible((high, *discrete))
            and period.kind == "Q"
            and period.quarter == 4
        ):
            return _derived(
                definition, period, (high, *discrete), "FY - (Q1 + Q2 + Q3)", subtract=True
            )
    return None


def _adjacent(values: tuple[NormalizedValue, ...]) -> bool:
    return all(
        a.period.end is not None
        and b.period.start is not None
        and (b.period.start - a.period.end).days == 1
        for a, b in zip(values, values[1:], strict=False)
    )


def _quarters(
    definition: MetricMapping,
    current: Series,
    calendar_: tuple[FiscalYear, ...],
    config: NormalizationConfig,
    na: bool,
    cutoff: datetime,
) -> None:
    for span in calendar_:
        if span.issue is not None:
            continue
        for q in range(1, 5):
            existing = [
                v
                for v in current.values()
                if v.period.kind == "Q"
                and v.period.fiscal_year == span.year
                and v.period.quarter == q
            ]
            if any(_present(v) for v in existing):
                continue
            derived = (
                None if na or q == 1 else _quarter_candidate(definition, current, span, q, config)
            )
            if derived is not None:
                _store(current, derived)
                continue
            if existing:
                continue
            # Do not project future quarter dates; an absent boundary remains unspecified.
            known = [
                v
                for v in current.values()
                if v.period.fiscal_year == span.year
                and v.period.end is not None
                and v.period.end <= cutoff.date()
            ]
            max_q = max(
                (
                    {"Q": v.period.quarter or 0, "H1": 2, "9M": 3, "FY": 4}.get(v.period.kind, 0)
                    for v in known
                ),
                default=0,
            )
            if q <= max_q:
                reason = (
                    "non_additive"
                    if definition.unit_type in {"shares", "per_share"}
                    else (
                        "unit_conflict"
                        if any(v.reason == "unit_conflict" for v in known)
                        else "incomplete_or_incompatible_periods"
                    )
                )
                period = Period(kind="Q", fiscal_year=span.year, quarter=q)
                current[period] = _missing(definition, period, na, reason)


def _ttm(
    definition: MetricMapping,
    current: Series,
    na: bool,
    latest_end: date | None,
    calendar_: tuple[FiscalYear, ...],
) -> NormalizedValue:
    period = Period(kind="TTM", end=latest_end)
    if definition.period_type == "instant":
        # Instant is a stock, never a sum; retain the exact reported/derived provenance.
        available = [
            v
            for v in current.values()
            if _present(v) or v.reason in {"unit_conflict", "ambiguous_fiscal_year"}
        ]
        return (
            max(available, key=lambda v: v.period.end or date.min)
            if available
            else _missing(definition, Period(kind="instant"), na)
        )
    if na:
        return _missing(definition, period, True)
    if not calendar_:
        return _missing(definition, period, False, "fiscal_calendar_unknown")
    issues = {
        v.period.calendar_issue
        for v in current.values()
        if v.period.end == latest_end and v.period.calendar_issue is not None
    }
    if issues:
        reason = (
            "ambiguous_fiscal_year" if "ambiguous_fiscal_year" in issues else "fiscal_year_change"
        )
        return _missing(definition, period, False, reason)
    if definition.unit_type == "shares":
        return _missing(definition, period, False, "non_additive")
    qs = sorted(
        (
            v
            for v in current.values()
            if v.period.kind == "Q"
            and _present(v)
            and v.period.fiscal_year is not None
            and v.period.quarter is not None
        ),
        key=lambda v: _period_sort(v.period),
        reverse=True,
    )
    by_end: dict[date, list[NormalizedValue]] = {}
    for quarter in qs:
        assert quarter.period.end is not None
        by_end.setdefault(quarter.period.end, []).append(quarter)

    def ending_at(
        last: NormalizedValue, count: int, same_family: bool
    ) -> tuple[NormalizedValue, ...]:
        if count == 1:
            return (last,)
        if last.period.start is None:
            return ()
        for previous in by_end.get(last.period.start - timedelta(days=1), ()):
            if same_family and not _compatible((previous, last)):
                continue
            prefix = ending_at(previous, count - 1, same_family)
            if prefix:
                return (*prefix, last)
        return ()

    chain: tuple[NormalizedValue, ...] = ()

    def slot(period: Period) -> tuple[int, int] | None:
        quarter = (
            period.quarter if period.kind == "Q" else {"H1": 2, "9M": 3, "FY": 4}.get(period.kind)
        )
        if period.fiscal_year is None or quarter is None:
            return None
        return period.fiscal_year, quarter

    target_slots = {slot(v.period) for v in current.values() if v.period.end == latest_end}
    target_slots.discard(None)
    # Keep freshness at the company-quarter level, without letting a later broken
    # date variant displace an otherwise complete chain for that same quarter.
    endings = [q for q in qs if slot(q.period) in target_slots]
    for last in endings:
        chain = ending_at(last, 4, True)
        if chain:
            break
    if not chain:
        reason = (
            "incompatible_tag_family"
            if any(ending_at(last, 4, False) for last in endings)
            else "four_contiguous_quarters_required"
        )
        return _missing(definition, period, False, reason)
    period = Period(kind="TTM", start=chain[0].period.start, end=chain[-1].period.end)
    return _derived(definition, period, chain, "Q1 + Q2 + Q3 + Q4", subtract=False)


def normalize(
    facts: Iterable[FinancialFact],
    as_of: date | datetime,
    *,
    sic: int | None = None,
    config: NormalizationConfig | None = None,
    mapping: Mapping | None = None,
) -> NormalizationResult:
    """Normalize one company. Date cutoffs include the entire UTC day.

    Inputs may already be filtered; filtering again protects all calendar inference and
    derivations from future revisions. Exact ties follow domain.facts_as_of semantics.
    """
    config = config or NormalizationConfig()
    mapping = mapping or load_mapping()
    cutoff = _cutoff(as_of)
    original = tuple(facts)
    companies = {f.company_id for f in original}
    if len(companies) > 1:
        raise ValueError("Normalization accepts facts of exactly one company")
    if sic is not None and (type(sic) is not int or not 1 <= sic <= 9999):
        raise ValueError("SIC must be an integer between 1 and 9999")
    visible = tuple(f for f in facts_as_of(original, cutoff) if f.period_end <= cutoff.date())
    profile = next(
        (
            p
            for p in config.sector_profiles
            if sic is not None and any(lo <= sic <= hi for lo, hi in p.sic_ranges)
        ),
        None,
    )
    na_metrics = frozenset(profile.not_applicable if profile else ())
    calendar_ = fiscal_calendar(visible, config)
    periods = {
        make_period(f.period_start, f.period_end, calendar_, config.windows) for f in visible
    }
    for span in calendar_:
        if span.observed and span.issue != "fiscal_year_change":
            periods.add(make_period(span.start, span.end, calendar_, config.windows))
            periods.add(make_period(None, span.end, calendar_, config.windows))
    definitions = {d.metric: d for d in mapping.metrics}
    series = {
        d.metric: _select(
            d,
            tuple(
                sorted(
                    (p for p in periods if ((p.kind == "instant") == (d.period_type == "instant"))),
                    key=_period_sort,
                )
            ),
            visible,
            calendar_,
            config,
            d.metric in na_metrics,
        )
        for d in mapping.metrics
    }
    if config.derive_equity:
        _equity(
            series,
            definitions,
            tuple(f for f in original if f.filed_at <= cutoff),
            config,
            na_metrics,
            inclusive_fallback=mapping.version == "1.1.0",
        )
    if mapping.version == "1.1.0":
        _cross_metric(
            series,
            definitions,
            "net_income",
            "profit_loss",
            "net_income_noncontrolling",
            na_metrics,
            reported_only=True,
        )
    if config.derive_liabilities:
        _cross_metric(
            series,
            definitions,
            "liabilities",
            "liabilities_and_equity",
            "equity_including_noncontrolling",
            na_metrics,
        )
    if config.derive_gross_profit:
        _cross_metric(series, definitions, "gross_profit", "revenue", "cost_of_revenue", na_metrics)
    for d in mapping.metrics:
        if d.period_type == "duration":
            _quarters(d, series[d.metric], calendar_, config, d.metric in na_metrics, cutoff)
    if config.derive_gross_profit:
        # Revenue and cost can have different reporting shapes (YTD versus discrete).
        # Apply the same fallback again once their discrete quarters exist.
        _cross_metric(series, definitions, "gross_profit", "revenue", "cost_of_revenue", na_metrics)
    # All company duration observations define the latest requested quarter, so stale
    # four-quarter chains cannot masquerade as current TTM when newer data is missing.
    latest_end = max(
        (
            p.end
            for p in periods
            if p.end is not None
            and (p.fiscal_year is not None or p.calendar_issue is not None)
            and p.kind in {"Q", "H1", "9M", "FY"}
        ),
        default=None,
    )
    results = []
    for d in mapping.metrics:
        current = series[d.metric]
        values = tuple(sorted(current.values(), key=lambda v: _period_sort(v.period)))
        status: Status = "not_applicable" if d.metric in na_metrics else "not_reported"
        if any(v.status == "reported" for v in values):
            status = "reported"
        elif any(v.status == "derived" for v in values):
            status = "derived"
        results.append(
            MetricResult(
                metric=d.metric,
                status=status,
                values=values,
                ttm=_ttm(d, current, d.metric in na_metrics, latest_end, calendar_),
            )
        )
    return NormalizationResult(
        mapping=mapping,
        config=config,
        as_of=cutoff,
        company_id=next(iter(companies), None),
        sic=sic,
        sector_profile=profile.name if profile else None,
        metrics=tuple(results),
    )
