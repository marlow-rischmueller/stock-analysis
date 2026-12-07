"""M2.16: follow-up jobs during runs, SQL-filterable job columns, mass intake action.

Expectations are hand specified from the package order (E09-E11, E61), not
derived from the implementation.
"""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from research.jobs import (
    Company,
    ErrorClass,
    JobRequest,
    JobsConfig,
    JobStore,
    JobType,
    MassIntakeError,
    Result,
    Scheduler,
)
from research.storage import MigrationError, WriterService

MIGRATIONS = Path("src/research/storage/migrations")


def stamp(day=4, hour=22, minute=0):
    return datetime(2026, 12, day, hour, minute, tzinfo=UTC)


def request(kind="prices", key="MSFT", **changes):
    return JobRequest.model_validate(
        dict(kind=kind, key=key, company_id=key, provider="fake", next_run=stamp()) | changes
    )


@pytest.fixture
def store(tmp_path):
    with WriterService(tmp_path / "jobs.duckdb") as writer:
        yield JobStore(writer)


class Reenqueue:
    """Fake handler that enqueues the same key while its own run is active."""

    def __init__(self, store, requests_during_first_run, results=()):
        self.store = store
        self.pending = list(requests_during_first_run)
        self.results = list(results)
        self.calls = []

    def run(self, job):
        self.calls.append(job)
        if len(self.calls) == 1:
            for item in self.pending:
                self.store.enqueue([item])
        return self.results.pop(0) if self.results else Result()


def runner_for(store, handler, now=None, config=None):
    runner = Scheduler(
        store,
        {kind: handler for kind in JobType},
        clock=lambda: now or stamp(),
        config=config or JobsConfig(),
    )
    runner.start()
    return runner


def statuses(store):
    return [job.status for job in store.jobs()]


def test_enqueue_during_run_creates_followup_executed_exactly_once(store):
    store.enqueue([request()])
    handler = Reenqueue(store, [request()])
    runner = runner_for(store, handler)
    assert runner.tick() == 2
    assert len(handler.calls) == 2
    assert handler.calls[0].id != handler.calls[1].id
    assert statuses(store) == ["succeeded", "succeeded"]
    assert runner.tick() == 0
    assert len(handler.calls) == 2


def test_repeated_enqueue_during_run_coalesces_into_one_followup(store):
    store.enqueue([request()])
    handler = Reenqueue(
        store,
        [
            request(priority=1, next_run=stamp(4, 22)),
            request(priority=7, next_run=stamp(4, 22), trigger="data_change"),
            request(priority=3, next_run=stamp(4, 21)),
        ],
    )
    runner = runner_for(store, handler)
    assert runner.tick(max_jobs=1) == 1
    jobs = store.jobs()
    assert [j.status for j in jobs] == ["succeeded", "queued"]
    follow = jobs[1]
    assert (follow.priority, follow.next_run, follow.trigger) == (7, stamp(4, 21), "data_change")
    assert runner.tick() == 1
    assert len(handler.calls) == 2
    assert runner.tick() == 0


def test_followup_is_not_claimed_while_key_is_running(store):
    store.enqueue([request()])
    first = store.claim(stamp(), JobsConfig(provider_limit=5))
    follow = store.enqueue([request()])[0]
    assert follow.id != first.id
    assert follow.status == "queued"
    assert store.claim(stamp(), JobsConfig(provider_limit=5)) is None
    assert store.status("prices", "MSFT").status == "running"


def test_followup_runs_after_failed_running_job(store):
    store.enqueue([request()])
    handler = Reenqueue(store, [request()], results=[Result(error=ErrorClass.CONTRACT)])
    runner = runner_for(store, handler)
    assert runner.tick() == 2
    assert statuses(store) == ["failed", "succeeded"]


def test_transient_failure_with_followup_keeps_single_open_job_and_backoff(store):
    store.enqueue([request()])
    handler = Reenqueue(store, [request()], results=[Result(error=ErrorClass.TRANSIENT)])
    config = JobsConfig(backoff_seconds=60)
    runner = runner_for(store, handler, config=config)
    assert runner.tick() == 1
    jobs = store.jobs()
    # The follow-up absorbs the retry: one open job, earliest run after backoff.
    assert [j.status for j in jobs] == ["failed", "queued"]
    assert jobs[1].next_run == stamp(4, 22, 1)
    runner.clock = lambda: stamp(4, 22, 1)
    assert runner.tick() == 1
    assert statuses(store) == ["failed", "succeeded"]


