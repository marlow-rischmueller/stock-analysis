"""Read-only rule evaluation over normalized data and as-of price observations."""

from collections import defaultdict
from collections.abc import Callable, Iterable
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext

from research.domain import (
    CorporateAction,
    FinancialFact,
    HistorySegment,
    PriceBar,
    Provenance,
    facts_as_of,
)
from research.domain.queries import fact_known_at
from research.normalization.models import (
    NormalizationResult,
    NormalizedValue,
    Period,
    ShareClassCheck,
)
from research.providers.yahoo.parsers import plausibility, weekday
from research.shares import EconomicShareCount

from .diagnostics import balance_context, unit_evidence
from .models import (
    CheckStatus,
    Component,
    ComponentName,
    FilingExpectation,
    Finding,
    Measurements,
    QualityConfig,
    QualityResult,
    SecondaryValue,
    Severity,
)
from .selection import affects_metric, applies_to_value, valuation_values

DEFAULT_CONFIG = QualityConfig()


def _key(v: NormalizedValue) -> tuple[int, int, date, str, str]:
    p = v.period
    return (
        p.fiscal_year or (p.end.year if p.end else 0),
        p.quarter or 4,
        p.end or date.max,
        p.kind,
        v.model_dump_json(),
    )


def _latest(values: Iterable[NormalizedValue]) -> NormalizedValue | None:
    return max(values, key=_key, default=None)


def _valuation_values(
    result: NormalizationResult, names: tuple[str, ...], config: QualityConfig
) -> tuple[NormalizedValue | None, ...]:
    return valuation_values(result, names, config)


def _provenance(values: Iterable[NormalizedValue]) -> tuple[Provenance, ...]:
    items = {f.provenance.model_dump_json(): f.provenance for v in values for f in v.inputs}
    return tuple(items[k] for k in sorted(items))


def _finding(
    rule: str,
    values: tuple[NormalizedValue, ...],
    reason: str,
    *,
    severity: Severity = "warning",
    status: CheckStatus = "failed",
    measured: Measurements = (),
    tolerance: Decimal | None = None,
    metric: str | None = None,
    period: Period | None = None,
    provenance: tuple[Provenance, ...] = (),
    affected_periods: tuple[Period, ...] = (),
) -> Finding:
    return Finding(
        rule_id=rule,
        severity=severity,
        status=status,
        metric=metric or values[0].metric,
        period=period or values[0].period,
        measured=measured,
        tolerance=tolerance,
        reason=reason,
        provenance=(*_provenance(values), *provenance),
        affected_periods=affected_periods,
    )


def _units(
    values: tuple[NormalizedValue, ...], result: NormalizationResult, config: QualityConfig
) -> list[Finding]:
    findings = []
    definitions = {d.metric: d for d in result.mapping.metrics}
    for metric in sorted({v.metric for v in values}):
        group = tuple(v for v in values if v.metric == metric)
        units = {v.unit for v in group if v.value is not None}
        units.update(f.unit for v in group for f in v.inputs)
        if len(units) > 1:
            definition = definitions.get(metric)
            expected = (
                definition.unit.replace("USD", config.expected_currency) if definition else None
            )
            bad = (
                tuple(
                    v
                    for v in group
                    if v.unit != expected
                    or v.reason == "unit_conflict"
                    or any(f.unit != expected for f in v.inputs)
                )
                or group
            )
            findings.append(
                _finding(
                    "unit",
                    bad,
                    "Gemischte Einheiten je Kennzahl.",
                    severity="critical",
                    measured=tuple((f"unit_{i}", u) for i, u in enumerate(sorted(units))),
                    affected_periods=tuple(dict.fromkeys(v.period for v in bad)),
                )
            )
        definition = definitions.get(metric)
        for v in group:
            if v.reason == "unit_conflict":
                originals: Measurements = tuple(
                    item
                    for i, f in enumerate(v.inputs)
                    for item in (
                        (
                            f"original_{i}.value",
                            f.value if isinstance(f.value, Decimal) else f.value.reason,
                        ),
                        (f"original_{i}.unit", f.unit),
                        (f"original_{i}.currency", f.currency),
                        (f"original_{i}.tag", f"{f.taxonomy}:{f.concept}"),
                    )
                )
                tags = ", ".join(f"{f.taxonomy}:{f.concept}" for f in v.inputs)
                findings.append(
                    _finding(
                        "unit",
                        (v,),
                        "M2.4 meldet Einheiten-/Währungskonflikt; Originaldaten unverändert. "
                        + (
                            f"Konfliktwerte: {tags}."
                            if tags
                            else "Originalbeleg fehlt im Ergebnis; "
                            "source_facts für Nachweis übergeben."
                        ),
                        severity="critical",
                        measured=originals,
                    )
                )
            if v.value is None or definition is None:
                continue
            expected = definition.unit.replace("USD", config.expected_currency)
            if v.unit != expected or any(f.unit != expected for f in v.inputs):
                rule = "per_share_unit" if definition.unit_type == "per_share" else "unit"
                findings.append(
                    _finding(
                        rule,
                        (v,),
                        "Einheit entspricht nicht dem Vertrag.",
                        severity="critical",
                        measured=(("actual", v.unit), ("expected", expected)),
                    )
                )
            if definition.unit_type in {"monetary", "per_share"}:
                currencies = sorted({f.currency or "missing" for f in v.inputs})
                if currencies != [config.expected_currency]:
                    findings.append(
                        _finding(
                            "currency",
                            (v,),
                            "Unerwartete Währung.",
                            severity="critical",
                            measured=(
                                ("actual", ",".join(currencies)),
                                ("expected", config.expected_currency),
                            ),
                        )
                    )
    return findings


