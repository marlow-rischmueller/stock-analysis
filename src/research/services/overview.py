"""Read service (M2.19): DB -> history series (as of) -> normalization -> quality.

Pure orchestration of existing modules; no formulas, no network, no writes.
"""

from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime, time
from typing import Literal

from research.domain import (
    Company,
    CompanyLink,
    CorporateAction,
    FinancialFact,
    HistoryContinuity,
    HistorySegment,
    IssuerCikLink,
    PriceBar,
    PriceBasis,
    Security,
    facts_as_of,
)
from research.history import HISTORY_VERSION, Recorded, build_series
from research.normalization import NORMALIZATION_VERSION, NormalizationConfig, normalize
from research.quality import QUALITY_VERSION, QualityConfig, ScheduleConfig, evaluate
from research.quality.report import schedule_assessment
from research.storage import Repository

from .models import (
    SERVICE_VERSION,
    CompanyOverview,
    IdentityRef,
    SegmentView,
    SeriesView,
    Versions,
)


class ReadServiceError(Exception):
    """Base of read service errors."""


class CompanyNotFound(ReadServiceError, LookupError):
    pass


class SecurityNotFound(ReadServiceError, LookupError):
    pass


class IdentityConflict(ReadServiceError, ValueError):
    """Stored identity or fact assignment is contradictory (e.g. one CIK, two company ids)."""


class CikReused(IdentityConflict):
    """A CIK has visible sections for distinct issuers."""


def _visible_cik_links(
    repository: Repository, links: Iterable[IssuerCikLink], cutoff: datetime
) -> Iterable[IssuerCikLink]:
    started = tuple(link for link in links if link.valid_from <= cutoff.date())
    if not started:
        return
    # M2.25b also treats stored legacy links without a capture time as known.
    recorded = repository.identity_recorded_at(started)
    for link in started:
        if link in recorded:
            stamp = recorded[link]
            if stamp is None or stamp <= cutoff:
                yield link


def _reject_reused_ciks(repository: Repository, ciks: Iterable[str], cutoff: datetime) -> None:
    """Reject any CIK to be read with visible sections for distinct issuers."""
    for cik in dict.fromkeys(ciks):
        links = _visible_cik_links(repository, repository.issuer_cik_links_for_cik(cik), cutoff)
        if len({link.issuer_id for link in links}) > 1:
            raise CikReused(f"CIK {cik} is assigned to multiple issuers.")


def _find_company(repository: Repository, company_id: str, cutoff: datetime) -> Company:
    for company in repository.companies(as_of=cutoff):
        if company.id == company_id:
            return company
    raise CompanyNotFound("Company not found")


def company_facts_as_of(
    repository: Repository,
    company_id: str,
    cutoff: datetime,
    concepts: Sequence[str] | None = None,
) -> tuple[FinancialFact, ...]:
    """Read facts by company ID, checking its master CIK and visible own sections."""
    cutoff = _cutoff(cutoff)
    company = _find_company(repository, company_id, cutoff)
    sections = _visible_cik_links(repository, repository.issuer_cik_links(company_id), cutoff)
    _reject_reused_ciks(repository, (company.cik, *(s.cik for s in sections)), cutoff)
    return repository.facts_as_of(company_id, cutoff, concepts)


def _cutoff(as_of: date | datetime) -> datetime:
    """Same convention as normalization and history: a date includes the entire UTC day."""
    if isinstance(as_of, datetime):
        if as_of.tzinfo is None or as_of.utcoffset() is None:
            raise ValueError("As-of must be timezone-aware")
        return as_of.astimezone(UTC)
    return datetime.combine(as_of, time.max, tzinfo=UTC)


def find_security(
    repository: Repository, security_id: str, *, as_of: datetime | None = None
) -> Security:
    for company in repository.companies(as_of=as_of):
        for security in repository.securities(company.id, as_of=as_of):
            if security.id == security_id:
                return security
    raise SecurityNotFound("Security not found")


def security_prices(
    repository: Repository,
    security_id: str,
    as_of: date | datetime,
    *,
    basis: PriceBasis,
    start: date | None = None,
    end: date | None = None,
) -> tuple[PriceBar, ...]:
    """Price bars of one basis as known at ``as_of``; optional inclusive trading-day range."""
    if start is not None and end is not None and start > end:
        raise ValueError("Start after end")
    cutoff = _cutoff(as_of)
    find_security(repository, security_id, as_of=cutoff)
    bars = repository.prices_as_of(security_id, cutoff, basis=PriceBasis(basis))
    return tuple(
        b
        for b in bars
        if (start is None or b.trading_day >= start) and (end is None or b.trading_day <= end)
    )


