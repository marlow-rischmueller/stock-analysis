"""Facts per history series (M2.14b2b): pure, offline, no raw data changes."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, timezone
from typing import Final
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from research.domain import (
    CompanyLink,
    FinancialFact,
    HistoryContinuity,
    HistorySegment,
    IssuerCikLink,
    facts_as_of,
    history_segments,
    validate_issuer_cik_links,
)
from research.domain.models import _cik
from research.domain.queries import Boundary, fact_known_at

HISTORY_VERSION: Final = "1.1.1"
type IdentityEntry = IssuerCikLink | CompanyLink | HistoryContinuity
# Capture time per identity entry; None = stored without capture time (legacy, unknown).
type Recorded = Mapping[IdentityEntry, datetime | None]
RECORDED_UNKNOWN: Final = "Erfassungszeit unbekannt"


@dataclass(frozen=True)
class FactOrigin:
    """Unchanged source fact, its CIK and the fact as used in the series."""

    cik: str
    fact: FinancialFact
    series_fact: FinancialFact


@dataclass(frozen=True)
class HistorySeries:
    """One connected series; ``facts`` go to ``normalize`` and ``segments`` to ``evaluate``."""

    series: int
    series_id: str
    segments: tuple[HistorySegment, ...]
    facts: tuple[FinancialFact, ...]
    origins: tuple[FactOrigin, ...]

    @property
    def ciks(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(s.cik for s in self.segments))

    @property
    def boundary(self) -> Boundary:
        return self.segments[0].boundary

    @property
    def reason(self) -> str | None:
        return self.segments[0].reason

    def origin_of(self, fact: FinancialFact) -> tuple[FactOrigin, ...]:
        """Origins of a series fact, e.g. ``NormalizedValue.inputs`` entries."""
        return tuple(o for o in self.origins if o.series_fact == fact)


@dataclass(frozen=True)
class SeriesSet:
    issuer_id: str
    as_of: datetime
    series: tuple[HistorySeries, ...]
    current: HistorySeries | None
    unassigned: tuple[tuple[str, FinancialFact], ...]
    recorded_unknown: tuple[IdentityEntry, ...] = ()
    """Used identity entries without capture time (approximation, look-back risk)."""

    @property
    def lookback_risk(self) -> bool:
        """Flag ``RECORDED_UNKNOWN``: the run may use knowledge recorded after ``as_of``."""
        return bool(self.recorded_unknown)


def _cutoff(as_of: date | datetime) -> datetime:
    """Same convention as normalization: a date includes the entire UTC day."""
    if isinstance(as_of, datetime):
        if as_of.tzinfo is None or as_of.utcoffset() is None:
            raise ValueError("As-of must be timezone-aware")
        return as_of.astimezone(UTC)
    return datetime.combine(as_of, time.max, tzinfo=UTC)


def _eastern_day(filed_at: datetime) -> date:
    """Calendar day of a filing: EDGAR acceptance times are US Eastern (America/New_York).

    A pure date (00:00:00 UTC, how date-only SEC values are stored) keeps its day.
    """
    utc = filed_at.astimezone(UTC)
    if utc.time() == time(0):
        return utc.date()
    try:
        return utc.astimezone(ZoneInfo("America/New_York")).date()
    except ZoneInfoNotFoundError:  # pragma: no cover - tzdata missing on Windows
        # US rules since 2007: second Sunday March / first Sunday November, 02:00 local.
        march = date(utc.year, 3, 8)
        march += timedelta(days=(6 - march.weekday()) % 7)
        november = date(utc.year, 11, 1)
        november += timedelta(days=(6 - november.weekday()) % 7)
        start = datetime.combine(march, time(7), UTC)
        end = datetime.combine(november, time(6), UTC)
        offset = -4 if start <= utc < end else -5
        return utc.astimezone(timezone(timedelta(hours=offset))).date()


def _known_sections(
    links: tuple[IssuerCikLink, ...], day: date, known: set[int]
) -> tuple[IssuerCikLink, ...]:
    """Sections begun by ``day``; an end after ``day`` was not yet known (open)."""
    result = []
    for index, link in enumerate(links):
        if index not in known or link.valid_from > day:
            continue
        if link.valid_to is not None and link.valid_to > day:
            link = IssuerCikLink.model_validate({**link.model_dump(), "valid_to": None})
        result.append(link)
    return tuple(result)


def build_series(
    issuer_id: str,
    cik_links: Iterable[IssuerCikLink],
    company_links: Iterable[CompanyLink],
    continuity: Iterable[HistoryContinuity],
    facts_by_cik: Mapping[str | int, Iterable[FinancialFact]],
    as_of: date | datetime,
    *,
    recorded_at: Recorded | None = None,
) -> SeriesSet:
    """Form history series as known at ``as_of`` and assign facts by their CIK.

    Point in time: sections count from ``valid_from``, links from ``effective_on`` (undated
    links only with a visible successor section). With ``recorded_at`` every identity entry
    additionally needs a recording time <= as_of; entries missing from the mapping are
    unknown (conservative: separate series). Entries mapped to None (stored before
    migration 0009) and all entries without a mapping keep the business-validity
    approximation; used ones are listed in ``recorded_unknown`` (look-back risk). Facts of
    CIKs in one series are merged with their known facts; equal fact keys become revisions
    during normalization (later filing wins via ``facts_as_of``). Details: README.
    For unassigned facts, each CIK and accession keeps its own revision per fact key.
    """
    cutoff = _cutoff(as_of)
    day = cutoff.date()
    approximated: set[int] = set()

    def known(item: IdentityEntry) -> bool:
        if recorded_at is None:
            approximated.add(id(item))
            return True
        if item not in recorded_at:
            return False
        stamp = recorded_at[item]
        if stamp is None:
            approximated.add(id(item))
            return True
        return stamp <= cutoff

    all_links = tuple(cik_links)
    validate_issuer_cik_links(all_links)
    known_links = {i for i, link in enumerate(all_links) if known(link)}
    sections = _known_sections(all_links, day, known_links)
    used_sections = tuple(
        link for i, link in enumerate(all_links) if i in known_links and link.valid_from <= day
    )
    visible_issuers = {s.issuer_id for s in sections}
    links = tuple(
        link
        for link in company_links
        if known(link)
        and (
            link.effective_on <= day
            if link.effective_on is not None
            else link.successor_id in visible_issuers
        )
    )
    records = tuple(record for record in continuity if known(record))
    visible_keys = {(s.issuer_id, s.cik) for s in sections}
    used_records = tuple(
        r
        for r in records
        if (r.from_issuer_id, r.from_cik) in visible_keys
        and (r.to_issuer_id, r.to_cik) in visible_keys
    )
    used: tuple[IdentityEntry, ...] = (*used_sections, *links, *used_records)
    recorded_unknown = tuple(item for item in used if id(item) in approximated)
    segments = history_segments(issuer_id, sections, links, records)

    grouped: dict[str, list[FinancialFact]] = {}
    for key, facts in facts_by_cik.items():
        grouped.setdefault(_cik(key), []).extend(f for f in facts if fact_known_at(f, cutoff))
    for facts in grouped.values():
        if len({f.company_id for f in facts}) > 1:
            raise ValueError("Facts of one CIK must share one company_id")

    assigned: dict[int, list[tuple[str, FinancialFact]]] = {s.series: [] for s in segments}
    unassigned: dict[str, list[FinancialFact]] = {}
    for cik in sorted(
        grouped,
        key=lambda c: min((i for i, s in enumerate(segments) if s.cik == c), default=len(segments)),
    ):
        own = [s for s in segments if s.cik == cik]
        for fact in grouped[cik]:
            if len({s.series for s in own}) == 1:
                target: int | None = own[0].series
            else:
                # One CIK in several series: the section active on the filing day decides.
                filed = _eastern_day(fact.filed_at)
                target = next(
                    (
                        s.series
                        for s in own
                        if s.valid_from <= filed and (s.valid_to is None or filed < s.valid_to)
                    ),
                    None,
                )
            if target is None:
                unassigned.setdefault(cik, []).append(fact)
            else:
                assigned[target].append((cik, fact))

    series_of_cik: dict[str, set[int]] = {}
    for s in segments:
        series_of_cik.setdefault(s.cik, set()).add(s.series)
    shared = {s.series for s in segments if len(series_of_cik[s.cik]) > 1}
    # F23: one company_id in several series would merge their results downstream.
    series_of_id: dict[str, set[int]] = {}
    for number, members in assigned.items():
        for _, fact in members:
            series_of_id.setdefault(fact.company_id, set()).add(number)
    shared |= {n for numbers in series_of_id.values() if len(numbers) > 1 for n in numbers}
    result = []
    for number, members in assigned.items():
        ids = {fact.company_id for _, fact in members}
        if len(ids) == 1 and number not in shared:
            series_id = next(iter(ids))
            pairs = [(cik, fact, fact) for cik, fact in members]
        else:
            # Several company_ids: one series identity so revisions collapse. A CIK shared
            # with another series: distinct identities keep the results distinguishable.
            # Origins keep the original company_id, CIK and accession of every value.
            series_id = f"series:{issuer_id}:{number}"
            pairs = [
                (
                    cik,
                    fact,
                    FinancialFact.model_validate({**fact.model_dump(), "company_id": series_id}),
                )
                for cik, fact in members
            ]
        result.append(
            HistorySeries(
                series=number,
                series_id=series_id,
                segments=tuple(s for s in segments if s.series == number),
                facts=tuple(used for _, _, used in pairs),
                origins=tuple(FactOrigin(cik, fact, used) for cik, fact, used in pairs),
            )
        )
    ordered = tuple(sorted(result, key=lambda s: s.series))
    own_sections = [s for s in segments if s.issuer_id == issuer_id]
    current = (
        next(s for s in ordered if s.series == own_sections[-1].series) if own_sections else None
    )
    unassigned_revisions = tuple(
        (cik, fact)
        for cik, facts in unassigned.items()
        for fact in facts_as_of(facts, cutoff, by_accession=True)
    )
    return SeriesSet(issuer_id, cutoff, ordered, current, unassigned_revisions, recorded_unknown)
