"""IR registry on the owning WriterService; append-only history, no fetching."""

from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, time, timedelta
from typing import TypeVar

import duckdb

from research.storage import WriterService

from .models import (
    KIND_PRIORITY,
    IrCoverage,
    IrCoverageStatus,
    IrQueryMode,
    IrSource,
    IrSourceOnDay,
    IrSourceStatus,
    normalize_ir_url,
)

T = TypeVar("T")
_START = ("unverified", "verified")


class IrRegistryError(ValueError):
    """Registry rule violated; nothing was written."""


def _rows(db: duckdb.DuckDBPyConnection, company_id: str, url: str | None = None) -> list[IrSource]:
    sql = "SELECT payload FROM ir_source_event WHERE company_id = ?"
    params: list[object] = [company_id]
    if url is not None:
        sql += " AND url = ?"
        params.append(url)
    rows = db.execute(sql + " ORDER BY seq", params).fetchall()
    return [_load(row[0]) for row in rows]


def _load(payload: str) -> IrSource:
    """Parse a stored row; its ValidationError would echo the JSON, so never chain it."""
    item: IrSource | None = None
    try:
        item = IrSource.model_validate_json(payload)
    except ValueError:
        pass
    if item is None:
        raise IrRegistryError("gespeicherter Registry-Eintrag ist ungültig")
    return item


def _latest(history: list[IrSource]) -> dict[str, IrSource]:
    latest: dict[str, IrSource] = {}
    for item in history:
        latest[item.url] = item
    return latest


def _insert(db: duckdb.DuckDBPyConnection, source: IrSource) -> None:
    db.execute(
        "INSERT INTO ir_source_event (company_id, url, status, recorded_at, payload) "
        "VALUES (?, ?, ?, ?, ?)",
        [
            source.company_id,
            source.url,
            source.status,
            source.recorded_at,
            source.model_dump_json(),
        ],
    )


def _order(source: IrSource) -> tuple[int, str]:
    return KIND_PRIORITY[source.kind], source.url


def _day_end(day: date) -> datetime:
    """Exclusive end of the query day in UTC: events recorded before it are known."""
    return datetime.combine(day + timedelta(days=1), time(0), tzinfo=UTC)


def _periods(history: list[IrSource]) -> list[list[IrSource]]:
    """Split one URL's history (sequence order) into periods: add ... retire."""
    periods: list[list[IrSource]] = []
    for item in history:
        if not periods or periods[-1][-1].status == "retired":
            periods.append([])
        periods[-1].append(item)
    return periods


def _next_valid_to(
    current: IrSource, status: IrSourceStatus, at: datetime, valid_to: date | None
) -> date | None:
    """Explicit end wins; a retire keeps an inherited end only if it is not later
    than the recording day (otherwise the retire takes effect when recorded)."""
    if valid_to is not None:
        return valid_to
    inherited = current.valid_to
    if status == "retired" and inherited is not None and inherited > at.astimezone(UTC).date():
        return None
    return inherited


def _effective(known: list[IrSource]) -> IrSource | None:
    """Last known state; a retire with an end date keeps the prior status until valid_to.

    A retire without valid_to takes effect when recorded (update_status stores an
    inherited end only if it lies on or before the recording day).
    """
    if not known:
        return None
    last = known[-1]
    if last.status != "retired" or last.valid_to is None:
        return last
    prior = [item for item in known if item.status != "retired"]
    if not prior:
        return last
    return prior[-1].model_copy(update={"valid_to": last.valid_to})


def _known_state(period: list[IrSource], day: date) -> IrSource | None:
    """as_known_at: state from events recorded up to the end of the day only."""
    end = _day_end(day)
    state = _effective([item for item in period if item.recorded_at < end])
    if state is None or state.status == "retired" or not state.valid_on(day):
        return None
    return state


def _applied_validity(period: list[IrSource]) -> tuple[date, date | None] | None:
    """Business validity from the most recent knowledge of a period.

    A retire without valid_to ends the period on its recording day (UTC); a period
    whose end is not after its start was never valid.
    """
    last = period[-1]
    end = last.valid_to
    if last.status == "retired" and end is None:
        end = last.recorded_at.astimezone(UTC).date()
    if end is not None and end <= last.valid_from:
        return None
    return last.valid_from, end