def _balances(
    values: tuple[NormalizedValue, ...],
    config: QualityConfig,
    evidence: tuple[FinancialFact, ...] = (),
) -> list[Finding]:
    findings = []
    names = ("assets", "liabilities", "equity_including_noncontrolling")
    periods = sorted(
        {v.period for v in values if v.metric in names}, key=lambda p: p.model_dump_json()
    )
    for period in periods:
        groups = [
            tuple(v for v in values if v.metric == name and v.period == period) for name in names
        ]
        group = tuple(v for g in groups for v in g)
        if not group:
            continue
        exact = all(len(g) == 1 and g[0].value is not None for g in groups)
        # Only the independently reported NCI addition is an accepted exact derivation.
        exact = exact and all(
            v.status == "reported"
            or (
                v.status == "derived"
                and not v.assumptions
                and v.metric == "equity_including_noncontrolling"
                and v.formula == "equity + noncontrolling_interest"
            )
            for v in group
        )
        exact = exact and len({v.unit for v in group}) == 1
        if not exact:
            findings.append(
                _finding(
                    "balance",
                    group,
                    "Nicht prüfbar: fehlende/mehrdeutige Inputs, Annahme oder Zirkelschluss "
                    "durch Ableitung aus der Bilanzgleichung.",
                    status="not_assessable",
                    severity="info",
                    metric="assets",
                    tolerance=config.balance_tolerance,
                )
            )
            continue
        a, liabilities, equity = (g[0].value for g in groups)
        assert a is not None and liabilities is not None and equity is not None
        difference = abs(a - liabilities - equity)
        passed = difference <= abs(a) * config.balance_tolerance
        extra, explanation, origin = (
            balance_context(values, period, evidence, config) if not passed else ((), "", ())
        )
        findings.append(
            _finding(
                "balance",
                group,
                "Assets verglichen mit Verbindlichkeiten plus Eigenkapital inkl. Minderheiten. "
                + explanation,
                severity="info" if passed else "critical",
                status="passed" if passed else "failed",
                measured=(
                    ("assets", a),
                    ("liabilities", liabilities),
                    ("equity_including_nci", equity),
                    ("difference", difference),
                )
                + extra,
                tolerance=config.balance_tolerance,
                metric="assets",
                provenance=origin,
            )
        )
    return findings


def _periods(
    values: tuple[NormalizedValue, ...], result: NormalizationResult, config: QualityConfig
) -> list[Finding]:
    findings = []
    definitions = {d.metric: d for d in result.mapping.metrics}
    for metric in sorted({v.metric for v in values}):
        group = tuple(v for v in values if v.metric == metric)
        by_period: dict[
            tuple[date | None, date | None, str, int | None, int | None], list[NormalizedValue]
        ] = defaultdict(list)
        for v in group:
            p = v.period
            by_period[(p.start, p.end, p.kind, p.fiscal_year, p.quarter)].append(v)
        for same in by_period.values():
            present = tuple(v for v in same if v.value is not None)
            if len({v.value for v in present}) > 1:
                findings.append(
                    _finding(
                        "conflict",
                        present,
                        "Abweichende Werte derselben Periode nach As-of-Auswahl.",
                        severity="critical",
                        measured=tuple((f"value_{i}", v.value) for i, v in enumerate(present)),
                    )
                )
        years = sorted(
            {
                v.period.fiscal_year
                for v in group
                if v.value is not None
                and v.period.kind in {"FY", "instant"}
                and v.period.fiscal_year
            }
        )
        gaps = [y for y in range(min(years), max(years) + 1) if y not in years] if years else []
        if gaps:
            findings.append(
                _finding(
                    "year_gap",
                    group,
                    "Lücken in der Jahreshistorie.",
                    measured=(("missing_years", ",".join(map(str, gaps))),),
                )
            )
        definition = definitions.get(metric)
        if definition is None or definition.period_type != "duration":
            continue
        first_reported = min(
            (
                (v.period.fiscal_year, v.period.quarter)
                for v in group
                if v.status == "reported"
                and v.period.kind == "Q"
                and v.period.fiscal_year is not None
                and v.period.quarter is not None
            ),
            default=None,
        )
        gap_groups: dict[Severity, list[tuple[int, int, Period]]] = defaultdict(list)
        for year in sorted({v.period.fiscal_year for v in group if v.period.fiscal_year}):
            annual = tuple(
                v for v in group if v.period.kind == "FY" and v.period.fiscal_year == year
            )
            quarters = tuple(
                v
                for v in group
                if v.period.kind == "Q" and v.period.fiscal_year == year and v.value is not None
            )
            numbers = {v.period.quarter for v in quarters}
            closed_year = any(
                v.period.end is not None and v.period.end <= result.as_of.date() for v in annual
            )
            last_slot = (
                4
                if closed_year
                else max(
                    (
                        v.period.quarter or 0
                        for v in group
                        if v.period.kind == "Q" and v.period.fiscal_year == year
                    ),
                    default=0,
                )
            )
            missing_numbers = set(range(1, last_slot + 1)) - numbers
            if missing_numbers:
                reference = annual or tuple(v for v in group if v.period.fiscal_year == year)
                for q in sorted(missing_numbers):
                    ends = [
                        v.period.end
                        for v in values
                        if v.period.kind == "Q"
                        and v.period.fiscal_year == year
                        and v.period.quarter == q
                        and v.period.end is not None
                    ]
                    before_mandate = (
                        max(ends) < config.quarter_xbrl_start
                        if ends
                        else year <= config.quarter_xbrl_start.year
                    )
                    early = first_reported is None or (year, q) < first_reported or before_mandate
                    gap_groups["info" if early else "warning"].append(
                        (year, q, reference[0].period)
                    )
            if (
                len(annual) != 1
                or annual[0].status != "reported"
                or len(quarters) != 4
                or numbers != {1, 2, 3, 4}
                or any(v.status != "reported" for v in quarters)
                or definition.unit_type in {"per_share", "shares"}
            ):
                continue
            ordered = sorted(quarters, key=lambda v: v.period.quarter or 0)
            inputs = (*ordered, annual[0])
            contiguous = (
                ordered[0].period.start == annual[0].period.start
                and ordered[-1].period.end == annual[0].period.end
                and all(
                    a.period.end is not None and b.period.start == a.period.end + timedelta(days=1)
                    for a, b in zip(ordered, ordered[1:], strict=False)
                )
            )
            if not contiguous or len({(v.unit, v.selected_tags) for v in inputs}) != 1:
                findings.append(
                    _finding(
                        "quarter_sum",
                        inputs,
                        "Perioden, Einheiten oder Definitionen nicht vergleichbar.",
                        status="not_comparable",
                        severity="info",
                    )
                )
                continue
            total = sum((v.value for v in ordered if v.value is not None), Decimal(0))
            fy = annual[0].value
            assert fy is not None
            difference = abs(total - fy)
            passed = difference <= abs(fy) * config.quarter_tolerance
            findings.append(
                _finding(
                    "quarter_sum",
                    inputs,
                    "Summe vier berichteter diskreter Quartale gegen berichtetes FY.",
                    status="passed" if passed else "failed",
                    severity="info" if passed else "warning",
                    measured=(("quarter_sum", total), ("fy", fy), ("difference", difference)),
                    tolerance=config.quarter_tolerance,
                    period=annual[0].period,
                )
            )
        for severity, gaps_ in sorted(gap_groups.items()):
            affected = tuple(dict.fromkeys(p for _, _, p in gaps_))
            references = tuple(
                v
                for v in group
                if v.period in affected
                or (
                    v.status == "reported"
                    and v.period.kind == "Q"
                    and (v.period.fiscal_year, v.period.quarter) == first_reported
                )
            )
            findings.append(
                _finding(
                    "missing_quarters",
                    references,
                    "Diskrete Quartale fehlen; fehlend ist nicht Null. "
                    + (
                        "Vor XBRL-Start/erster berichteter Quartalsbeobachtung oder Pflichtbeginn "
                        "nicht exakt belegbar: historischer Hinweis."
                        if severity == "info"
                        else "Lücken innerhalb der beobachteten Quartalshistorie; "
                        "je Kennzahl zusammengefasst."
                    ),
                    severity=severity,
                    affected_periods=affected,
                    period=Period(
                        kind="other", end=max((p.end for p in affected if p.end), default=None)
                    ),
                    measured=(
                        ("missing_count", Decimal(len(gaps_))),
                        ("missing_quarters", "; ".join(f"{year}-Q{q}" for year, q, _ in gaps_)),
                        ("quarter_xbrl_start", config.quarter_xbrl_start.isoformat()),
                        ("first_reported_quarter", str(first_reported)),
                    ),
                )
            )
    return findings


