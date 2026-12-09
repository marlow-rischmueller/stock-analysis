"""Serialized, transactional job state on the existing owning writer.

JSON payloads retain the versioned contracts. Migration 0004 mirrors kind, key
and status into columns so open-job and per-key queries filter in SQL instead of
parsing the whole history. All read/decide/write operations run under the writer
batch lock.
"""

from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
from typing import TypeVar
from uuid import uuid4

import duckdb

from research.storage import WriterService

from .calendar import new_york, next_market_close
from .models import (
    DEFAULT_CONFIG,
    ApprovalStatus,
    Company,
    ErrorClass,
    Job,
    JobRequest,
    JobsConfig,
    JobStatus,
    JobType,
    MassIntakeError,
    MassIntakeStatus,
    Result,
    Schedule,
)

T = TypeVar("T")
OPEN = {"queued", "running", "blocked"}
_OPEN_SQL = "status IN ('queued', 'running', 'blocked')"
_WAITING_SQL = "status IN ('queued', 'blocked')"


def _select(
    db: duckdb.DuckDBPyConnection, where: str = "true", params: list[object] | None = None
) -> list[Job]:
    # Insertion order (rowid) is FIFO order and per-key history order.
    rows = db.execute(
        f"SELECT payload FROM job_record WHERE {where} ORDER BY rowid", params or []
    ).fetchall()
    return [Job.model_validate_json(row[0]) for row in rows]


def _for_key(db: duckdb.DuckDBPyConnection, kind: str, key: str, where: str) -> list[Job]:
    return _select(db, f"kind = ? AND job_key = ? AND {where}", [str(kind), key])


def _by_id(db: duckdb.DuckDBPyConnection, job_id: str) -> Job:
    return _select(db, "id = ?", [job_id])[0]


def _save(db: duckdb.DuckDBPyConnection, job: Job) -> None:
    db.execute(
        "INSERT INTO job_record (id, payload, kind, job_key, status) VALUES (?, ?, ?, ?, ?) "
        "ON CONFLICT (id) DO UPDATE SET payload = excluded.payload, status = excluded.status",
        [job.id, job.model_dump_json(), str(job.kind), job.key, job.status],
    )


def _absorb(target: Job, source: Job | JobRequest, next_run: datetime) -> Job:
    """Coalesce source into target: higher priority, given time, data_change kept."""
    trigger = "data_change" if "data_change" in (target.trigger, source.trigger) else target.trigger
    return target.model_copy(
        update={
            "priority": max(target.priority, source.priority),
            "next_run": next_run,
            "trigger": trigger,
        }
    )


def _company(db: duckdb.DuckDBPyConnection, company_id: str) -> Company:
    row = db.execute("SELECT payload FROM job_company WHERE id = ?", [company_id]).fetchone()
    # Unknown company IDs never inherit ticker-based authorization.
    return Company.model_validate_json(row[0]) if row else Company(id=company_id, ticker="")


def _trusted(company: Company, config: JobsConfig) -> bool:
    return company.ticker.upper() in config.test_tickers


def _allowed(job: JobRequest, company: Company, config: JobsConfig) -> bool:
    if job.kind == JobType.DOCUMENTS:
        return _trusted(company, config) or company.download
    if job.kind == JobType.AI_ANALYSIS:
        return _trusted(company, config) or company.ai
    return True


def _intake_allowed(
    db: duckdb.DuckDBPyConnection,
    requests: Iterable[JobRequest],
    config: JobsConfig,
) -> bool:
    approved = db.execute("SELECT approved FROM job_control WHERE id = 'mass_intake'").fetchone()
    if approved and approved[0]:
        return True
    companies = {row[0] for row in db.execute("SELECT company_id FROM job_universe").fetchall()}
    companies.update(item.company_id for item in requests)
    unapproved = sum(
        not (_trusted(c := _company(db, cid), config) or c.download or c.ai) for cid in companies
    )
    return unapproved <= config.max_unapproved_companies


