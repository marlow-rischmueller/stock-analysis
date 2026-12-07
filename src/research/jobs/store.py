"""Serialized, transactional job state on the existing owning writer.

JSON payloads retain the versioned contracts. Queue scans favor a simple local
implementation; all read/decide/write operations run under the writer batch lock.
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
    Result,
    Schedule,
)

T = TypeVar("T")
OPEN = {"queued", "running", "blocked"}


def _jobs(db: duckdb.DuckDBPyConnection) -> list[Job]:
    return [
        Job.model_validate_json(row[0])
        for row in db.execute("SELECT payload FROM job_record ORDER BY rowid").fetchall()
    ]


def _save(db: duckdb.DuckDBPyConnection, job: Job) -> None:
    db.execute(
        "INSERT INTO job_record VALUES (?, ?) "
        "ON CONFLICT (id) DO UPDATE SET payload = excluded.payload",
        [job.id, job.model_dump_json()],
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
    mass_approved: bool = False,
) -> bool:
    if mass_approved:
        db.execute("INSERT OR REPLACE INTO job_control VALUES ('mass_intake', true)")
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
    existing = next(
        (
            job
            for job in _jobs(db)
            if (job.kind, job.key) == (request.kind, request.key) and job.status in OPEN
        ),
        None,
    )
    if existing:
        if (existing.company_id, existing.provider) != (request.company_id, request.provider):
            raise ValueError("dedup identity conflict")
        # A fundamental-data event must survive coalescing with a price trigger.
        trigger = (
            "data_change"
            if "data_change" in (existing.trigger, request.trigger)
            else existing.trigger
        )
        job = existing.model_copy(
            update={
                "priority": max(existing.priority, request.priority),
                "next_run": min(existing.next_run, request.next_run),
                "trigger": trigger,
            }
        )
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
        mass_approved: bool = False,
    ) -> tuple[Job, ...]:
        batch = tuple(requests)
        rejected = False

        def operation(db: duckdb.DuckDBPyConnection) -> tuple[Job, ...]:
            nonlocal rejected
            if not _intake_allowed(db, batch, config, mass_approved):
                rejected = True
                return ()
            return tuple(_enqueue(db, item, config) for item in batch)

        jobs = self._transaction(operation)
        if rejected:
            raise MassIntakeError("Massenaufnahme erfordert Nutzerfreigabe")
        return jobs

    def jobs(self) -> tuple[Job, ...]:
        with self.writer._cursor() as db:
            return tuple(_jobs(db))

    def schedule(
        self,
        request: JobRequest,
        *,
        interval: timedelta | None = None,
        config: JobsConfig = DEFAULT_CONFIG,
        mass_approved: bool = False,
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
            if not _intake_allowed(db, (request,), config, mass_approved):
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
            for job in _jobs(db):
                if job.status == "running":
                    _save(
                        db,
                        job.model_copy(
                            update={
                                "status": "failed"
                                if job.attempts >= config.max_attempts
                                else "queued",
                                "next_run": now,
                                "error": ErrorClass.INTERRUPTED,
                            }
                        ),
                    )

        self._transaction(operation)

    def claim(self, now: datetime, config: JobsConfig) -> Job | None:
        def operation(db: duckdb.DuckDBPyConnection) -> Job | None:
            jobs = _jobs(db)
            running: dict[str, int] = {}
            for job in jobs:
                if job.status == "running":
                    running[job.provider] = running.get(job.provider, 0) + 1
            for job in sorted(jobs, key=lambda j: (-j.priority, j.next_run)):
                if job.status not in {"queued", "blocked"} or job.next_run > now:
                    continue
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
            current = next(j for j in _jobs(db) if j.id == job.id)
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
            job = next(j for j in _jobs(db) if j.id == job_id)
            if job.status == "running":
                raise ValueError("running handlers must finish before cancellation")
            if job.status in OPEN:
                _save(db, job.model_copy(update={"status": "cancelled"}))

        self._transaction(operation)

    def status(self, kind: JobType | str, key: str) -> JobStatus:
        with self.writer._cursor() as db:
            jobs = [j for j in _jobs(db) if j.kind == kind and j.key == key]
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