def _changes(
    values: tuple[NormalizedValue, ...],
    actions: tuple[CorporateAction, ...],
    security_id: str | None,
    config: QualityConfig,
) -> list[Finding]:
    findings = []
    for metric in sorted({v.metric for v in values}):
        by_year: dict[int, list[NormalizedValue]] = defaultdict(list)
        for v in values:
            if (
                v.metric == metric
                and v.value is not None
                and v.period.fiscal_year
                and v.period.kind in {"FY", "instant"}
            ):
                by_year[v.period.fiscal_year].append(v)
        annual = [max(group, key=_key) for _, group in sorted(by_year.items())]
        for a, b in zip(annual, annual[1:], strict=False):
            if b.period.fiscal_year != (a.period.fiscal_year or 0) + 1 or a.unit != b.unit:
                continue
            if (
                a.period.end is None
                or b.period.end is None
                or not config.annual_interval_min_days
                <= (b.period.end - a.period.end).days
                <= config.annual_interval_max_days
            ):
                continue
            assert a.value is not None and b.value is not None
            magnitudes = (abs(a.value), abs(b.value))
            low, high = min(magnitudes), max(magnitudes)
            changed_sign = a.value * b.value < 0 and metric in config.stable_sign_metrics
            if high > low * config.outlier_factor or changed_sign:
                findings.append(
                    _finding(
                        "outlier",
                        (a, b),
                        "Jahresänderung über Faktor oder Vorzeichenwechsel einer stabilen Größe; "
                        "keine Korrektur.",
                        measured=(("previous", a.value), ("current", b.value)),
                        tolerance=config.outlier_factor,
                        period=b.period,
                    )
                )
        share_values = sorted(
            (
                v
                for v in values
                if v.metric == metric and v.value is not None and v.period.kind in {"instant", "FY"}
            ),
            key=_key,
        )
        for a, b in zip(share_values, share_values[1:], strict=False):
            assert a.value is not None and b.value is not None
            if (
                metric not in {"shares_outstanding", "weighted_shares_diluted"}
                or a.value <= 0
                or a.unit != b.unit
                or a.period.end is None
                or b.period.end is None
                or a.period.end >= b.period.end
            ):
                continue
            jump = abs(b.value / a.value - 1)
            if jump < config.shares_jump_fraction:
                continue
            relevant = tuple(
                action
                for action in actions
                if action.kind == "split"
                and security_id is not None
                and action.security_id == security_id
                and a.period.end is not None
                and b.period.end is not None
                and a.period.end < action.ex_date <= b.period.end
            )
            expected_factor = Decimal(1)
            for action in sorted(relevant, key=lambda a: a.model_dump_json()):
                assert action.split_numerator is not None and action.split_denominator is not None
                expected_factor *= Decimal(action.split_numerator) / Decimal(
                    action.split_denominator
                )
            observed_factor = b.value / a.value
            if not relevant or abs(observed_factor - expected_factor) > config.shares_jump_fraction:
                findings.append(
                    _finding(
                        "shares_split",
                        (a, b),
                        "Aktienzahlsprung weicht vom erwarteten Splitfaktor ab; "
                        "Kapitalmaßnahmen/Aktienklassen manuell prüfen.",
                        measured=(
                            ("previous", a.value),
                            ("current", b.value),
                            ("jump", jump),
                            ("observed_factor", observed_factor),
                            ("expected_factor", expected_factor),
                        ),
                        tolerance=config.shares_jump_fraction,
                        period=b.period,
                    )
                )
    return findings


