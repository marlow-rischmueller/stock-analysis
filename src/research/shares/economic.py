"""Economic share count in base shares; only with complete, evidenced coverage of all classes."""

from collections.abc import Iterable
from datetime import date
from decimal import Decimal

from .models import (
    EconomicInput,
    EconomicShareCount,
    EconomicWarning,
    NotAssessableReason,
    ShareClassCount,
    ShareClassEquivalence,
    ShareClassMapping,
    ShareCountExtraction,
    ShareEvidence,
)


class _NotAssessable(Exception):
    def __init__(self, code: NotAssessableReason, reason: str) -> None:
        super().__init__(reason)
        self.code: NotAssessableReason = code
        self.reason = reason


def _describe(evidence: ShareEvidence) -> str:
    if evidence.origin == "official_filing":
        return f"Dokument {evidence.accession}: „{evidence.excerpt}“"
    return f"Manuell bestätigt: {evidence.note}"


def _stable(models: Iterable[ShareClassMapping | ShareClassEquivalence]) -> list[str]:
    return sorted(model.model_dump_json() for model in models)


def economic_share_count(
    counts: ShareCountExtraction,
    mappings: Iterable[ShareClassMapping],
    equivalences: Iterable[ShareClassEquivalence],
    *,
    day: date,
    base_security_id: str,
) -> EconomicShareCount:
    """Σ count × ratio in base shares of ``base_security_id``.

    Mapping and ratio must each be valid on the count's instant and on ``day`` (one entry
    covering both). Not assessable with reason: conflict, class of the document without a
    usable count, mixed instants, instant after ``day``, unknown member, missing/expired or
    ambiguous ratio. Single-class issuers (no member): value unchanged, ratio 1 implicit."""
    mapping_list = tuple(mappings)
    equivalence_list = tuple(equivalences)
    try:
        instant, selected, single = _select(counts, day)
        inputs: list[EconomicInput] = []
        evidence: list[str] = []
        for count in selected:
            if single:
                security, ratio = base_security_id, Decimal(1)
                evidence.append("Einklassiger Emittent: Verhältnis 1 implizit")
            else:
                security, mapping_note = _security(counts, count, mapping_list, instant, day)
                ratio, ratio_note = _ratio(
                    security, base_security_id, equivalence_list, instant, day
                )
                evidence += [mapping_note, ratio_note]
            evidence.append(f"Zahl {count.fact_id} ({counts.accession}): {count.raw_text!r}")
            inputs.append(
                EconomicInput(
                    class_member=count.class_member,
                    security_id=security,
                    fact_id=count.fact_id,
                    count=count.value,
                    ratio=ratio,
                    product=count.value * ratio,
                )
            )
    except _NotAssessable as error:
        return EconomicShareCount(
            status="not_assessable",
            value=None,
            base_security_id=base_security_id,
            day=day,
            instant=None,
            formula="",
            inputs=(),
            evidence=(),
            reason_code=error.code,
            reason=error.reason,
        )
    total = sum((item.product for item in inputs), Decimal(0))
    terms = " + ".join(f"{item.count} × {item.ratio}" for item in inputs)
    if single:
        formula = f"{terms} (einklassig, Verhältnis 1 implizit) = {total}"
    else:
        formula = f"Σ Anzahl × Verhältnis = {terms} = {total}"
    return EconomicShareCount(
        status="ok",
        value=total,
        base_security_id=base_security_id,
        day=day,
        instant=instant,
        formula=formula,
        inputs=tuple(inputs),
        evidence=tuple(dict.fromkeys(evidence)),
        warnings=_total_warnings(counts, selected, instant),
    )


