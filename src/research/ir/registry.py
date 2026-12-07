"""IR registry on the owning WriterService; append-only history, no fetching."""

from collections.abc import Callable
from datetime import date, datetime
from typing import TypeVar

import duckdb

from research.storage import WriterService

from .models import (
    KIND_PRIORITY,
    IrCoverage,
    IrCoverageStatus,
    IrSource,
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
    ) -> IrSource:
        normalized = normalize_ir_url(url)

        def operation(db: duckdb.DuckDBPyConnection) -> IrSource:
            history = _rows(db, company_id, normalized)
            if not history:
                raise IrRegistryError("unbekannte IR-Quelle")
            current = history[-1]
            if current.status == "retired":
                raise IrRegistryError("stillgelegte Quelle; neu anlegen statt ändern")
            if current.status == status:
                raise IrRegistryError("Status unverändert")
            verified = status == "verified"
            updated: IrSource | None = None
            try:
                updated = IrSource.model_validate(
                    current.model_dump()
                    | {
                        "status": status,
                        "note": note,
                        "recorded_at": at,
                        "verified_at": at if verified else None,
                        "verified_by": "manual" if verified else None,
                        "valid_to": valid_to if valid_to is not None else current.valid_to,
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

    def _live(self, company_id: str, day: date) -> list[IrSource]:
        return [s for s in self.current(company_id) if s.status != "retired" and s.valid_on(day)]

    def active_sources(
        self, company_id: str, day: date, *, include_unverified: bool = False
    ) -> tuple[IrSource, ...]:
        """Usable sources on day: verified (optionally unverified), never broken/retired."""
        allowed = {"verified", "unverified"} if include_unverified else {"verified"}
        return tuple(s for s in self._live(company_id, day) if s.status in allowed)

    def coverage(self, company_id: str, day: date) -> IrCoverage:
        live = self._live(company_id, day)
        statuses = {s.status for s in live}
        if "verified" in statuses:
            status = IrCoverageStatus.VERIFIED
        elif "unverified" in statuses:
            status = IrCoverageStatus.UNVERIFIED_ONLY
        elif "broken" in statuses:
            status = IrCoverageStatus.BROKEN
        else:
            status = IrCoverageStatus.NONE
        return IrCoverage(company_id=company_id, day=day, status=status, source_count=len(live))
