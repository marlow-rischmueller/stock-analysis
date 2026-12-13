"""Reine Auswahlfunktionen; Eingaben bleiben unverändert."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from itertools import pairwise
from typing import Literal

from .models import (
    CompanyLink,
    FinancialFact,
    HistoryContinuity,
    IssuerCikLink,
    TickerAssignment,
    _cik,
)

type FactKey = tuple[str, str, str, str, date | None, date]


def fact_key(fact: FinancialFact) -> FactKey:
    return (
        fact.company_id,
        fact.taxonomy,
        fact.concept,
        fact.unit,
        fact.period_start,
        fact.period_end,
    )


def revisions(facts: Iterable[FinancialFact], key: FactKey) -> tuple[FinancialFact, ...]:
    """Aufsteigend nach filed_at, accession; exakter Gleichstand in Eingabereihenfolge."""
    return tuple(
        sorted(
            (fact for fact in facts if fact_key(fact) == key),
            key=lambda fact: (fact.filed_at, fact.accession),
        )
    )


def fact_known_at(fact: FinancialFact, as_of: datetime) -> bool:
    """Ein Fakt ist ab Einreichung und Abruf bekannt."""
    return fact.filed_at <= as_of and fact.provenance.retrieved_at <= as_of


def facts_as_of(
    facts: Iterable[FinancialFact], as_of: datetime, *, by_accession: bool = False
) -> tuple[FinancialFact, ...]:
    """Inklusiver Stichtag; höhere accession, dann letzter Eingabeeintrag gewinnt.

    Ergebnis in Reihenfolge des ersten bis zum Stichtag sichtbaren Schlüssels.
    Bekannt erst nach Einreichung und Abruf (jeweils einschließlich).
    Mit ``by_accession`` bleibt je Accession eine Revision pro Faktenschlüssel erhalten.
    """
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError("As-of-Zeitpunkt muss timezone-aware sein")
    as_of = as_of.astimezone(UTC)
    selected: dict[tuple[FactKey, str | None], FinancialFact] = {}
    for fact in facts:
        if not fact_known_at(fact, as_of):
            continue
        key = (fact_key(fact), fact.accession if by_accession else None)
        previous = selected.get(key)
        if previous is None or (fact.filed_at, fact.accession) >= (
            previous.filed_at,
            previous.accession,
        ):
            selected[key] = fact
    return tuple(selected.values())


def validate_ticker_assignments(assignments: Iterable[TickerAssignment]) -> None:
    """Je (Ticker, Börse) höchstens eine Zuordnung zur Zeit: [von, bis).

    Verschiedene Ticker/Börsen dürfen gleichzeitig derselben Security zugeordnet
    sein. Auch identische doppelte Zuordnungen gelten als Überlappung.
    """
    groups: dict[tuple[str, str], list[TickerAssignment]] = {}
    for assignment in assignments:
        groups.setdefault((assignment.ticker, assignment.exchange), []).append(assignment)
    for group in groups.values():
        ordered = sorted(group, key=lambda assignment: assignment.valid_from)
        for previous, current in pairwise(ordered):
            if previous.valid_to is None or current.valid_from < previous.valid_to:
                raise ValueError("Überlappende Ticker-Zuordnungen")


def _active(valid_from: date, valid_to: date | None, day: date) -> bool:
    return valid_from <= day and (valid_to is None or day < valid_to)


def _check_disjoint(groups: dict[str, list[IssuerCikLink]], message: str) -> None:
    for group in groups.values():
        ordered = sorted(group, key=lambda link: link.valid_from)
        for previous, current in pairwise(ordered):
            if previous.valid_to is None or current.valid_from < previous.valid_to:
                raise ValueError(message)


def validate_issuer_cik_links(links: Iterable[IssuerCikLink]) -> None:
    """Je Emittent höchstens eine CIK zur Zeit, je CIK höchstens ein Emittent: [von, bis)."""
    by_issuer: dict[str, list[IssuerCikLink]] = {}
    by_cik: dict[str, list[IssuerCikLink]] = {}
    for link in links:
        by_issuer.setdefault(link.issuer_id, []).append(link)
        by_cik.setdefault(link.cik, []).append(link)
    _check_disjoint(by_issuer, "Überlappende CIK-Zeiträume eines Emittenten")
    _check_disjoint(by_cik, "CIK gleichzeitig mehreren Emittenten zugeordnet")


def cik_at(links: Iterable[IssuerCikLink], issuer_id: str, day: date) -> str | None:
    """CIK des Emittenten am Kalendertag; None, wenn keine Verknüpfung gilt."""
    links = tuple(links)
    validate_issuer_cik_links(links)
    for link in links:
        if link.issuer_id == issuer_id and _active(link.valid_from, link.valid_to, day):
            return link.cik
    return None


def issuer_for_cik(links: Iterable[IssuerCikLink], cik: str | int, day: date) -> str | None:
    """Emittent, dem die CIK am Kalendertag zugeordnet ist; None ohne Zuordnung."""
    links = tuple(links)
    validate_issuer_cik_links(links)
    normalized = _cik(cik)
    for link in links:
        if link.cik == normalized and _active(link.valid_from, link.valid_to, day):
            return link.issuer_id
    return None


def ticker_at(
    assignments: Iterable[TickerAssignment], security_id: str, day: date
) -> tuple[TickerAssignment, ...]:
    """Alle am Tag gültigen Ticker einer Security, sortiert nach Börse und Ticker."""
    assignments = tuple(assignments)
    validate_ticker_assignments(assignments)
    return tuple(
        sorted(
            (
                assignment
                for assignment in assignments
                if assignment.security_id == security_id
                and _active(assignment.valid_from, assignment.valid_to, day)
            ),
            key=lambda assignment: (assignment.exchange, assignment.ticker),
        )
    )


def security_for_ticker(
    assignments: Iterable[TickerAssignment], ticker: str, exchange: str, day: date
) -> str | None:
    """Security, der (Ticker, Börse) am Tag zugeordnet ist; Wiederverwendung zeitlich getrennt."""
    assignments = tuple(assignments)
    validate_ticker_assignments(assignments)
    for assignment in assignments:
        if (
            assignment.ticker == ticker
            and assignment.exchange == exchange
            and _active(assignment.valid_from, assignment.valid_to, day)
        ):
            return assignment.security_id
    return None


type Boundary = Literal[
    "start",
    "continued",
    "no_continuity",
    "not_comparable",
    "merger",
    "spin_off",
    "split_up",
    "absorption",
    "ambiguous_continuation",
    "inconsistent_event",
]


@dataclass(frozen=True)
class HistorySegment:
    """Ein CIK-Abschnitt; gleiche ``series`` bedeutet eine verbundene Reihe.

    ``boundary`` beschreibt den Übergang vom Vorgängerabschnitt, ``reason`` den
    Bruchgrund bzw. bei ``continued`` den Vergleichbarkeitsbeleg. ``gap_days`` ist
    die Kalenderlücke zum Ende des Vorgängerabschnitts (0 = direkt anschließend,
    Vorgänger läuft weiter oder kein Kandidat).
    """

    series: int
    issuer_id: str
    cik: str
    valid_from: date
    valid_to: date | None
    boundary: Boundary
    reason: str | None
    gap_days: int


NO_CONTINUITY_REASON = "Keine Vergleichbarkeitsfeststellung"
MERGER_REASON = "Fusion: mehrere Vorgängerabschnitte, nicht vergleichbar"
SPIN_OFF_REASON = "Abspaltung: Vorgänger besteht fort, nicht vergleichbar"
SPLIT_UP_REASON = "Aufspaltung: Vorgänger hat mehrere direkte Nachfolger, nicht vergleichbar"
AMBIGUOUS_REASON = (
    "Mehrere Fortsetzungskandidaten für denselben Vorgängerabschnitt, nicht verbunden"
)
REPEATED_TRANSITION_REASON = (
    "Wiederholter CIK-Übergang, Vergleichbarkeitsbeleg nicht eindeutig zuordenbar"
)
INCONSISTENT_REASON = "Strukturereignis widerspricht den Abschnittsdaten, nicht verbunden"
# Ausdrücklich am CompanyLink erfasste Arten, die immer trennen (E83/E84).
EXPLICIT_BREAKS: dict[str, tuple[Boundary, str]] = {
    "merger": ("merger", "Fusion laut CompanyLink, nicht vergleichbar"),
    "spin_off": ("spin_off", "Abspaltung laut CompanyLink, nicht vergleichbar"),
    "split_up": ("split_up", "Aufspaltung laut CompanyLink, nicht vergleichbar"),
    "absorption": ("absorption", "Aufnahme laut CompanyLink, nicht vergleichbar"),
}

type _SectionKey = tuple[str, str, date]


def _key(section: IssuerCikLink) -> _SectionKey:
    return (section.issuer_id, section.cik, section.valid_from)


@dataclass(frozen=True)
class _Candidate:
    """Struktureller Übergang X→Y; ``link`` None = eigener Abschnittswechsel,
    ``target`` None = Link ohne eindeutigen Wirkort (zählt nur als ausgehend)."""

    source: IssuerCikLink
    target: IssuerCikLink | None
    link: CompanyLink | None


def _unique_links(company_links: Iterable[CompanyLink]) -> list[CompanyLink]:
    """Identische Wiederholungen einmal; widersprüchliche Links je Paar sind ein Fehler."""
    found: dict[tuple[str, str], CompanyLink] = {}
    for link in company_links:
        pair = (link.predecessor_id, link.successor_id)
        if pair in found and found[pair] != link:
            raise ValueError("CompanyLinks für dasselbe Emittentenpaar widersprüchlich")
        found[pair] = link
    return sorted(found.values(), key=lambda link: (link.predecessor_id, link.successor_id))


def _predecessors(issuer_id: str, company_links: Iterable[CompanyLink]) -> set[str]:
    """Transitive Vorgänger einschließlich ``issuer_id``; zyklenfest."""
    links = tuple(company_links)
    found = {issuer_id}
    pending = [issuer_id]
    while pending:
        current = pending.pop()
        for link in links:
            if link.successor_id == current and link.predecessor_id not in found:
                found.add(link.predecessor_id)
                pending.append(link.predecessor_id)
    return found


def _place(
    link: CompanyLink, own: dict[str, list[IssuerCikLink]]
) -> tuple[IssuerCikLink | None, IssuerCikLink | None, bool]:
    """Wirkort eines Links: (X, Y, eindeutig).

    Y: mit ``effective_on`` der Abschnitt von s, der genau dann beginnt, sonst der erste
    Abschnitt von s. X: letzter Abschnitt von p, der vor Y.von (bzw. dem Stichtag)
    beginnt. Ohne Stichtag nur eindeutig, wenn s genau einen Abschnitt hat (E85(1)).
    """
    p_parts = own.get(link.predecessor_id, [])
    s_parts = own.get(link.successor_id, [])
    if link.effective_on is not None:
        reference: date | None = link.effective_on
        target = next((s for s in s_parts if s.valid_from == reference), None)
    else:
        target = s_parts[0] if len(s_parts) == 1 else None
        reference = s_parts[0].valid_from if s_parts else None
    source = None
    if reference is not None:
        before = [s for s in p_parts if s.valid_from < reference]
        source = before[-1] if before else None
    return source, target, target is not None and source is not None


def history_segments(
    issuer_id: str,
    cik_links: Iterable[IssuerCikLink],
    company_links: Iterable[CompanyLink],
    continuity: Iterable[HistoryContinuity],
) -> tuple[HistorySegment, ...]:
    """Geordnete CIK-Abschnitte des Emittenten samt Vorgängern (über CompanyLink).

    Positivregel (E84): X→Y wird nur verbunden, wenn X→Y ein struktureller Kandidat
    ist (eigener Abschnittswechsel oder eindeutig platzierter CompanyLink), Y genau
    einen eingehenden und X genau einen ausgehenden Kandidaten hat, keine trennende
    Art wirkt, der Vorgänger-Emittent ab Y.von nicht fortbesteht, der Emittent von Y
    nicht gesperrt ist und ``comparable=True`` genau für (X, Y) belegt ist. Ein
    Beleg für ein wiederholtes CIK-Paar desselben Emittenten ist mehrdeutig (E145).
    Fehlt eine der Voraussetzungen, beginnt eine neue Reihe mit nachrangig
    bestimmtem Grund. Details: README.
    """
    cik_links = tuple(cik_links)
    validate_issuer_cik_links(cik_links)
    links = _unique_links(company_links)
    family = _predecessors(issuer_id, links)
    own: dict[str, list[IssuerCikLink]] = {}
    for section in sorted(cik_links, key=lambda link: link.valid_from):
        own.setdefault(section.issuer_id, []).append(section)
    records: dict[tuple[str, str, str, str], HistoryContinuity] = {}
    for record in continuity:
        key = (record.from_issuer_id, record.from_cik, record.to_issuer_id, record.to_cik)
        if key in records and records[key] != record:
            raise ValueError("Vergleichbarkeit für dasselbe Abschnittspaar mehrdeutig")
        records[key] = record

    incoming: dict[_SectionKey, list[_Candidate]] = {}
    outgoing: dict[_SectionKey, list[_Candidate]] = {}
    own_transitions: Counter[tuple[str, str, str]] = Counter()
    blocked: set[str] = set()
    unresolved: set[str] = set()  # E85(2): Link ohne bestimmbares X → p mehrdeutig
    for issuer in sorted(family):
        for previous, current in pairwise(own.get(issuer, [])):
            own_transitions[issuer, previous.cik, current.cik] += 1
            candidate = _Candidate(previous, current, None)
            incoming.setdefault(_key(current), []).append(candidate)
            outgoing.setdefault(_key(previous), []).append(candidate)
    for link in links:
        if link.predecessor_id not in family:
            continue
        source, target, clear = _place(link, own)
        if not clear:
            blocked.add(link.successor_id)
        if source is None:
            unresolved.add(link.predecessor_id)
            continue
        if target is not None and clear:
            candidate = _Candidate(source, target, link)
            incoming.setdefault(_key(target), []).append(candidate)
        else:
            candidate = _Candidate(source, None, link)
        if link.kind != "spin_off":
            outgoing.setdefault(_key(source), []).append(candidate)

    def persists(issuer: str, day: date) -> bool:
        return any(s.valid_to is None or s.valid_to > day for s in own.get(issuer, []))

    def undated_heir(candidate: _Candidate) -> bool:
        """Weiterer undatierter Link aus X's Emittenten, dessen Nachfolger spätestens
        bei Y.von besteht (Wirkort auf p unbestimmt, E85(3))."""
        assert candidate.target is not None
        for link in links:
            heirs = own.get(link.successor_id, [])
            if (
                link is not candidate.link
                and link.predecessor_id == candidate.source.issuer_id
                and link.effective_on is None
                and link.kind != "spin_off"
                and heirs
                and heirs[0].valid_from <= candidate.target.valid_from
            ):
                return True
        return False

    def separating_in_span(candidate: _Candidate) -> str | None:
        """Trennende Art zwischen den Emittenten von X und Y oder in Y's Emittenten
        ohne Stichtag bzw. mit Stichtag in [X.von, Y.bis) (E85(3))."""
        x, y = candidate.source, candidate.target
        assert y is not None
        for link in links:
            if link.kind not in EXPLICIT_BREAKS:
                continue
            day = link.effective_on
            pair = {link.predecessor_id, link.successor_id} == {x.issuer_id, y.issuer_id}
            inside = day is None or (
                x.valid_from <= day and (y.valid_to is None or day < y.valid_to)
            )
            if (x.issuer_id != y.issuer_id and pair) or (
                link.successor_id == y.issuer_id and inside
            ):
                return link.kind
        return None

    sections = sorted(
        (link for link in cik_links if link.issuer_id in family),
        key=lambda link: (link.valid_from, link.issuer_id, link.cik),
    )
    result: list[HistorySegment] = []
    series_of: dict[_SectionKey, int] = {}
    next_series = 0
    for section in sections:
        candidates = incoming.get(_key(section), [])
        via_links = [c for c in candidates if c.link is not None]
        outs = [outgoing.get(_key(c.source), []) for c in candidates]
        explicit = [c.link.kind for c in via_links if c.link and c.link.kind in EXPLICIT_BREAKS]
        boundary: Boundary
        reason: str | None
        series: int | None = None
        if not candidates:
            if section.issuer_id in blocked:
                boundary, reason = "inconsistent_event", INCONSISTENT_REASON
            else:
                boundary, reason = "start", None
        elif explicit:
            boundary, reason = EXPLICIT_BREAKS[explicit[0]]
        elif len(via_links) > 1:
            boundary, reason = "merger", MERGER_REASON
        elif any(sum(o.link is not None for o in out) > 1 for out in outs):
            boundary, reason = "split_up", SPLIT_UP_REASON
        elif any(persists(c.link.predecessor_id, section.valid_from) for c in via_links if c.link):
            boundary, reason = "spin_off", SPIN_OFF_REASON
        elif (
            len(candidates) > 1
            or len(outs[0]) > 1
            or candidates[0].source.issuer_id in unresolved
            or undated_heir(candidates[0])
        ):
            boundary, reason = "ambiguous_continuation", AMBIGUOUS_REASON
        elif section.issuer_id in blocked:
            boundary, reason = "inconsistent_event", INCONSISTENT_REASON
        elif kind := separating_in_span(candidates[0]):
            boundary, reason = EXPLICIT_BREAKS[kind]
        else:
            previous = candidates[0].source
            match = records.get((previous.issuer_id, previous.cik, section.issuer_id, section.cik))
            if match is None:
                boundary, reason = "no_continuity", NO_CONTINUITY_REASON
            elif (
                previous.issuer_id == section.issuer_id
                and own_transitions[section.issuer_id, previous.cik, section.cik] > 1
            ):
                boundary, reason = "ambiguous_continuation", REPEATED_TRANSITION_REASON
            elif match.comparable:
                boundary, reason = "continued", match.evidence
                series = series_of[_key(previous)]
            else:
                boundary, reason = "not_comparable", match.reason
        ended = [c.source.valid_to for c in candidates if c.source.valid_to is not None]
        gap = 0
        if candidates and len(ended) == len(candidates):
            gap = max(0, (section.valid_from - max(ended)).days)
        if series is None:
            series = next_series
            next_series += 1
        series_of[_key(section)] = series
        result.append(
            HistorySegment(
                series,
                section.issuer_id,
                section.cik,
                section.valid_from,
                section.valid_to,
                boundary,
                reason,
                gap,
            )
        )
    return tuple(result)