def test_followup_respects_revoked_approval(store):
    store.set_company(Company(id="X", ticker="X", download=True))

    class Revoking:
        calls = 0

        def run(self, job):
            Revoking.calls += 1
            if Revoking.calls == 1:
                store.set_company(Company(id="X", ticker="X"))
                store.enqueue([request("documents", key="X")])
            return Result()

    store.enqueue([request("documents", key="X")])
    runner = runner_for(store, Revoking())
    assert runner.tick() == 1
    assert statuses(store) == ["succeeded", "blocked"]
    assert store.status("documents", "X").error == "missing_approval"


def test_followup_respects_mass_intake_gate(store):
    config = JobsConfig(max_unapproved_companies=1)
    store.enqueue([request(key="X")], config=config)
    store.claim(stamp(), config)
    with pytest.raises(MassIntakeError):
        store.enqueue([request(key="X"), request(key="Y")], config=config)
    assert statuses(store) == ["running"]


def test_followup_valuation_price_driven_stays_daily_limited(store):
    store.enqueue([request("valuation_price_driven")])
    handler = Reenqueue(store, [request("valuation_price_driven")])
    runner = runner_for(store, handler)
    assert runner.tick() == 1
    jobs = store.jobs()
    assert [j.status for j in jobs] == ["succeeded", "queued"]
    assert jobs[1].error == "daily_limit"
    assert jobs[1].next_run == stamp(7, 21, 5)
    runner.clock = lambda: stamp(7, 21, 5)
    assert runner.tick() == 1


def test_followup_data_change_during_price_driven_run_is_not_lost(store):
    store.enqueue([request("valuation_price_driven")])
    handler = Reenqueue(store, [request("valuation_price_driven", trigger="data_change")])
    runner = runner_for(store, handler)
    assert runner.tick() == 2
    assert [c.trigger for c in handler.calls] == ["schedule", "data_change"]


def test_restart_with_running_job_and_followup_leaves_one_open_job(tmp_path):
    path = tmp_path / "restart.duckdb"
    with WriterService(path) as writer:
        store = JobStore(writer)
        store.enqueue([request()])
        store.claim(stamp(), JobsConfig())
        store.enqueue([request(priority=5, next_run=stamp(6))])
    with WriterService(path) as writer:
        store = JobStore(writer)
        calls = []

        class Fake:
            def run(self, job):
                calls.append(job)
                return Result()

        runner = runner_for(store, Fake(), now=stamp(4, 23))
        jobs = store.jobs()
        assert [j.status for j in jobs] == ["failed", "queued"]
        assert jobs[0].error == "interrupted"
        # Interrupted work is due now; follow-up keeps its higher priority.
        assert (jobs[1].priority, jobs[1].next_run) == (5, stamp(4, 23))
        assert runner.tick() == 1
        assert runner.tick() == 0
        assert len(calls) == 1
        assert store.status("prices", "MSFT").last_success == stamp(4, 23)


def test_mass_intake_approval_and_revocation_are_explicit(store):
    config = JobsConfig(max_unapproved_companies=1)
    assert store.mass_intake().approved is False
    assert store.mass_intake().changed_at is None
    store.enqueue([request(key="X")], config=config)
    with pytest.raises(MassIntakeError):
        store.enqueue([request(key="Y")], config=config)
    store.approve_mass_intake(stamp(4, 10))
    status = store.mass_intake()
    assert (status.approved, status.changed_at) == (True, stamp(4, 10))
    store.enqueue([request(key="Y")], config=config)
    store.revoke_mass_intake(stamp(5, 11))
    status = store.mass_intake()
    assert (status.approved, status.changed_at) == (False, stamp(5, 11))
    with pytest.raises(MassIntakeError):
        store.enqueue([request(key="Z")], config=config)
    with pytest.raises(MassIntakeError):
        store.schedule(request(key="Z"), config=config)
    assert len(store.jobs()) == 2


