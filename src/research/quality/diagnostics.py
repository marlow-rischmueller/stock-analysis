"""Preserve original evidence; explain accounting gaps without changing inputs."""

from decimal import Decimal

from research.domain import FinancialFact, Provenance
from research.normalization.models import NormalizationResult, NormalizedValue, Period

from .models import Measurements, QualityConfig


def unit_evidence(
    values: tuple[NormalizedValue, ...],
    result: NormalizationResult,
    facts: tuple[FinancialFact, ...],
) -> tuple[NormalizedValue, ...]:
    definitions = {d.metric: d for d in result.mapping.metrics}
    enriched = []
    for v in values:
        definition = definitions.get(v.metric)
        if v.reason == "unit_conflict" and not v.inputs and definition is not None:
            inputs = tuple(
                f
                for f in facts
                if f"{f.taxonomy}:{f.concept}" in definition.tags
                and (f.period_start, f.period_end) == (v.period.start, v.period.end)
            )
            v = v.model_copy(update={"inputs": inputs})
        enriched.append(v)
    return tuple(enriched)


def balance_context(
    values: tuple[NormalizedValue, ...],
    period: Period,
    facts: tuple[FinancialFact, ...],
    config: QualityConfig,
) -> tuple[Measurements, str, tuple[Provenance, ...]]:
    by_name = {
        v.metric: v
        for v in values
        if v.period.end == period.end and v.period.kind == "instant" and v.value is not None
    }
    extra: Measurements = ()
    messages = []
    provenance: list[Provenance] = []
    equity, nci, inclusive = (
        by_name.get(n)
        for n in ("equity", "noncontrolling_interest", "equity_including_noncontrolling")
    )
    if equity is not None and nci is not None:
        assert equity.value is not None and nci.value is not None
        total = equity.value + nci.value
        extra += (
            ("parent_equity", equity.value),
            ("noncontrolling_interest", nci.value),
            ("parent_plus_nci", total),
        )
        provenance.extend(f.provenance for v in (equity, nci) for f in v.inputs)
        if inclusive is not None and inclusive.value != total:
            assert inclusive.value is not None
            extra += (("inclusive_equity_minus_parent_plus_nci", inclusive.value - total),)
            messages.append(
                "Berichtetes Eigenkapital inkl. Minderheiten weicht von "
                "Eltern-Eigenkapital + MinorityInterest ab: möglicher Restatement-/"
                "Definitionskonflikt zwischen Tags/Filings; kein Ersetzen oder Addieren "
                "des Minderheitenanteils zum bereits inklusiven Wert."
            )
    temporary = tuple(
        f
        for f in facts
        if f.concept in config.temporary_equity_tags
        and f.period_start is None
        and f.period_end == period.end
        and isinstance(f.value, Decimal)
    )
    for i, f in enumerate(temporary):
        assert isinstance(f.value, Decimal)
        extra += (
            ("temporary_equity" if i == 0 else f"temporary_equity_{i}", f.value),
            (f"temporary_equity_{i}.tag", f.concept),
            (f"temporary_equity_{i}.unit", f.unit),
        )
        provenance.append(f.provenance)
        a, liabilities = by_name.get("assets"), by_name.get("liabilities")
        if a is not None and liabilities is not None and inclusive is not None:
            assert (
                a.value is not None
                and liabilities.value is not None
                and inclusive.value is not None
            )
            if a.unit == liabilities.unit == inclusive.unit == f.unit:
                extra += (
                    (
                        f"residual_after_temporary_equity_{i}",
                        a.value - liabilities.value - inclusive.value - f.value,
                    ),
                )
        messages.append(
            f"Zusätzlich berichtet: {f.concept} (temporäres Eigenkapital/"
            "redeemable NCI, außerhalb dauerhaften Eigenkapitals möglich). Restbetrag "
            "nur diagnostisch, keine Korrektur oder automatische Aufrechnung."
        )
    if not messages:
        messages.append(
            "Inklusive-Eigenkapital-Tag gemäß M2.4 verwendet. Ursache der "
            "Abweichung nicht belegt; temporäres Eigenkapital/redeemable NCI oder "
            "abweichende Restatements im Originalbericht prüfen, keine Datenkorrektur."
        )
    return extra, " ".join(messages), tuple(provenance)