def _valid_state(period: list[IrSource], day: date) -> tuple[IrSource, bool] | None:
    """as_valid_on candidate with the applied validity; flag: period known on the day."""
    applied = _applied_validity(period)
    if applied is None or day < applied[0] or (applied[1] is not None and day >= applied[1]):
        return None
    end = _day_end(day)
    known = [item for item in period if item.recorded_at < end]
    if known:
        state = _effective(known)  # status as recorded up to the day
        if state is None or state.status == "retired":
            return None
    else:  # before the first recording: most recent status except retired
        usable = [item for item in period if item.status != "retired"]
        if not usable:
            return None
        state = usable[-1]
    return state.model_copy(update={"valid_from": applied[0], "valid_to": applied[1]}), bool(known)


def _same(left: IrSource, right: IrSource) -> bool:
    return left.model_dump() == right.model_dump()


def states_on_day(history: Sequence[IrSource], day: date, mode: IrQueryMode) -> list[IrSourceOnDay]:
    """State per URL on day from one company's event history (sequence order).

    At most one result per URL; among periods the later one wins (as_known_at). For
    as_valid_on (E92) a result equal to the as_known_at result of that URL is unflagged;
    otherwise retroactive=True, preferring a period known on the day, then the later one.
    """
    mode = IrQueryMode(mode)
    by_url: dict[str, list[IrSource]] = {}
    for item in history:
        by_url.setdefault(item.url, []).append(item)
    result: list[IrSourceOnDay] = []
    for events in by_url.values():
        periods = _periods(events)
        known: IrSource | None = None
        for period in periods:
            state = _known_state(period, day)
            if state is not None:
                known = state  # later period wins
        chosen: tuple[IrSource, bool] | None
        if mode is IrQueryMode.AS_KNOWN_AT:
            chosen = (known, False) if known is not None else None
        else:
            chosen = None
            candidates = [c for c in (_valid_state(p, day) for p in periods) if c is not None]
            if known is not None and any(_same(state, known) for state, _ in candidates):
                chosen = (known, False)
            else:
                best: tuple[IrSource, bool] | None = None
                for state, period_known in candidates:
                    if best is None or period_known or not best[1]:
                        best = (state, period_known)
                chosen = (best[0], True) if best is not None else None
        if chosen is not None:
            result.append(
                IrSourceOnDay.model_validate(
                    chosen[0].model_dump() | {"mode": mode, "retroactive": chosen[1]}
                )
            )
    return sorted(result, key=_order)


