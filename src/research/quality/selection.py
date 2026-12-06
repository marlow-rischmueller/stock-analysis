"""Meaningful valuation periods and the scope of critical findings."""

from datetime import date

from research.normalization.models import NormalizationResult, NormalizedValue, Period

from .models import Finding, QualityConfig

BALANCE_METRICS = frozenset(
    {"assets", "liabilities", "equity", "equity_including_noncontrolling", "liabilities_and_equity"}
)


def _dated(v: NormalizedValue) -> date:
    return v.period.end or date.min


def valuation_values(
    result: NormalizationResult,
    names: tuple[str, ...],
    config: QualityConfig,
) -> tuple[NormalizedValue | None, ...]:
    """Ignore cross-metric placeholder dates, never backfill a current real gap."""
    metrics = {m.metric: m for m in result.metrics}
    definitions = {d.metric: d for d in result.mapping.metrics}
    balance_dates = [
        v.period.end
        for m in result.metrics
        if m.metric in BALANCE_METRICS
        for v in m.values
        if v.period.kind == "instant"
        and v.period.end
        and (v.value is not None or v.reason in {"unit_conflict", "ambiguous_fiscal_year"})
    ]
    balance_end = max(balance_dates, default=None)
    selected: list[NormalizedValue | None] = []
    for name in names:
        metric = metrics.get(name)
        if metric is None:
            selected.append(None)
            continue
        if metric.status == "not_applicable":
            selected.append(
                max(
                    (v for v in metric.values if v.status == "not_applicable"),
                    key=_dated,
                    default=None,
                )
                or metric.ttm
            )
            continue
        definition = definitions.get(name)
        if definition is not None and definition.period_type == "instant":
            meaningful = tuple(
                v
                for v in metric.values
                if v.period.kind == "instant"
                and (v.value is not None or v.reason in {"unit_conflict", "ambiguous_fiscal_year"})
            )
            own = max(meaningful, key=_dated, default=None)
            end = max(
                (d for d in (balance_end, own.period.end if own else None) if d), default=None
            )
            candidates = (
                tuple(
                    v for v in metric.values if v.period.kind == "instant" and v.period.end == end
                )
                if end
                else meaningful
            )
            picked = max(candidates, key=lambda v: v.model_dump_json(), default=None)
            if picked is None and end is not None:
                picked = NormalizedValue(
                    metric=name,
                    unit=definition.unit,
                    period=Period(kind="instant", end=end),
                    status="not_reported",
                    reason="not_reported",
                )
            selected.append(picked or metric.ttm)
            continue
        stub = max(
            (v for v in metric.values if v.period.calendar_issue == "fiscal_year_change"),
            key=_dated,
            default=None,
        )
        latest_fy = max(
            (v for v in metric.values if v.period.kind == "FY" and v.period.calendar_issue is None),
            key=_dated,
            default=None,
        )
        if stub is not None and (latest_fy is None or _dated(stub) > _dated(latest_fy)):
            ttm = metric.ttm
            if (
                ttm.value is not None
                and ttm.period.kind == "TTM"
                and ttm.period.start is not None
                and _dated(ttm) >= _dated(stub)
                and result.config.windows.fy_min
                <= (_dated(ttm) - ttm.period.start).days + 1
                <= result.config.windows.fy_max
            ):
                selected.append(ttm)
            else:
                selected.append(
                    NormalizedValue(
                        metric=name,
                        unit=metric.ttm.unit,
                        period=stub.period,
                        status="not_reported",
                        reason="fiscal_year_change",
                    )
                )
            continue
        if config.critical_basis == "ttm":
            selected.append(metric.ttm)
            continue
        candidates = tuple(
            v
            for v in metric.values
            if v.period.kind == "FY"
            and (v.period.fiscal_year is not None or v.period.calendar_issue)
        )
        if config.critical_basis == "latest":
            candidates = tuple(
                v
                for v in metric.values
                if v.period.kind in {"FY", "Q", "H1", "9M"}
                and (v.period.fiscal_year is not None or v.period.calendar_issue)
            )
        selected.append(
            max(candidates, key=lambda v: (_dated(v), v.model_dump_json()), default=None)
            or metric.ttm
        )
    return tuple(selected)


def affects_metric(finding: Finding, metric: str) -> bool:
    return finding.metric == metric or (finding.rule_id == "balance" and metric in BALANCE_METRICS)


def applies_to_value(finding: Finding, value: NormalizedValue) -> bool:
    if not affects_metric(finding, value.metric):
        return False
    for p in finding.affected_periods or (finding.period,):
        if finding.rule_id == "balance" and p.end == value.period.end:
            return True
        if (p.kind, p.start, p.end) == (value.period.kind, value.period.start, value.period.end):
            return True
        if value.period.kind == "TTM":
            if (
                value.period.start
                and value.period.end
                and p.start
                and p.end
                and value.period.start <= p.start <= p.end <= value.period.end
            ):
                return True
            if any((f.period_start, f.period_end) == (p.start, p.end) for f in value.inputs):
                return True
    return False
