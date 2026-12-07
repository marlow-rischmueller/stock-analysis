"""Reine Auswahlfunktionen; Eingaben bleiben unverändert."""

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


def facts_as_of(facts: Iterable[FinancialFact], as_of: datetime) -> tuple[FinancialFact, ...]:
    """Inklusiver Stichtag; höhere accession, dann letzter Eingabeeintrag gewinnt.

    Ergebnis in Reihenfolge des ersten bis zum Stichtag sichtbaren Schlüssels.
    retrieved_at ist ausdrücklich kein Veröffentlichungszeitpunkt.
    """
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError("As-of-Zeitpunkt muss timezone-aware sein")
    as_of = as_of.astimezone(UTC)
    selected: dict[FactKey, FinancialFact] = {}
    for fact in facts:
        if fact.filed_at > as_of:
            continue
        key = fact_key(fact)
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
    "start", "continued", "no_continuity", "not_comparable", "merger", "spin_off"
]


@dataclass(frozen=True)
class HistorySegment:
    """Ein CIK-Abschnitt; gleiche ``series`` bedeutet eine verbundene Reihe.

    ``boundary`` beschreibt den Übergang vom Vorgängerabschnitt, ``reason`` den
    Bruchgrund bzw. bei ``continued`` den Vergleichbarkeitsbeleg. ``gap_days`` ist
    die Kalenderlücke zum Ende des Vorgängerabschnitts (0 = direkt anschließend
    oder Vorgänger läuft weiter).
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
NO_COMPANY_LINK_REASON = "Vergleichbarkeit über Emittenten ohne CompanyLink"
MERGER_REASON = "Fusion: mehrere Vorgängerabschnitte, nicht vergleichbar"
SPIN_OFF_REASON = "Abspaltung: Vorgänger besteht fort, nicht vergleichbar"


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


def _latest_before(
    sections: Iterable[IssuerCikLink], issuers: set[str], day: date
) -> list[IssuerCikLink]:
    """Je Emittent der letzte vor ``day`` beginnende Abschnitt (Kandidat als Vorgänger)."""
    latest: dict[str, IssuerCikLink] = {}
    for section in sections:
        if section.issuer_id in issuers and section.valid_from < day:
            current = latest.get(section.issuer_id)
            if current is None or section.valid_from > current.valid_from:
                latest[section.issuer_id] = section
    return sorted(latest.values(), key=lambda link: (link.issuer_id, link.cik))


def _origins(
    section: IssuerCikLink,
    sections: list[IssuerCikLink],
    company_links: tuple[CompanyLink, ...],
) -> list[IssuerCikLink]:
    """Vorgängerabschnitte: im selben Emittenten der vorherige Abschnitt, sonst
    (erster Abschnitt) die Abschnitte direkter CompanyLink-Vorgänger, ersatzweise
    die indirekter Vorgänger (für die sichtbare Bruchkennzeichnung)."""
    own = _latest_before(sections, {section.issuer_id}, section.valid_from)
    if own:
        return own
    direct = {
        link.predecessor_id
        for link in company_links
        if link.successor_id == section.issuer_id and link.predecessor_id != section.issuer_id
    }
    found = _latest_before(sections, direct, section.valid_from)
    if found:
        return found
    indirect = _predecessors(section.issuer_id, company_links) - {section.issuer_id}
    return _latest_before(sections, indirect, section.valid_from)


def history_segments(
    issuer_id: str,
    cik_links: Iterable[IssuerCikLink],
    company_links: Iterable[CompanyLink],
    continuity: Iterable[HistoryContinuity],
) -> tuple[HistorySegment, ...]:
    """Geordnete CIK-Abschnitte des Emittenten samt Vorgängern (über CompanyLink).

    Paare entstehen nur entlang tatsächlicher Verknüpfungen (gleicher Emittent oder
    CompanyLink), nicht nach zeitlicher Nachbarschaft. Nur ein ``comparable=True``-
    Eintrag für genau einen beendeten Vorgängerabschnitt verbindet zu einer Reihe;
    über Emittentengrenzen zusätzlich nur mit direktem CompanyLink. Mehrere
    Vorgänger (``merger``) oder ein fortbestehender Vorgänger (``spin_off``) ergeben
    stets getrennte Reihen. Sonst beginnt eine neue Reihe mit Bruchgrund.
    """
    cik_links = tuple(cik_links)
    company_links = tuple(company_links)
    validate_issuer_cik_links(cik_links)
    issuers = _predecessors(issuer_id, company_links)
    sections = sorted(
        (link for link in cik_links if link.issuer_id in issuers),
        key=lambda link: (link.valid_from, link.issuer_id, link.cik),
    )
    records: dict[tuple[str, str, str, str], HistoryContinuity] = {}
    for record in continuity:
        key = (record.from_issuer_id, record.from_cik, record.to_issuer_id, record.to_cik)
        if key in records and records[key] != record:
            raise ValueError("Vergleichbarkeit für dasselbe Abschnittspaar mehrdeutig")
        records[key] = record
    linked = {(link.predecessor_id, link.successor_id) for link in company_links}
    result: list[HistorySegment] = []
    series_of: dict[tuple[str, str, date], int] = {}
    next_series = 0
    for section in sections:
        origins = _origins(section, sections, company_links)
        boundary: Boundary = "start"
        reason: str | None = None
        gap = 0
        series: int | None = None
        ended = [o.valid_to for o in origins if o.valid_to is not None]
        if len(origins) > 1:
            boundary, reason = "merger", MERGER_REASON
            if len(ended) == len(origins):
                gap = max(0, (section.valid_from - max(ended)).days)
        elif origins:
            previous = origins[0]
            if previous.valid_to is None or section.valid_from < previous.valid_to:
                # Gleicher Emittent ist durch validate_issuer_cik_links ausgeschlossen.
                boundary, reason = "spin_off", SPIN_OFF_REASON
            else:
                gap = (section.valid_from - previous.valid_to).days
                match = records.get(
                    (previous.issuer_id, previous.cik, section.issuer_id, section.cik)
                )
                if match is None:
                    boundary, reason = "no_continuity", NO_CONTINUITY_REASON
                elif (
                    previous.issuer_id != section.issuer_id
                    and (previous.issuer_id, section.issuer_id) not in linked
                ):
                    boundary, reason = "no_continuity", NO_COMPANY_LINK_REASON
                elif match.comparable:
                    boundary, reason = "continued", match.evidence
                    series = series_of[(previous.issuer_id, previous.cik, previous.valid_from)]
                else:
                    boundary, reason = "not_comparable", match.reason
        if series is None:
            series = next_series
            next_series += 1
        series_of[(section.issuer_id, section.cik, section.valid_from)] = series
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
