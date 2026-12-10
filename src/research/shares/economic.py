"""Economic share count in base shares; only with complete, evidenced coverage of all classes."""

from collections.abc import Iterable
from datetime import date
from decimal import (
    Context,
    Decimal,
    DivisionByZero,
    Inexact,
    InvalidOperation,
    Overflow,
    localcontext,
)

from .models import (
    BLOCKING_CLASS_STATUSES,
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

# Significant digits for products and sums. Results needing more digits are not assessable
# (Inexact trapped) instead of being rounded silently; the default context has only 28.
DECIMAL_PRECISION = 50


class _NotAssessable(Exception):
    def __init__(
        self, code: NotAssessableReason, reason: str, members: tuple[str, ...] = ()
    ) -> None:
        super().__init__(reason)
        self.code: NotAssessableReason = code
        self.reason = reason
        # Classes known from valid mappings (mapping_mismatch, M2.15b2c fix-1).
        self.members = members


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
    precision: int = DECIMAL_PRECISION,
) -> EconomicShareCount:
    """Σ count × ratio in base shares of ``base_security_id``.

    ``ok`` only if the classes of the document at the instant equal exactly the classes of the
    mappings valid for CIK, instant and ``day`` and each class has exactly one usable value.
    Mapping and ratio must each be valid on the count's instant and on ``day`` (one entry
    covering both). Not assessable with reason otherwise (conflict, skipped class fact, class
    without usable count, unmapped class, mapped class missing, mixed instants, instant after
    ``day``, missing/expired or ambiguous ratio). Without class dimension only with exactly
    one valid mapping; value unchanged with ratio 1 when that security is the base.

    Products and the sum are exact within ``precision`` significant digits; a result that
    would need rounding is not assessable (``inexact``)."""
    traps = [Inexact, InvalidOperation, DivisionByZero, Overflow]
    with localcontext(Context(prec=precision, traps=traps)):
        try:
            return _economic(counts, mappings, equivalences, day, base_security_id)
        except Inexact:
            return _not_assessable(
                "inexact",
                f"Ergebnis nicht exakt mit {precision} signifikanten Stellen darstellbar; "
                "nicht gerundet",
                day,
                base_security_id,
                counts,
            )


def _not_assessable(
    code: NotAssessableReason,
    reason: str,
    day: date,
    base_security_id: str,
    counts: ShareCountExtraction | None = None,
    members: tuple[str, ...] = (),
) -> EconomicShareCount:
    return EconomicShareCount(
        status="not_assessable",
        value=None,
        base_security_id=base_security_id,
        day=day,
        instant=None,
        formula="",
        inputs=(),
        evidence=(),
        reason_code=code,
        reason=reason,
        accession=counts.accession if counts else None,
        class_members=tuple(dict.fromkeys([*(_class_members(counts) if counts else ()), *members])),
        document_instant=_document_instant(counts) if counts else None,
        class_like_skipped=_class_like_skipped(counts) if counts else (),
    )


def _class_like_skipped(counts: ShareCountExtraction) -> tuple[str, ...]:
    """Skipped facts that may carry a class (any instant), in document order."""
    return tuple(
        skip.fact_id or "?"
        for skip in counts.skipped
        if skip.class_status in BLOCKING_CLASS_STATUSES
    )


def _class_members(counts: ShareCountExtraction) -> tuple[str, ...]:
    """Class members of the document (dimension present), in document order."""
    return tuple(dict.fromkeys(m for m in counts.class_members if m is not None))


def _document_instant(counts: ShareCountExtraction) -> date | None:
    """Latest reported date of the document: counts, conflicts and blocking skipped facts
    (same definition as the filing date in ``stored_economic_share_count``, M2.15b2b)."""
    dates = [c.instant for c in counts.counts] + [c.instant for c in counts.conflicts]
    dates += [
        s.instant
        for s in counts.skipped
        if s.instant is not None and s.class_status in BLOCKING_CLASS_STATUSES
    ]
    return max(dates, default=None)