def test_enqueue_no_longer_grants_mass_intake_as_side_effect(store):
    with pytest.raises(TypeError):
        store.enqueue([request()], mass_approved=True)
    with pytest.raises(TypeError):
        store.schedule(request(), mass_approved=True)
    assert store.mass_intake().approved is False


def test_mass_intake_approval_persists_across_restart(tmp_path):
    path = tmp_path / "mass.duckdb"
    with WriterService(path) as writer:
        JobStore(writer).approve_mass_intake(stamp(4, 10))
    with WriterService(path) as writer:
        status = JobStore(writer).mass_intake()
        assert (status.approved, status.changed_at) == (True, stamp(4, 10))


def test_mass_intake_time_must_be_timezone_aware(store):
    with pytest.raises(ValueError):
        store.approve_mass_intake(datetime(2026, 12, 4, 10))


def test_job_columns_are_queryable_in_sql(store):
    store.enqueue([request(), request("sec_submissions", key="AAPL")])
    store.claim(stamp(), JobsConfig())
    with store.writer._cursor() as db:
        rows = db.execute("SELECT kind, job_key, status FROM job_record ORDER BY rowid").fetchall()
        indexes = {
            row[0]
            for row in db.execute(
                "SELECT index_name FROM duckdb_indexes() WHERE table_name = 'job_record'"
            ).fetchall()
        }
    assert rows == [("prices", "MSFT", "running"), ("sec_submissions", "AAPL", "queued")]
    assert indexes


def _apply(path, names, directory):
    directory.mkdir(exist_ok=True)
    for name in names:
        (directory / name).write_bytes((MIGRATIONS / name).read_bytes())
    with WriterService(path, migrations_dir=directory):
        pass


def test_migration_0004_checksum_and_backfill_of_existing_jobs(tmp_path):
    path = tmp_path / "upgrade.duckdb"
    copied = tmp_path / "migrations"
    _apply(path, ("0001_contracts.sql", "0002_price_observations.sql", "0003_jobs.sql"), copied)
    with WriterService(path, migrations_dir=copied) as writer:
        # Write 0003-era rows directly (id, payload only) as M2.7 did.
        def legacy(db):
            for job_id, kind, key, status in (
                ("a", "prices", "MSFT", "succeeded"),
                ("b", "prices", "MSFT", "queued"),
                ("c", "documents", "AAPL", "blocked"),
            ):
                payload = json.dumps(
                    {
                        "version": "1.0",
                        "kind": kind,
                        "key": key,
                        "company_id": key,
                        "provider": "fake",
                        "priority": 0,
                        "next_run": "2026-12-04T22:00:00Z",
                        "trigger": "schedule",
                        "id": job_id,
                        "status": status,
                        "attempts": 0,
                        "last_attempt": None,
                        "last_success": None,
                        "error": None,
                    }
                )
                db.execute("INSERT INTO job_record VALUES (?, ?)", [job_id, payload])
            db.execute("INSERT INTO job_control VALUES ('mass_intake', true)")

        writer._write(legacy)
    _apply(path, ("0004_job_columns.sql",), copied)
    script = MIGRATIONS / "0004_job_columns.sql"
    with WriterService(path, migrations_dir=copied) as writer:
        with writer._cursor() as db:
            history = db.execute("SELECT version, name, checksum FROM schema_migrations").fetchall()
            rows = db.execute(
                "SELECT id, kind, job_key, status FROM job_record ORDER BY id"
            ).fetchall()
        assert history[3] == (
            4,
            "0004_job_columns.sql",
            hashlib.sha256(script.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        )
        assert rows == [
            ("a", "prices", "MSFT", "succeeded"),
            ("b", "prices", "MSFT", "queued"),
            ("c", "documents", "AAPL", "blocked"),
        ]
        store = JobStore(writer)
        assert store.status("prices", "MSFT").status == "queued"
        assert store.status("documents", "AAPL").status == "blocked"
        # Legacy approval stays effective; its time is unknown.
        assert (store.mass_intake().approved, store.mass_intake().changed_at) == (True, None)
        assert store.enqueue([request()])[0].id == "b"
    (copied / script.name).write_bytes(script.read_bytes() + b"\n-- changed")
    with pytest.raises(MigrationError, match="checksum"):
        WriterService(path, migrations_dir=copied)
