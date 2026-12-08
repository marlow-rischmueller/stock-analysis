"""IR registry on the owning WriterService; append-only history, no fetching."""

from collections.abc import Callable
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


def _state_on(period: list[IrSource], day: date, mode: IrQueryMode) -> tuple[IrSource, bool] | None:
    """State of one period on day, or None; the flag marks retroactive knowledge (E76)."""
    end = _day_end(day)
    known = [item for item in period if item.recorded_at < end]
    if mode is IrQueryMode.AS_KNOWN_AT:
        state = _effective(known)
        if state is None or state.status == "retired" or not state.valid_on(day):
            return None
        return state, False
    if not period[-1].valid_on(day):  # business validity from the most recent knowledge
        return None
    if known:
        state = _effective(known)  # status as recorded up to the day
        if state is None or state.status == "retired":
            return None
        return state, not state.valid_on(day)
    usable = [item for item in period if item.status != "retired"]
    return (usable[-1], True) if usable else None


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
        """State per URL on day from the event history (not the current state).

        A URL may have several periods (re-add after retire); at most one result per
        URL: a period known on the day wins over a retroactive one, then the later period.
        """
        mode = IrQueryMode(mode)
        by_url: dict[str, list[IrSource]] = {}
        for item in self.history(company_id):  # sequence order (deterministic)
            by_url.setdefault(item.url, []).append(item)
        result: list[IrSourceOnDay] = []
        for history in by_url.values():
            best: tuple[IrSource, bool] | None = None
            for period in _periods(history):
                state = _state_on(period, day, mode)
                if state is not None and (best is None or best[1] or not state[1]):
                    best = state
            if best is not None:
                result.append(
                    IrSourceOnDay.model_validate(
                        best[0].model_dump() | {"mode": mode, "retroactive": best[1]}
                    )
                )
        return sorted(result, key=_order)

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
        live = self._live(company_id, day, mode)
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
        )