def _secondary(
    values: tuple[NormalizedValue, ...],
    secondary: tuple[SecondaryValue, ...],
    config: QualityConfig,
) -> list[Finding]:
    findings = []
    for other in secondary:
        matches = tuple(
            v
            for v in values
            if v.metric == other.metric and v.period == other.period and v.value is not None
        )
        comparable = (
            other.comparable
            and len(matches) == 1
            and matches[0].unit == other.unit
            and all(f.provenance.provider == "sec" for f in matches[0].inputs)
        )
        official = matches[0].value if len(matches) == 1 else None
        measured: Measurements = (
            ("official", official),
            ("secondary", other.value),
            ("official_unit", matches[0].unit if matches else None),
            ("secondary_unit", other.unit),
        )
        if comparable:
            assert official is not None
            difference = abs(official - other.value)
            passed = difference <= abs(official) * config.source_tolerance
            status: CheckStatus = "passed" if passed else "failed"
            measured = (*measured, ("difference", difference))
        else:
            status = "not_comparable"
        findings.append(
            _finding(
                "source_difference",
                matches,
                f"SEC bleibt führend. Definition/Zweitquellenbegründung: {other.definition}",
                severity="warning" if status == "failed" else "info",
                status=status,
                measured=measured,
                tolerance=config.source_tolerance,
                metric=other.metric,
                period=other.period,
                provenance=(other.provenance,),
            )
        )
    return findings


def _history(segments: tuple[HistorySegment, ...]) -> list[Finding]:
    """Bruch in die Reihe (warning) und Lücken innerhalb der Reihe (info), M2.14b2b."""
    if len({s.series for s in segments}) > 1:
        raise ValueError("History segments must belong to exactly one series")
    findings = []
    for s in segments:
        if s.boundary == "start" or (s.boundary == "continued" and s.gap_days == 0):
            continue
        broken = s.boundary != "continued"
        findings.append(
            _finding(
                "history_break" if broken else "history_gap",
                (),
                (
                    f"Historienbruch ({s.boundary}): Werte des Vorgängers werden nicht "
                    "übernommen; TTM, Wachstum und Vergleiche nur aus Werten dieser Reihe. "
                    "Eigene Vergleichszahlen des Nachfolgers bleiben in seiner Reihe (E102)."
                    if broken
                    else "Lücke innerhalb einer belegt vergleichbaren Reihe."
                ),
                severity="warning" if broken else "info",
                status="not_comparable",
                metric="history",
                period=Period(kind="instant", end=s.valid_from),
                measured=(
                    ("boundary", s.boundary),
                    ("reason", s.reason),
                    ("issuer_id", s.issuer_id),
                    ("cik", s.cik),
                    ("series", Decimal(s.series)),
                    ("gap_days", Decimal(s.gap_days)),
                ),
            )
        )
    return findings