type _Identity = IssuerCikLink | CompanyLink | HistoryContinuity


def _ref(item: _Identity) -> IdentityRef:
    if isinstance(item, IssuerCikLink):
        return IdentityRef(
            kind="issuer_cik_link", key=(item.issuer_id, item.cik, item.valid_from.isoformat())
        )
    if isinstance(item, CompanyLink):
        return IdentityRef(kind="company_link", key=(item.predecessor_id, item.successor_id))
    return IdentityRef(
        kind="history_continuity",
        key=(item.from_issuer_id, item.from_cik, item.to_issuer_id, item.to_cik),
    )


def _unique[T](items: Iterable[T]) -> tuple[T, ...]:
    return tuple(dict.fromkeys(items))


def _identity(
    repository: Repository, company_id: str, cutoff: datetime
) -> tuple[
    set[str],
    tuple[IssuerCikLink, ...],
    tuple[CompanyLink, ...],
    tuple[HistoryContinuity, ...],
    Recorded,
]:
    """Identity entries known at ``cutoff`` of the issuer, its transitive predecessors and
    the direct successors of those (needed by history_segments for split/heir rules).

    Known = same rule as ``build_series(recorded_at=...)``: capture time <= cutoff, or
    stored without capture time (legacy NULL: business validity as flagged approximation).
    Entries recorded later never select the family, the CIKs or the facts (F21). Read
    without as-of because the as-of readers hide legacy rows.
    Dated company links are effective from their event day. An undated link needs a
    visible successor section to select its predecessor (same rule as ``build_series``).
    """
    recorded: dict[IssuerCikLink | CompanyLink | HistoryContinuity, datetime | None] = {}

    def known[T: (IssuerCikLink, CompanyLink, HistoryContinuity)](
        items: Iterable[T],
    ) -> tuple[T, ...]:
        unique = _unique(items)
        stored = repository.identity_recorded_at(unique)
        result = []
        for item in unique:
            if item in stored:
                stamp = stored[item]
                if stamp is None or stamp <= cutoff:
                    recorded[item] = stamp
                    result.append(item)
        return tuple(result)

    family = {company_id}
    pending = [company_id]
    links: list[CompanyLink] = []
    sections_by_issuer: dict[str, tuple[IssuerCikLink, ...]] = {}
    day = cutoff.date()
    while pending:
        member = pending.pop(0)
        sections = known(repository.issuer_cik_links(member))
        sections_by_issuer[member] = sections
        visible = any(section.valid_from <= day for section in sections)
        for link in known(repository.company_links(member)):
            if link.effective_on is not None and link.effective_on > day:
                continue
            links.append(link)
            if (
                link.successor_id == member
                and link.predecessor_id not in family
                and (link.effective_on is not None or visible)
            ):
                family.add(link.predecessor_id)
                pending.append(link.predecessor_id)
    unique_links = _unique(links)
    issuers = family | {link.successor_id for link in unique_links if link.predecessor_id in family}
    sections_by_issuer.update(
        (issuer, known(repository.issuer_cik_links(issuer))) for issuer in sorted(issuers - family)
    )
    sections = tuple(
        section for issuer in sorted(issuers) for section in sections_by_issuer[issuer]
    )
    continuity = known(
        record for member in sorted(family) for record in repository.history_continuity(member)
    )
    return family, sections, unique_links, continuity, recorded


def _facts_by_cik(
    repository: Repository,
    ciks: tuple[str, ...],
    cutoff: datetime,
) -> dict[str | int, tuple[FinancialFact, ...]]:
    """Facts per CIK: stored under a Company with this CIK or under ``sec:<cik>`` (SEC
    ingest without Company row). Facts of one CIK under two ids are a conflict."""
    _reject_reused_ciks(repository, ciks, cutoff)
    companies = repository.companies(as_of=cutoff)
    result: dict[str | int, tuple[FinancialFact, ...]] = {}
    for cik in ciks:
        ids = _unique([*(c.id for c in companies if c.cik == cik), f"sec:{cik}"])
        found = [
            facts
            for i in ids
            if (facts := repository.facts_as_of(i, cutoff, include_revisions=True))
        ]
        if len(found) > 1:
            raise IdentityConflict("Facts of one CIK under several company ids")
        result[cik] = found[0] if found else ()
    return result