def _enqueue(db: duckdb.DuckDBPyConnection, request: JobRequest, config: JobsConfig) -> Job:
    open_jobs = _for_key(db, request.kind, request.key, _OPEN_SQL)
    for job in open_jobs:
        if (job.company_id, job.provider) != (request.company_id, request.provider):
            raise ValueError("dedup identity conflict")
    # A running job stays untouched; at most one waiting follow-up per key exists.
    existing = next((job for job in open_jobs if job.status != "running"), None)
    if existing:
        # A fundamental-data event must survive coalescing with a price trigger.
        job = _absorb(existing, request, min(existing.next_run, request.next_run))
    else:
        allowed = _allowed(request, _company(db, request.company_id), config)
        job = Job(
            **request.model_dump(),
            id=str(uuid4()),
            status="queued" if allowed else "blocked",
            error=None if allowed else ErrorClass.MISSING_APPROVAL,
        )
    _save(db, job)
    db.execute("INSERT OR IGNORE INTO job_universe VALUES (?)", [request.company_id])
    return job


class JobStore:
    def __init__(self, writer: WriterService) -> None:
        self.writer = writer

    def _transaction(self, operation: Callable[[duckdb.DuckDBPyConnection], T]) -> T:
        result: list[T] = []

        def execute(db: duckdb.DuckDBPyConnection) -> None:
            result.append(operation(db))

        self.writer._write(execute)
        return result[0]

    def set_company(self, company: Company) -> None:
        def operation(db: duckdb.DuckDBPyConnection) -> None:
            db.execute(
                "INSERT OR REPLACE INTO job_company VALUES (?, ?)",
                [company.id, company.model_dump_json()],
            )

        self._transaction(operation)

    def approvals(self, company_id: str, *, config: JobsConfig = DEFAULT_CONFIG) -> ApprovalStatus:
        with self.writer._cursor() as db:
            company = _company(db, company_id)
        trusted = _trusted(company, config)
        return ApprovalStatus(
            company=company,
            test_listed=trusted,
            download_allowed=trusted or company.download,
            ai_allowed=trusted or company.ai,
        )

    def enqueue(
        self,
        requests: Iterable[JobRequest],
        *,
        config: JobsConfig = DEFAULT_CONFIG,
    ) -> tuple[Job, ...]:
        batch = tuple(requests)
        rejected = False

        def operation(db: duckdb.DuckDBPyConnection) -> tuple[Job, ...]:
            nonlocal rejected
            if not _intake_allowed(db, batch, config):
                rejected = True
                return ()
            return tuple(_enqueue(db, item, config) for item in batch)

        jobs = self._transaction(operation)
        if rejected:
            raise MassIntakeError("Massenaufnahme erfordert Nutzerfreigabe")
        return jobs

    def jobs(self) -> tuple[Job, ...]:
        with self.writer._cursor() as db:
            return tuple(_select(db))

    def schedule(
        self,
        request: JobRequest,
        *,
        interval: timedelta | None = None,
        config: JobsConfig = DEFAULT_CONFIG,
    ) -> None:
        market = (
            request.kind == JobType.PRICES and interval is None and config.prices_market_schedule
        )
        seconds = (
            int(interval.total_seconds())
            if interval is not None
            else {
                JobType.CORPORATE_ACTIONS: config.corporate_actions_seconds,
                JobType.SEC_SUBMISSIONS: config.sec_submissions_seconds,
            }.get(request.kind)
        )
        if not market and seconds is None:
            raise ValueError("explicit interval required for this job type")
        if market:
            request = request.model_copy(
                update={
                    "next_run": next_market_close(
                        request.next_run - timedelta(microseconds=1),
                        close=config.market_close,
                        holidays=config.holidays,
                    )
                }
            )
        schedule = Schedule(request=request, interval_seconds=seconds, market=market)
        rejected = False

        def operation(db: duckdb.DuckDBPyConnection) -> None:
            nonlocal rejected
            if not _intake_allowed(db, (request,), config):
                rejected = True
                return
            db.execute(
                "INSERT OR REPLACE INTO job_schedule VALUES (?, ?, ?)",
                [request.kind, request.key, schedule.model_dump_json()],
            )
            db.execute("INSERT OR IGNORE INTO job_universe VALUES (?)", [request.company_id])

        self._transaction(operation)
        if rejected:
            raise MassIntakeError("Massenaufnahme erfordert Nutzerfreigabe")

    def catch_up(self, now: datetime, config: JobsConfig, *, startup: bool = False) -> None:
        def operation(db: duckdb.DuckDBPyConnection) -> None:
            for row in db.execute("SELECT payload FROM job_schedule").fetchall():
                schedule = Schedule.model_validate_json(row[0])
                request = schedule.request
                if request.next_run > now:
                    continue
                # Registration already passed the global intake gate.
                trigger = "catch_up" if startup else "schedule"
                _enqueue(db, request.model_copy(update={"trigger": trigger}), config)
                next_run = (
                    next_market_close(now, close=config.market_close, holidays=config.holidays)
                    if schedule.market
                    else now + timedelta(seconds=schedule.interval_seconds or 1)
                )
                updated = schedule.model_copy(
                    update={"request": request.model_copy(update={"next_run": next_run})}
                )
                db.execute(
                    "UPDATE job_schedule SET payload = ? WHERE kind = ? AND job_key = ?",
                    [updated.model_dump_json(), request.kind, request.key],
                )

        self._transaction(operation)

    def recover(self, now: datetime, config: JobsConfig) -> None:
        def operation(db: duckdb.DuckDBPyConnection) -> None:
            for job in _select(db, "status = 'running'"):
                waiting = _for_key(db, job.kind, job.key, _WAITING_SQL)
                if waiting:
                    # The follow-up repeats the same idempotent work: it absorbs the
                    # interrupted run instead of creating a second waiting job.
                    interrupted = {"status": "failed", "error": ErrorClass.INTERRUPTED}
                    _save(db, job.model_copy(update=interrupted))
                    _save(db, _absorb(waiting[0], job, min(waiting[0].next_run, now)))
                    continue
                _save(
                    db,
                    job.model_copy(
                        update={
                            "status": "failed" if job.attempts >= config.max_attempts else "queued",
                            "next_run": now,
                            "error": ErrorClass.INTERRUPTED,
                        }
                    ),
                )

        self._transaction(operation)

    def claim(self, now: datetime, config: JobsConfig) -> Job | None:
        def operation(db: duckdb.DuckDBPyConnection) -> Job | None:
            jobs = _select(db, _OPEN_SQL)
            running: dict[str, int] = {}
            running_keys = set()
            for job in jobs:
                if job.status == "running":
                    running[job.provider] = running.get(job.provider, 0) + 1
                    running_keys.add((job.kind, job.key))
            for job in sorted(jobs, key=lambda j: (-j.priority, j.next_run)):
                if job.status not in {"queued", "blocked"} or job.next_run > now:
                    continue
                if (job.kind, job.key) in running_keys:
                    continue  # follow-up waits until the active run finished
                error = None
                if not _allowed(job, _company(db, job.company_id), config):
                    error = ErrorClass.MISSING_APPROVAL
                elif db.execute(
                    "SELECT 1 FROM job_circuit WHERE provider = ?", [job.provider]
                ).fetchone():
                    error = ErrorClass.PROVIDER_CIRCUIT
                if error:
                    _save(db, job.model_copy(update={"status": "blocked", "error": error}))
                    continue
                if running.get(job.provider, 0) >= config.limit(job.provider):
                    continue
                if job.kind == JobType.VALUATION_PRICE_DRIVEN and job.trigger != "data_change":
                    day = new_york(now).date()
                    reserved = db.execute(
                        "SELECT 1 FROM job_daily WHERE company_id = ? AND trading_day = ?",
                        [job.company_id, day],
                    ).fetchone()
                    if day.weekday() >= 5 or day in config.holidays or reserved:
                        _save(
                            db,
                            job.model_copy(
                                update={
                                    "status": "queued",
                                    "error": ErrorClass.DAILY_LIMIT,
                                    "next_run": next_market_close(
                                        now, close=config.market_close, holidays=config.holidays
                                    ),
                                }
                            ),
                        )
                        continue
                    db.execute("INSERT INTO job_daily VALUES (?, ?)", [job.company_id, day])
                claimed = job.model_copy(
                    update={
                        "status": "running",
                        "attempts": job.attempts + 1,
                        "last_attempt": now,
                        "error": None,
                    }
                )
                _save(db, claimed)
                return claimed
            return None

        return self._transaction(operation)

    def finish(self, job: Job, result: Result, now: datetime, config: JobsConfig) -> None:
        def operation(db: duckdb.DuckDBPyConnection) -> None:
            current = _by_id(db, job.id)
            if current.status != "running" or current.attempts != job.attempts:
                raise ValueError("job is not the claimed attempt")
            permanent = result.error in {
                ErrorClass.FORBIDDEN,
                ErrorClass.CONTRACT,
                ErrorClass.MISSING_HANDLER,
            }
            retry = (
                result.error is not None and not permanent and job.attempts < config.max_attempts
            )
            delay = min(
                config.max_backoff_seconds, config.backoff_seconds * 2 ** (job.attempts - 1)
            )
            follow = _for_key(db, current.kind, current.key, _WAITING_SQL)
            if retry and follow:
                # The waiting follow-up absorbs the retry, but not before the backoff.
                not_before = max(follow[0].next_run, now + timedelta(seconds=delay))
                _save(db, _absorb(follow[0], current, not_before))
                retry = False
            _save(
                db,
                current.model_copy(
                    update={
                        "status": "queued" if retry else "failed" if result.error else "succeeded",
                        "error": result.error,
                        "next_run": now + timedelta(seconds=delay) if retry else current.next_run,
                        "last_success": now if result.error is None else current.last_success,
                    }
                ),
            )
            if result.error == ErrorClass.FORBIDDEN:
                db.execute("INSERT OR IGNORE INTO job_circuit VALUES (?)", [job.provider])

        self._transaction(operation)

    def reset_circuit(self, provider: str) -> None:
        def operation(db: duckdb.DuckDBPyConnection) -> None:
            db.execute("DELETE FROM job_circuit WHERE provider = ?", [provider])

        self._transaction(operation)

    def cancel(self, job_id: str) -> None:
        def operation(db: duckdb.DuckDBPyConnection) -> None:
            job = _by_id(db, job_id)
            if job.status == "running":
                raise ValueError("running handlers must finish before cancellation")
            if job.status in OPEN:
                _save(db, job.model_copy(update={"status": "cancelled"}))

        self._transaction(operation)

    def status(self, kind: JobType | str, key: str) -> JobStatus:
        with self.writer._cursor() as db:
            jobs = _for_key(db, kind, key, "true")
            row = db.execute(
                "SELECT payload FROM job_schedule WHERE kind = ? AND job_key = ?", [kind, key]
            ).fetchone()
        active = next((j for j in jobs if j.status in OPEN), None)
        latest = active or (jobs[-1] if jobs else None)
        dates = [j.next_run for j in jobs if j.status in OPEN]
        if row:
            dates.append(Schedule.model_validate_json(row[0]).request.next_run)
        return JobStatus(
            kind=JobType(kind),
            key=key,
            status=latest.status if latest else None,
            last_attempt=max((j.last_attempt for j in jobs if j.last_attempt), default=None),
            last_success=max((j.last_success for j in jobs if j.last_success), default=None),
            next_run=min(dates, default=None),
            error=latest.error if latest else None,
        )

    def approve_mass_intake(self, now: datetime) -> None:
        """Trusted backend action after an explicit user approval (E09)."""
        self._set_mass_intake(True, now)

    def revoke_mass_intake(self, now: datetime) -> None:
        self._set_mass_intake(False, now)

    def _set_mass_intake(self, approved: bool, now: datetime) -> None:
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("mass intake time must be timezone aware")

        def operation(db: duckdb.DuckDBPyConnection) -> None:
            db.execute(
                "INSERT OR REPLACE INTO job_control (id, approved, changed_at) "
                "VALUES ('mass_intake', ?, ?)",
                [approved, now],
            )

        self._transaction(operation)

    def mass_intake(self) -> MassIntakeStatus:
        with self.writer._cursor() as db:
            row = db.execute(
                "SELECT approved, changed_at FROM job_control WHERE id = 'mass_intake'"
            ).fetchone()
        return MassIntakeStatus(approved=bool(row and row[0]), changed_at=row[1] if row else None)