def evaluate(
    result: NormalizationResult,
    *,
    config: QualityConfig = DEFAULT_CONFIG,
    module: str | None = None,
    prices: Iterable[PriceBar] = (),
    actions: Iterable[CorporateAction] = (),
    security_id: str | None = None,
    secondary: Iterable[SecondaryValue] = (),
    expected_filings: Iterable[FilingExpectation] = (),
    source_facts: Iterable[FinancialFact] = (),
    is_trading_day: Callable[[date], bool] = weekday,
    history: Iterable[HistorySegment] = (),
) -> QualityResult:
    """Evaluate one issuer/as-of; caller supplies selected price observations and schedules.

    Fiscal period selection is owned by M2.4. No fetching, mutation, imputation or persistence.
    ``history``: segments of the evaluated history series (research.history); breaks and
    gaps become visible findings without changing score components (M2.14b2b).
    """
    # Fixed local arithmetic context: reproducible even if callers alter Decimal precision.
    with localcontext(Context(prec=80, rounding=ROUND_HALF_EVEN)):
        values = tuple(
            sorted((v for m in result.metrics for v in m.values), key=lambda v: (v.metric, _key(v)))
        )
        if any(
            f.company_id != result.company_id or not fact_known_at(f, result.as_of)
            for v in values
            for f in v.inputs
        ):
            raise ValueError("Normalized inputs must belong to issuer and as-of")
        originals = tuple(source_facts)
        if any(f.company_id != result.company_id for f in originals):
            raise ValueError("Source evidence must belong to normalized issuer")
        evidence = tuple(
            sorted(
                (
                    f
                    for f in facts_as_of(
                        (*tuple(f for v in values for f in v.inputs), *originals), result.as_of
                    )
                    if f.period_end <= result.as_of.date()
                ),
                key=lambda f: f.model_dump_json(),
            )
        )
        values = unit_evidence(values, result, evidence)
        active_prices = tuple(
            sorted(
                (
                    p
                    for p in prices
                    if p.trading_day <= result.as_of.date()
                    and p.provenance.retrieved_at <= result.as_of
                    and (security_id is None or p.security_id == security_id)
                ),
                key=lambda p: p.model_dump_json(),
            )
        )
        active_actions = tuple(
            a
            for a in actions
            if a.ex_date <= result.as_of.date()
            and a.provenance.retrieved_at <= result.as_of
            and (security_id is None or a.security_id == security_id)
        )
        other_values = tuple(
            s
            for s in secondary
            if s.provenance.retrieved_at <= result.as_of
            and (s.period.end is None or s.period.end <= result.as_of.date())
        )
        findings = [
            *_units(values, result, config),
            *_balances(values, config, evidence),
            *_periods(values, result, config),
            *_changes(values, active_actions, security_id, config),
            *_secondary(values, other_values, config),
            *_history(tuple(history)),
            *_share_class_findings(result.share_class_checks, values),
        ]
        for v in values:
            if v.value is None:
                continue
            if v.metric in config.nonnegative_metrics and v.value < 0:
                findings.append(
                    _finding(
                        "negative",
                        (v,),
                        "Negative nichtnegative Kennzahl.",
                        severity="critical",
                        measured=(("value", v.value),),
                        tolerance=Decimal(0),
                    )
                )
            if v.metric == "capex" and (
                (v.value < 0 and config.capex_convention == "positive_outflow")
                or (v.value > 0 and config.capex_convention == "negative_outflow")
            ):
                findings.append(
                    _finding(
                        "capex_sign",
                        (v,),
                        f"Capex weicht von {config.capex_convention} ab; "
                        "Originalvorzeichen bleibt.",
                        measured=(("value", v.value),),
                        tolerance=Decimal(0),
                    )
                )
        for warning in plausibility(
            active_prices,
            active_actions,
            gap_days=config.price_gap_days,
            jump_fraction=config.price_jump_fraction,
            is_trading_day=is_trading_day,
        ):
            bars = tuple(
                p
                for p in active_prices
                if p.security_id == warning.security_id and p.trading_day == warning.trading_day
            )
            previous = tuple(
                max(candidates, key=lambda p: p.trading_day)
                for basis in sorted({p.price_basis for p in bars})
                if (
                    candidates := tuple(
                        p
                        for p in active_prices
                        if p.security_id == warning.security_id
                        and p.price_basis == basis
                        and p.trading_day < warning.trading_day
                    )
                )
            )
            measurements: Measurements = tuple(
                (f"{p.price_basis}.{field}", getattr(p, field))
                for p in bars
                for field in ("open", "high", "low", "close")
            )
            measurements += tuple(
                item
                for p in previous
                for item in (
                    (f"{p.price_basis}.previous_close", p.close),
                    (f"{p.price_basis}.previous_day", p.trading_day.isoformat()),
                )
            )
            findings.append(
                _finding(
                    f"price.{warning.code}",
                    (),
                    "Unveränderte Plausibilitätsprüfung aus M2.5.",
                    metric=warning.security_id,
                    period=Period(kind="instant", end=warning.trading_day),
                    measured=measurements,
                    tolerance=config.price_jump_fraction
                    if warning.code == "jump"
                    else Decimal(config.price_gap_days)
                    if warning.code == "gap"
                    else Decimal(0),
                    provenance=tuple(p.provenance for p in (*previous, *bars)),
                )
            )
        if module is None:
            module = (
                "general"
                if "general" in dict(config.critical_inputs)
                else (config.critical_inputs[0][0] if len(config.critical_inputs) == 1 else None)
            )
        critical = dict(config.critical_inputs).get(module) if module is not None else None
        if critical is None:
            raise ValueError("Unknown valuation module")
        assert module is not None
        blocking = []
        if result.sector_profile is not None:
            findings.append(
                _finding(
                    "sector_model",
                    (),
                    f"Profil {result.sector_profile}: Sektormodell erforderlich, auch bei "
                    "vorhandenen Einzelwerten. Kein allgemeines Ranking erzwingen.",
                    metric="sector_profile",
                    period=Period(kind="instant", end=result.as_of.date()),
                    severity="info",
                    status="not_assessable",
                )
            )
        for metric, latest in zip(
            critical, _valuation_values(result, critical, config), strict=True
        ):
            period = latest.period if latest else Period(kind="other")
            stub_basis = any(
                m.metric == metric
                and any(
                    v.period.calendar_issue == "fiscal_year_change"
                    and not any(
                        fy.period.kind == "FY"
                        and fy.period.calendar_issue is None
                        and (fy.period.end or date.min) >= (v.period.end or date.min)
                        for fy in m.values
                    )
                    for v in m.values
                )
                for m in result.metrics
            )
            findings.append(
                _finding(
                    "valuation_input",
                    (latest,) if latest else (),
                    f"Maßgeblicher Bewertungsinput ({config.critical_basis} für Ströme; "
                    "Bestände am jüngsten Bilanz-/eigenen Berichtsstichtag). "
                    "Leere Fremdperioden-Slots sind keine fehlenden eigenen Berichte."
                    + (
                        " Rumpfjahr – Basis prüfen; aktuelle vollständige TTM-Basis oder Lücke."
                        if stub_basis
                        else ""
                    ),
                    metric=metric,
                    period=period,
                    severity="info",
                    status="passed" if latest and latest.value is not None else "not_assessable",
                    measured=(
                        ("input_status", latest.status if latest else "not_reported"),
                        ("value", latest.value if latest else None),
                        ("basis", config.critical_basis),
                        ("selected_basis", latest.period.kind if latest else None),
                        ("formula", latest.formula if latest else None),
                        ("normalization_reason", latest.reason if latest else "metric_missing"),
                    ),
                )
            )
            if latest is not None and latest.status == "not_applicable":
                findings.append(
                    _finding(
                        "sector_model",
                        (latest,),
                        "not_applicable: Sektormodell erforderlich; keine Datenqualitätssperre.",
                        severity="info",
                        status="not_assessable",
                    )
                )
                continue
            if latest is None or latest.status == "not_reported":
                blocking.append(f"{module}: {metric} not_reported [{period.model_dump_json()}]")
            if metric == SHARES_METRIC:
                class_reasons, class_findings = _share_class_blocking(
                    result.share_class_checks, latest, period
                )
                blocking.extend(f"{module}: {metric} {text}" for text in class_reasons)
                findings.extend(class_findings)
            if any(
                f.severity == "critical"
                and f.status == "failed"
                and affects_metric(f, metric)
                and (
                    config.block_historical_critical
                    or (latest is not None and applies_to_value(f, latest))
                )
                for f in findings
            ):
                blocking.append(f"{module}: {metric} critical [{period.model_dump_json()}]")
        components, score, coverage = _indicator(
            values,
            findings,
            critical,
            tuple(sorted(expected_filings, key=lambda e: e.model_dump_json())),
            result,
            config,
        )
        ordered = tuple(
            sorted(
                findings,
                key=lambda f: (
                    {"critical": 0, "warning": 1, "info": 2}[f.severity],
                    f.rule_id,
                    f.metric,
                    f.period.model_dump_json(),
                    f.model_dump_json(),
                ),
            )
        )
        return QualityResult(
            company_id=result.company_id,
            as_of=result.as_of,
            module=module,
            config=config,
            score=score,
            coverage=coverage,
            components=components,
            findings=ordered,
            valuation_blocked=bool(blocking),
            blocking_reasons=tuple(blocking),
        )