class IrRegistry:
    def __init__(self, writer: WriterService) -> None:
        self.writer = writer

    def _transaction(self, operation: Callable[[duckdb.DuckDBPyConnection], T]) -> T:
        result: list[T] = []
        errors: list[IrRegistryError] = []

        def execute(db: duckdb.DuckDBPyConnection) -> None:
            try:
                result.append(operation(db))
            except IrRegistryError as error:
                errors.append(error)  # nothing written; transaction commits empty

        self.writer._write(execute)
        if errors:
            raise errors[0]
        return result[0]

    def add(self, source: IrSource) -> None:
        if source.status not in _START:
            raise IrRegistryError("neuer Eintrag beginnt mit unverified oder verified")

        def operation(db: duckdb.DuckDBPyConnection) -> None:
            known = db.execute("SELECT 1 FROM company WHERE id = ?", [source.company_id])
            if known.fetchone() is None:
                raise IrRegistryError("unbekannte Firma; Eintrag nicht angelegt")
            history = _rows(db, source.company_id, source.url)
            if history and history[-1].status != "retired":
                raise IrRegistryError("für Firma und URL existiert bereits ein aktiver Eintrag")
            if history and source.recorded_at < history[-1].recorded_at:
                raise IrRegistryError("Zeitpunkt liegt vor dem letzten Eintrag")
            _insert(db, source)

        self._transaction(operation)

    def update_status(
        self,
        company_id: str,
        url: str,
        status: IrSourceStatus,
        *,
        at: datetime,
        note: str | None = None,
        valid_to: date | None = None,
        verified_at: datetime | None = None,
    ) -> IrSource:
        """Append a status event; ``at`` is the recording time (never backdated),
        ``verified_at`` the real check time (default ``at``, only for verified, <= at)."""
        normalized = normalize_ir_url(url)
        verified = status == "verified"

        def operation(db: duckdb.DuckDBPyConnection) -> IrSource:
            history = _rows(db, company_id, normalized)
            if not history:
                raise IrRegistryError("unbekannte IR-Quelle")
            current = history[-1]
            if current.status == "retired":
                raise IrRegistryError("stillgelegte Quelle; neu anlegen statt ändern")
            if current.status == status:
                raise IrRegistryError("Status unverändert")
            updated: IrSource | None = None
            try:
                updated = IrSource.model_validate(
                    current.model_dump()
                    | {
                        "status": status,
                        "note": note,
                        "recorded_at": at,
                        "verified_at": (verified_at or at) if verified else verified_at,
                        "verified_by": "manual" if verified else None,
                        "valid_to": _next_valid_to(current, status, at, valid_to),
                    }
                )
            except ValueError:
                pass  # the error text/inputs may echo note or URL; never chain it
            if updated is None:
                raise IrRegistryError("ungültiger Statuswechsel")
            if updated.recorded_at < current.recorded_at:
                raise IrRegistryError("Zeitpunkt liegt vor dem letzten Eintrag")
            _insert(db, updated)
            return updated

        return self._transaction(operation)

    def retire(
        self, company_id: str, url: str, *, at: datetime, note: str, valid_to: date | None = None
    ) -> IrSource:
        return self.update_status(company_id, url, "retired", at=at, note=note, valid_to=valid_to)

    def history(self, company_id: str, url: str | None = None) -> tuple[IrSource, ...]:
        normalized = normalize_ir_url(url) if url is not None else None
        with self.writer._cursor() as db:
            return tuple(_rows(db, company_id, normalized))

    def current(self, company_id: str) -> tuple[IrSource, ...]:
        """Latest state per URL, including retired ones, ordered by priority."""
        return tuple(sorted(_latest(list(self.history(company_id))).values(), key=_order))

    def _live(self, company_id: str, day: date, mode: IrQueryMode) -> list[IrSourceOnDay]:
        """State per URL on day from the event history (not the current state)."""
        return states_on_day(self.history(company_id), day, mode)

    def active_sources(
        self,
        company_id: str,
        day: date,
        *,
        include_unverified: bool = False,
        mode: IrQueryMode = IrQueryMode.AS_KNOWN_AT,
    ) -> tuple[IrSourceOnDay, ...]:
        """Usable sources on day: verified (optionally unverified), never broken/retired.

        Default ``as_known_at`` keeps automatic runs reproducible (E76).
        """
        allowed = {"verified", "unverified"} if include_unverified else {"verified"}
        return tuple(s for s in self._live(company_id, day, mode) if s.status in allowed)

    def coverage(
        self, company_id: str, day: date, *, mode: IrQueryMode = IrQueryMode.AS_KNOWN_AT
    ) -> IrCoverage:
        history = self.history(company_id)
        live = states_on_day(history, day, mode)
        removed = 0
        if IrQueryMode(mode) is IrQueryMode.AS_VALID_ON:
            # F17: URLs as_known_at delivers but as_valid_on drops (later knowledge only).
            delivered = {s.url for s in live}
            known = states_on_day(history, day, IrQueryMode.AS_KNOWN_AT)
            removed = sum(s.url not in delivered for s in known)
        statuses = {s.status for s in live}
        if "verified" in statuses:
            status = IrCoverageStatus.VERIFIED
        elif "unverified" in statuses:
            status = IrCoverageStatus.UNVERIFIED_ONLY
        elif "broken" in statuses:
            status = IrCoverageStatus.BROKEN
        else:
            status = IrCoverageStatus.NONE
        return IrCoverage(
            company_id=company_id,
            day=day,
            status=status,
            source_count=len(live),
            mode=IrQueryMode(mode),
            retroactive_count=sum(s.retroactive for s in live),
            retroactively_removed_count=removed,
        )