def _economic(
    counts: ShareCountExtraction,
    mappings: Iterable[ShareClassMapping],
    equivalences: Iterable[ShareClassEquivalence],
    day: date,
    base_security_id: str,
) -> EconomicShareCount:
    mapping_list = tuple(mappings)
    equivalence_list = tuple(equivalences)
    try:
        instant, selected, single = _select(counts, day)
        valid = [
            mapping
            for mapping in mapping_list
            if mapping.cik == counts.cik and mapping.covers(instant) and mapping.covers(day)
        ]
        # M2.15b2c fix-1: a mismatch keeps the classes of the valid mappings (>= 2 valid
        # mappings = multi-class even if the document omits or untags a class).
        mapped = tuple(dict.fromkeys(mapping.class_member or "(ohne Klasse)" for mapping in valid))
        if single and len(valid) != 1:
            raise _NotAssessable(
                "mapping_mismatch",
                f"Ohne Klassen nur mit genau einer gültigen Zuordnung ({len(valid)} gültig)",
                mapped,
            )
        if len({(c.class_member_namespace, c.class_member) for c in selected}) != len(selected):
            raise _NotAssessable("ambiguous", "Gleiches Member in verschiedenen Namensräumen")
        inputs: list[EconomicInput] = []
        evidence: list[str] = []
        sources: list[ShareEvidence] = []
        for count in selected:
            if single:
                security = valid[0].security_id
                mapping_note = f"Einklassig → {security}: {_describe(valid[0].evidence)}"
                mapping_source = valid[0].evidence
            else:
                security, mapping_note, mapping_source = _security(
                    counts, count, mapping_list, instant, day
                )
            ratio, ratio_note, ratio_source = _ratio(
                security, base_security_id, equivalence_list, instant, day
            )
            evidence += [mapping_note, ratio_note]
            sources += [mapping_source] if ratio_source is None else [mapping_source, ratio_source]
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
        if not single:
            present = {count.class_member for count in selected}
            unmatched = sorted(
                mapping.class_member or "(ohne Klasse)"
                for mapping in valid
                if mapping.class_member not in present
            )
            if unmatched:
                raise _NotAssessable(
                    "mapping_mismatch",
                    "Gültig zugeordnete Klassen fehlen im Dokument: " + ", ".join(unmatched),
                    mapped,
                )
    except _NotAssessable as error:
        return _not_assessable(
            error.code, error.reason, day, base_security_id, counts, error.members
        )
    total = sum((item.product for item in inputs), Decimal(0))
    terms = " + ".join(f"{item.count} × {item.ratio}" for item in inputs)
    if single:
        implicit = ", Verhältnis 1 implizit" if inputs[0].security_id == base_security_id else ""
        formula = f"{terms} (einklassig{implicit}) = {total}"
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
        accession=counts.accession,
        concept=selected[0].concept,
        class_members=_class_members(counts),
        document_instant=_document_instant(counts),
        class_like_skipped=_class_like_skipped(counts),
        sources=tuple({source.model_dump_json(): source for source in sources}.values()),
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
        if skip.class_status in BLOCKING_CLASS_STATUSES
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
) -> tuple[str, str, ShareEvidence]:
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
    return (
        chosen.security_id,
        f"Zuordnung {member} → {chosen.security_id}: {_describe(chosen.evidence)}",
        chosen.evidence,
    )


def _ratio(
    security: str,
    base: str,
    equivalences: tuple[ShareClassEquivalence, ...],
    instant: date,
    day: date,
) -> tuple[Decimal, str, ShareEvidence | None]:
    if security == base:
        return Decimal(1), f"Basis {base}: Verhältnis 1", None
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
    return (
        chosen.ratio,
        f"Verhältnis {security} = {chosen.ratio} {base}: {_describe(chosen.evidence)}",
        chosen.evidence,
    )
