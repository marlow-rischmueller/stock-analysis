"""Reine Auswahlfunktionen; Eingaben bleiben unverändert."""

from collections.abc import Iterable
from datetime import UTC, date, datetime
from itertools import pairwise

from .models import FinancialFact, TickerAssignment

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