def _select(
    extraction: ShareCountExtraction, day: date
) -> tuple[date, list[ShareClassCount], bool]:
    if extraction.conflicts:
        raise _NotAssessable("conflict", "Widersprüchliche Angaben im Dokument; kein Wert gewählt")
    if len({count.concept for count in extraction.counts}) > 1:
        raise _NotAssessable("ambiguous", "Mehrere Konzepte; nur eines je Berechnung")
    counted = {count.class_member for count in extraction.counts}
    missing = [m for m in extraction.class_members if m is not None and m not in counted]
    if missing:
        raise _NotAssessable(
            "missing_class",
            "Klassen ohne verwendbare Zahl (keine Teilsumme): " + ", ".join(missing),
        )
    if not extraction.counts:
        raise _NotAssessable("no_count", "Keine verwendbare Aktienzahl im Dokument")
    classed = [count for count in extraction.counts if count.class_member is not None]
    # With classes present, a dimensionless fact is a reported total and is not added.
    selected = classed or list(extraction.counts)
    instants = {count.instant for count in selected}
    if len(instants) > 1:
        raise _NotAssessable(
            "mixed_instants",
            "Unterschiedliche Stichtage: " + ", ".join(sorted(d.isoformat() for d in instants)),
        )
    instant = instants.pop()
    blocking = [
        skip.fact_id or "?"
        for skip in extraction.skipped
        if skip.class_status in ("class", "unknown")
        and (skip.instant is None or skip.instant == instant)
    ]
    if blocking:
        raise _NotAssessable(
            "skipped_class_fact",
            "Übersprungene Klassenfakten (Stichtag gleich oder unbekannt), keine Teilsumme: "
            + ", ".join(blocking),
        )
    if instant > day:
        raise _NotAssessable(
            "instant_after_day", f"Stichtag {instant.isoformat()} liegt nach {day.isoformat()}"
        )
    return instant, selected, not classed


def _total_warnings(
    extraction: ShareCountExtraction, selected: list[ShareClassCount], instant: date
) -> tuple[EconomicWarning, ...]:
    """Reported total without dimension vs. sum of class counts (shares, not equivalents)."""
    if all(count.class_member is None for count in selected):
        return ()
    class_sum = sum((count.value for count in selected), Decimal(0))
    return tuple(
        EconomicWarning(
            code="total_mismatch",
            message=(
                f"Gesamtangabe {total.value} (Fakt {total.fact_id}) weicht von der Summe der "
                f"Klassen {class_sum} (Stückzahl) ab; nicht addiert"
            ),
        )
        for total in extraction.counts
        if total.class_member is None and total.instant == instant and total.value != class_sum
    )


def _security(
    extraction: ShareCountExtraction,
    count: ShareClassCount,
    mappings: tuple[ShareClassMapping, ...],
    instant: date,
    day: date,
) -> tuple[str, str]:
    member = count.class_member
    found = [
        mapping
        for mapping in mappings
        if mapping.cik == extraction.cik
        and mapping.class_member == member
        and mapping.covers(instant)
        and mapping.covers(day)
    ]
    securities = {mapping.security_id for mapping in found}
    if not securities:
        raise _NotAssessable("unknown_member", f"Keine gültige Zuordnung für {member}")
    if len(securities) > 1:
        raise _NotAssessable("ambiguous", f"Mehrdeutige Zuordnung für {member}")
    chosen = ShareClassMapping.model_validate_json(_stable(found)[0])
    return chosen.security_id, (
        f"Zuordnung {member} → {chosen.security_id}: {_describe(chosen.evidence)}"
    )


def _ratio(
    security: str,
    base: str,
    equivalences: tuple[ShareClassEquivalence, ...],
    instant: date,
    day: date,
) -> tuple[Decimal, str]:
    if security == base:
        return Decimal(1), f"Basis {base}: Verhältnis 1"
    found = [
        item
        for item in equivalences
        if item.security_id == security
        and item.base_security_id == base
        and item.covers(instant)
        and item.covers(day)
    ]
    ratios = {item.ratio for item in found}
    if not ratios:
        raise _NotAssessable(
            "missing_ratio",
            f"Kein für {instant.isoformat()} bis {day.isoformat()} gültiges Verhältnis "
            f"{security} → {base}",
        )
    if len(ratios) > 1:
        raise _NotAssessable("ambiguous", f"Mehrdeutiges Verhältnis {security} → {base}")
    chosen = ShareClassEquivalence.model_validate_json(_stable(found)[0])
    return chosen.ratio, (
        f"Verhältnis {security} = {chosen.ratio} {base}: {_describe(chosen.evidence)}"
    )