def company_overview(
    repository: Repository,
    company_id: str,
    as_of: date | datetime,
    *,
    security_id: str | None = None,
    price_basis: PriceBasis = PriceBasis.UNADJUSTED,
    quality_config: QualityConfig | None = None,
    normalization_config: NormalizationConfig | None = None,
    schedule_config: ScheduleConfig | None = None,
) -> CompanyOverview:
    """Data basis and data quality of ``company_id`` as known at ``as_of`` (README)."""
    cutoff = _cutoff(as_of)
    company = _find_company(repository, company_id, cutoff)

    family, sections, links, continuity, recorded = _identity(repository, company_id, cutoff)
    own_known = any(s.issuer_id == company_id for s in sections)

    series_views: tuple[SeriesView, ...] = ()
    unassigned = 0
    refs: tuple[IdentityRef, ...] = ()
    facts: tuple[FinancialFact, ...] | None
    history: tuple[HistorySegment, ...] = ()
    if own_known:
        # Facts only for CIKs of the issuer and its predecessors (successor sections are
        # context for history_segments, never part of this issuer's series).
        ciks = _unique(
            s.cik for s in sections if s.issuer_id in family and s.valid_from <= cutoff.date()
        )
        try:
            series_set = build_series(
                company_id,
                sections,
                links,
                continuity,
                _facts_by_cik(repository, ciks, cutoff),
                cutoff,
                recorded_at=recorded,
            )
        except IdentityConflict:
            raise
        except ValueError as error:
            raise IdentityConflict("Contradictory identity data") from error
        current = series_set.current
        series_views = tuple(
            SeriesView(
                series=s.series,
                series_id=s.series_id,
                current=current is not None and s.series == current.series,
                ciks=s.ciks,
                # Count winners per source company within this series. Normalization can
                # additionally reconcile equal keys across CIKs of a confirmed continuation.
                fact_count=len(facts_as_of((origin.fact for origin in s.origins), cutoff)),
                segments=tuple(
                    SegmentView(
                        issuer_id=g.issuer_id,
                        cik=g.cik,
                        valid_from=g.valid_from,
                        valid_to=g.valid_to,
                        boundary=g.boundary,
                        reason=g.reason,
                        gap_days=g.gap_days,
                    )
                    for g in s.segments
                ),
            )
            for s in series_set.series
        )
        unassigned = len(series_set.unassigned)
        refs = tuple(_ref(item) for item in series_set.recorded_unknown)
        facts = current.facts if current is not None else None
        history = current.segments if current is not None else ()
    else:
        # No CIK section known at as_of: company master data as in the M2.6 report pipeline.
        _reject_reused_ciks(repository, (company.cik,), cutoff)
        facts = repository.facts_as_of(company_id, cutoff)

    securities = repository.securities(company_id, as_of=cutoff)
    security_note: Literal["no_security", "multiple_securities"] | None = None
    if security_id is not None:
        if all(s.id != security_id for s in securities):
            raise SecurityNotFound("Security not found")
        chosen: str | None = security_id
    elif len(securities) == 1:
        chosen = securities[0].id
    else:
        chosen = None
        security_note = "multiple_securities" if securities else "no_security"
    basis = PriceBasis(price_basis)
    prices: tuple[PriceBar, ...] = ()
    actions: tuple[CorporateAction, ...] = ()
    if chosen is not None:
        prices = repository.prices_as_of(chosen, cutoff, basis=basis)
        actions = repository.corporate_actions_as_of(chosen, cutoff)

    quality = None
    schedule_note = None
    if facts is not None:
        normalized = normalize(facts, cutoff, config=normalization_config)
        plan, schedule_note = schedule_assessment(normalized, schedule_config or ScheduleConfig())
        quality = evaluate(
            normalized,
            config=quality_config or QualityConfig(),
            prices=prices,
            actions=actions,
            security_id=chosen,
            expected_filings=plan,
            source_facts=facts,
            history=history,
        )

    return CompanyOverview(
        company_id=company_id,
        as_of=cutoff,
        versions=Versions(
            service=SERVICE_VERSION,
            normalization=NORMALIZATION_VERSION,
            quality=QUALITY_VERSION,
            history=HISTORY_VERSION,
        ),
        identity_basis="issuer_cik_links" if own_known else "company_master",
        series=series_views,
        unassigned_fact_count=unassigned,
        lookback_risk=bool(refs),
        recorded_unknown=refs,
        security_id=chosen,
        security_note=security_note,
        price_basis=basis,
        price_count=len(prices),
        action_count=len(actions),
        schedule_note=schedule_note,
        quality=quality,
        quality_note=None if facts is not None else "no_cik_section_at_as_of",
    )