def _indicator(
    values: tuple[NormalizedValue, ...],
    findings: list[Finding],
    critical: tuple[str, ...],
    expected: tuple[FilingExpectation, ...],
    result: NormalizationResult,
    config: QualityConfig,
) -> tuple[tuple[Component, ...], Decimal | None, Decimal]:
    parts: list[tuple[ComponentName, Decimal | None, str, Measurements, str]] = []
    latest = _valuation_values(result, critical, config)
    applicable = [v for v in latest if v is None or v.status != "not_applicable"]
    present = sum(v is not None and v.value is not None for v in applicable)
    parts.append(
        (
            "completeness",
            Decimal(100) * present / len(applicable) if applicable else None,
            "100 * present_critical / applicable_critical",
            (
                ("present_critical", Decimal(present)),
                ("applicable_critical", Decimal(len(applicable))),
            ),
            "Nicht anwendbare Inputs ausgeschlossen; fehlende Inputs bleiben fehlend.",
        )
    )
    sources = [v for v in latest if v is not None and v.value is not None]
    scores = dict(config.provider_scores)
    source_scores = [
        min(Decimal(scores[provider]) for provider in _providers(v))
        for v in sources
        if all(provider in scores for provider in _providers(v))
    ]
    parts.append(
        (
            "sources",
            sum(source_scores, Decimal(0)) / len(source_scores) if source_scores else None,
            "mean(min(configured_provider_score per input))",
            (
                ("assessed_inputs", Decimal(len(source_scores))),
                ("available_inputs", Decimal(len(sources))),
            )
            + tuple(
                (
                    f"{v.metric}.providers",
                    ",".join(_providers(v)),
                )
                for v in sources
            ),
            "Quellenhierarchie aus 03; Providerpunkte vorläufig, keine statistische Sicherheit.",
        )
    )
    q_days, k_days = next(
        (q, k) for status, q, k in config.filing_deadlines if status == config.filer_status
    )
    deadlines = [
        (e, e.period_end + timedelta(days=q_days if e.form == "10-Q" else k_days))
        for e in expected
        if e.period_end <= result.as_of.date()
    ]
    due = [(e, d) for e, d in deadlines if d < result.as_of.date()]
    overdue = sum(e.filed_at is None or e.filed_at > result.as_of for e, _ in due)
    day_count = q_days if expected and expected[0].form == "10-Q" else k_days
    parts.append(
        (
            "freshness",
            Decimal(100) * (len(due) - overdue) / len(due)
            if due
            else Decimal(100)
            if deadlines
            else None,
            "100 * received_due_filings / due_filings; 100 before first deadline",
            (
                ("due_filings", Decimal(len(due))),
                ("overdue_filings", Decimal(overdue)),
                ("deadline_days", Decimal(day_count)),
                ("10-Q_days", Decimal(q_days)),
                ("10-K_days", Decimal(k_days)),
                ("filer_status", config.filer_status),
                ("schedule_basis", "; ".join(sorted({e.basis for e in expected})) or None),
            )
            + tuple(
                item
                for i, (e, deadline) in enumerate(deadlines)
                for item in (
                    (f"filing_{i}.period_end", e.period_end.isoformat()),
                    (f"filing_{i}.form", e.form),
                    (f"filing_{i}.deadline", deadline.isoformat()),
                    (f"filing_{i}.filed_at", e.filed_at.isoformat() if e.filed_at else None),
                )
            ),
            "Periodenende + Einreichungsfrist; unknown nutzt konservativ 45/90 Tage. "
            "Ohne erwarteten Einreichungsplan nicht bewertbar.",
        )
    )
    checks = [
        f
        for f in findings
        if f.rule_id in {"balance", "quarter_sum", "source_difference"}
        and f.status in {"passed", "failed"}
    ]
    passed = sum(f.status == "passed" for f in checks)
    parts.append(
        (
            "reconciliation",
            Decimal(100) * passed / len(checks) if checks else None,
            "100 * passed_comparisons / comparable_checks",
            (("passed_comparisons", Decimal(passed)), ("comparable_checks", Decimal(len(checks)))),
            "Nicht prüfbar/nicht vergleichbar zählt nicht als Fehler oder Erfolg.",
        )
    )
    annual_sets = [
        {
            v.period.fiscal_year
            for v in values
            if latest_v is not None
            and v.metric == latest_v.metric
            and v.value is not None
            and v.period.kind in {"FY", "instant"}
            and v.period.fiscal_year is not None
        }
        for latest_v in sources
    ]
    end_year = max((y for years in annual_sets for y in years), default=None)
    window = set(range(end_year - config.history_years + 1, end_year + 1)) if end_year else set()
    excluded = [
        {
            p.fiscal_year or (p.end.year if p.end else 0)
            for f in findings
            if f.severity == "critical" and f.status == "failed" and affects_metric(f, v.metric)
            for p in (f.affected_periods or (f.period,))
            if p.fiscal_year or p.end
        }
        for v in sources
    ]
    counts = [
        len((years - invalid) & window)
        for years, invalid in zip(annual_sets, excluded, strict=True)
    ]
    history = (
        Decimal(100) * sum(counts) / (len(counts) * config.history_years)
        if counts and window
        else None
    )
    parts.append(
        (
            "history",
            history,
            "100 * present_metric_years / (assessed_metrics * target_years)",
            (
                ("present_metric_years", Decimal(sum(counts))),
                ("assessed_metrics", Decimal(len(counts))),
                ("target_years", Decimal(config.history_years)),
                ("window_end_year", Decimal(end_year) if end_year else None),
                (
                    "critical_metric_years_excluded",
                    Decimal(
                        sum(
                            len(years & invalid & window)
                            for years, invalid in zip(annual_sets, excluded, strict=True)
                        )
                    ),
                ),
            ),
            "Jahreswerte/Instant-Stände je Geschäftsjahr, auf Zielhistorie begrenzt; "
            "Kennzahljahre mit kritischen Befunden ausgeschlossen, nicht korrigiert.",
        )
    )
    weights = dict(config.weights)
    coverage = Decimal(sum(weights[name] for name, score, *_ in parts if score is not None))
    # Output arithmetic is consistently rounded once to 28 significant digits.
    with localcontext() as context:
        context.prec = 28
        components = tuple(
            Component(
                name=name,
                score=+score if score is not None else None,
                weight=weights[name],
                effective_weight=Decimal(weights[name]) / coverage
                if score is not None and coverage
                else Decimal(0),
                formula=formula,
                inputs=inputs,
                reason=reason,
            )
            for name, score, formula, inputs, reason in parts
        )
        total = sum((c.score * c.weight for c in components if c.score is not None), Decimal(0))
        score = total / coverage if coverage else None
    return components, score, coverage


SHARES_METRIC = "shares_outstanding"


def _providers(value: NormalizedValue) -> tuple[str, ...]:
    """Providers of a value. Class-based share counts come from the SEC filing (iXBRL); manually
    confirmed mapping/ratio evidence (E80) adds ``manual``."""
    if value.share_classes is not None:
        manual = any(s.origin == "manual_confirmed" for s in value.share_classes.sources)
        return ("manual", "sec") if manual else ("sec",)
    return tuple(sorted({str(f.provenance.provider) for f in value.inputs}))


def _class_period(check: ShareClassCheck) -> Period:
    if check.reported is not None:
        return check.reported.period
    instant = check.economic.instant
    return Period(kind="instant", end=instant) if instant else Period(kind="other")


def _share_class_findings(
    checks: tuple[ShareClassCheck, ...], values: tuple[NormalizedValue, ...]
) -> list[Finding]:
    """M2.15b2: ``shares_from_classes`` (classes, ratios, evidence) and
    ``shares_class_mismatch`` (classless companyfacts value vs. evidenced class value)."""
    findings: list[Finding] = []
    for check in checks:
        economic = check.economic
        if check.outcome in {"applied", "applied_single_class_reported"}:
            applied = next(
                (
                    v
                    for v in values
                    if v.share_classes == economic and v.period.end == economic.instant
                ),
                None,
            )
            measured: Measurements = (
                ("value", economic.value),
                ("base_security_id", economic.base_security_id),
                ("instant", economic.instant.isoformat() if economic.instant else None),
                ("accession", economic.accession),
                ("concept", economic.concept),
                ("shares_version", economic.version),
                ("formula", economic.formula),
            )
            for i, item in enumerate(economic.inputs):
                measured += (
                    (f"class_{i}.member", item.class_member),
                    (f"class_{i}.security_id", item.security_id),
                    (f"class_{i}.fact_id", item.fact_id),
                    (f"class_{i}.count", item.count),
                    (f"class_{i}.ratio", item.ratio),
                    (f"class_{i}.product", item.product),
                )
            for j, source in enumerate(economic.sources):
                measured += (
                    (f"evidence_{j}.origin", source.origin),
                    (f"evidence_{j}.accession", source.accession),
                    (f"evidence_{j}.document_sha256", source.document_sha256),
                )
            findings.append(
                _finding(
                    "shares_from_classes",
                    (),
                    "Aktienzahl aus belegten Aktienklassen (wirtschaftliche Basisaktien): "
                    + "; ".join(economic.evidence),
                    metric=SHARES_METRIC,
                    period=applied.period if applied else _class_period(check),
                    severity="info",
                    status="passed",
                    measured=measured,
                )
            )
        elif check.outcome in {"conflict", "not_assessable"}:
            findings.append(
                _finding(
                    "shares_from_classes",
                    (),
                    "Aktienzahl je Klasse nicht verwendbar: " + check.reason,
                    metric=SHARES_METRIC,
                    period=_class_period(check),
                    severity="warning",
                    status="failed" if check.outcome == "conflict" else "not_assessable",
                    measured=(
                        ("outcome", check.outcome),
                        ("reason_code", economic.reason_code),
                        ("value", economic.value),
                        ("accession", economic.accession),
                    ),
                )
            )
        if check.reported is not None:
            failed = check.outcome != "reported_within_tolerance"
            findings.append(
                _finding(
                    "shares_class_mismatch",
                    (check.reported,),
                    check.reason,
                    metric=SHARES_METRIC,
                    period=check.reported.period,
                    severity="warning" if failed else "info",
                    status="failed" if failed else "passed",
                    measured=(
                        ("outcome", check.outcome),
                        ("reported", check.reported.value),
                        ("economic", economic.value),
                        ("deviation", check.deviation),
                        ("accession", economic.accession),
                    ),
                    tolerance=check.tolerance,
                )
            )
    return findings


def _multi_class(economic: EconomicShareCount) -> bool:
    """The class result belongs to a multi-class company (M2.15b2b, E116; closed in fix-1).

    Single-class only if the result explicitly counts at most one class of a known document
    (accession) without skipped class-like facts and is not ``no_count``, ``ambiguous`` or
    ``skipped_class_fact``. ``no_count`` without accession and document date = no class result
    (also False). Everything else - several members, skipped class-like facts, no_count with
    document, ambiguous, missing information - is treated as multi-class."""
    members = set(economic.class_members) | {
        item.class_member for item in economic.inputs if item.class_member is not None
    }
    if _no_class_result(economic):
        return False
    single = (
        economic.accession is not None
        and len(members) <= 1
        and not economic.class_like_skipped
        and economic.reason_code not in {"no_count", "ambiguous", "skipped_class_fact"}
    )
    return not single


def _no_class_result(economic: EconomicShareCount) -> bool:
    """``no_count`` without accession and document date: nothing captured, no class result."""
    return (
        economic.reason_code == "no_count"
        and economic.accession is None
        and economic.document_instant is None
    )


def _class_date(economic: EconomicShareCount) -> date | None:
    return economic.document_instant or economic.instant


def _permitted(
    checks: tuple[ShareClassCheck, ...], latest: NormalizedValue, period: Period
) -> bool:
    """(a) the selected value is an applied ok class value (its own instant, unique), or
    (b) an ok class result confirms the classless value within the tolerance at the same
    instant."""
    if latest.share_classes is not None and latest.share_classes.status == "ok":
        return True
    return any(
        check.outcome == "reported_within_tolerance"
        and check.economic.status == "ok"
        and check.reported is not None
        and check.reported.period.end == period.end
        and check.reported.value == latest.value
        for check in checks
    )


def _share_class_blocking(
    checks: tuple[ShareClassCheck, ...], latest: NormalizedValue | None, period: Period
) -> tuple[list[str], list[Finding]]:
    """Lock reasons (deduplicated) and the findings explaining class locks.

    An unusable class result explains a missing share count; a mismatch or conflict at the
    instant of the selected share count blocks it. Positive rule (M2.15b2b, E116): if the
    latest class result belongs to a multi-class company, a present share count is valued
    only if it is an applied ok class value or a classless value confirmed within the
    tolerance at the same instant; everything else blocks and names both instants (a
    classless value often covers one class only: BRK, V, F)."""
    missing = latest is None or latest.value is None
    reasons: list[str] = []
    findings: list[Finding] = []
    for check in checks:
        instant = check.economic.instant
        code = (
            "shares_class_mismatch"
            if check.outcome == "blocked_mismatch"
            else check.economic.reason_code or check.outcome
        )
        relevant = (
            check.outcome == "not_assessable"
            and missing
            or check.outcome == "conflict"
            and (
                (missing and (period.end is None or instant is None or instant >= period.end))
                or (not missing and instant == period.end)
            )
            or check.outcome == "blocked_mismatch"
            and not missing
            and instant == period.end
        )
        if relevant:
            reasons.append(
                f"share_classes {code} [{_class_period(check).model_dump_json()}]: {check.reason}"
            )
    if missing or not checks:
        return list(dict.fromkeys(reasons)), findings
    assert latest is not None
    # M2.15b2c (B3): a no_count without document is no class result and never the newest one.
    newest = max(
        (
            (c.economic.day, _class_date(c.economic) or date.min)
            for c in checks
            if not _no_class_result(c.economic)
        ),
        default=None,
    )
    for check in checks:
        economic = check.economic
        if (economic.day, _class_date(economic) or date.min) != newest:
            continue
        if not _multi_class(economic) or _permitted(checks, latest, period):
            continue
        lock = (
            "shares_class_mismatch"
            if check.outcome == "blocked_mismatch"
            else economic.reason_code
            or ("conflict" if check.outcome == "conflict" else "multi_class_unconfirmed")
        )
        document = _class_date(economic)
        members = ", ".join(
            dict.fromkeys(
                [
                    *economic.class_members,
                    *(i.class_member for i in economic.inputs if i.class_member is not None),
                ]
            )
        )
        dates = (
            f"Stichtag Klassendokument {document.isoformat() if document else 'unbekannt'}, "
            f"klassenloser Wert {period.end.isoformat() if period.end else 'unbekannt'}"
        )
        reasons.append(
            f"share_classes {lock} [{period.model_dump_json()}]: mehrere Klassen "
            f"({members or 'unbekannt'}), Wert nicht am selben Stichtag durch die Klassensumme "
            f"bestätigt; {dates}; klassenloser Wert deckt möglicherweise nur eine Klasse ab"
        )
        findings.append(
            _finding(
                "shares_from_classes",
                (latest,),
                "Klassenloser Aktienwert gesperrt: mehrere Klassen, nicht am selben Stichtag "
                f"durch die Klassensumme bestätigt ({check.reason}); {dates}.",
                metric=SHARES_METRIC,
                period=period,
                severity="warning",
                status="failed",
                measured=(
                    ("outcome", check.outcome),
                    ("reason_code", economic.reason_code),
                    ("class_document_instant", document.isoformat() if document else None),
                    ("reported_instant", period.end.isoformat() if period.end else None),
                    ("class_members", members or None),
                    ("accession", economic.accession),
                ),
            )
        )
    return list(dict.fromkeys(reasons)), list({f.model_dump_json(): f for f in findings}.values())
