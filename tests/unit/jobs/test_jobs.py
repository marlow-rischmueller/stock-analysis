"""Hand specified offline job scenarios; handlers never access providers."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event

import pytest
from pydantic import ValidationError

from research.jobs import (
    JOBS_VERSION,
    Company,
    ErrorClass,
    JobRequest,
    JobsConfig,
    JobStore,
    JobType,
    MassIntakeError,
    Result,
    Scheduler,
    next_market_close,
)
from research.storage import MigrationError, StorageError, WriterService


def stamp(day=4, hour=22, minute=0):
    return datetime(2026, 12, day, hour, minute, tzinfo=UTC)


def request(kind="prices", key="MSFT", **changes):
    return JobRequest.model_validate(
        dict(
            kind=kind,
            key=key,
            company_id=key,
            provider="fake",
            next_run=stamp(),
        )
        | changes
    )


@pytest.fixture
def store(tmp_path):
    with WriterService(tmp_path / "jobs.duckdb") as writer:
        yield JobStore(writer)


class Fake:
    def __init__(self, *results):
        self.results = list(results)
        self.calls = []

    def run(self, job):
        self.calls.append(job)
        return self.results.pop(0) if self.results else Result()


def scheduler(store, fake, now=None, config=None):
    now = now or stamp()
    runner = Scheduler(
        store, {kind: fake for kind in JobType}, clock=lambda: now, config=config or JobsConfig()
    )
    runner.start()
    return runner


def test_frozen_contract_and_no_free_text_errors():
    job = request()
    assert JOBS_VERSION == job.version == "1.0"
    with pytest.raises(ValidationError):
        job.priority = 99
    with pytest.raises(ValidationError):
        Result(error="https://secret.invalid/header")
    with pytest.raises(ValidationError):
        request(next_run=datetime(2026, 12, 4))


def test_dedup_merges_priority_and_earliest_time(store):
    first = store.enqueue([request(priority=1, next_run=stamp(5))])[0]
    second = store.enqueue([request(priority=9, next_run=stamp())])[0]
    assert first.id == second.id
    assert (second.priority, second.next_run, second.attempts) == (9, stamp(), 0)
    assert len(store.jobs()) == 1
    assert store.status("prices", "MSFT").last_success is None


def test_catch_up_three_days_is_one_job_and_advances_schedule(store):
    store.schedule(request("sec_submissions", next_run=stamp(1)), interval=timedelta(hours=1))
    fake = Fake()
    runner = scheduler(store, fake)
    assert runner.tick() == 1
    assert len(fake.calls) == 1
    assert fake.calls[0].trigger == "catch_up"
    assert store.status("sec_submissions", "MSFT").next_run == stamp(4, 23)
    assert runner.tick() == 0
    assert len(store.jobs()) == 1


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (stamp(4, 20), stamp(4, 21, 5)),
        (stamp(4, 22), stamp(7, 21, 5)),
        (stamp(5), stamp(7, 21, 5)),
        (datetime(2026, 7, 10, 22, tzinfo=UTC), datetime(2026, 7, 13, 20, 5, tzinfo=UTC)),
    ],
)
def test_market_timezone_dst_and_weekends(now, expected):
    assert next_market_close(now) == expected


def test_market_holidays_configurable():
    assert next_market_close(stamp(4, 22), holidays=frozenset({stamp(7).date()})) == stamp(8, 21, 5)


def test_retry_limit_and_exact_backoff(store):
    store.enqueue([request()])
    fake = Fake(*[Result(error=ErrorClass.TRANSIENT)] * 3)
    config = JobsConfig(max_attempts=3, backoff_seconds=60)
    runner = scheduler(store, fake, config=config)
    assert runner.tick() == 1
    assert store.jobs()[0].next_run == stamp(4, 22, 1)
    assert runner.tick() == 0
    runner.clock = lambda: stamp(4, 22, 1)
    assert runner.tick() == 1
    assert store.jobs()[0].next_run == stamp(4, 22, 3)
    runner.clock = lambda: stamp(4, 22, 3)
    assert runner.tick() == 1
    job = store.jobs()[0]
    assert (job.status, job.attempts, job.error) == ("failed", 3, "transient")
    assert job.last_attempt == stamp(4, 22, 3)
    assert job.last_success is None


def test_forbidden_opens_persistent_circuit_and_blocks_provider(store):
    store.enqueue([request(priority=9), request(key="AAPL")])
    fake = Fake(Result(error=ErrorClass.FORBIDDEN))
    runner = scheduler(store, fake)
    assert runner.tick() == 1
    assert [job.status for job in store.jobs()] == ["failed", "blocked"]
    assert store.status("prices", "AAPL").error == "provider_circuit"
    store.reset_circuit("fake")
    assert runner.tick() == 1
    assert len(fake.calls) == 2


def test_contract_error_is_permanent_without_circuit(store):
    store.enqueue([request()])
    runner = scheduler(store, Fake(Result(error=ErrorClass.CONTRACT)))
    assert runner.tick() == 1
    assert store.jobs()[0].status == "failed"
    assert runner.tick() == 0


def test_unexpected_exception_text_never_persisted(store):
    class Broken:
        def run(self, job):
            raise RuntimeError("https://secret.invalid Authorization=private")

    store.enqueue([request()])
    runner = scheduler(store, Broken())
    assert runner.tick() == 1
    assert store.jobs()[0].error == "unexpected"
    assert "secret.invalid" not in store.jobs()[0].model_dump_json()


def test_restart_recovers_running_and_preserves_attempt(tmp_path):
    path = tmp_path / "restart.duckdb"
    with WriterService(path) as writer:
        store = JobStore(writer)
        store.enqueue([request()])
        assert store.claim(stamp(), JobsConfig()).attempts == 1
    with WriterService(path) as writer:
        store = JobStore(writer)
        fake = Fake()
        runner = scheduler(store, fake)
        assert store.jobs()[0].status == "queued"
        assert store.jobs()[0].attempts == 1
        assert runner.tick() == 1
        assert fake.calls[0].attempts == 2
        assert store.status("prices", "MSFT").last_success == stamp()


@pytest.mark.parametrize(
    "kind,company,allowed",
    [
        ("documents", Company(id="MSFT", ticker="MSFT"), True),
        ("ai_analysis", Company(id="X", ticker="X", watchlist=True), False),
        ("documents", Company(id="X", ticker="X", download=True), True),
        ("ai_analysis", Company(id="X", ticker="X", download=True), False),
        ("ai_analysis", Company(id="X", ticker="X", ai=True), True),
        ("documents", Company(id="X", ticker="X", ai=True), False),
        ("prices", Company(id="X", ticker="X"), True),
        ("sec_companyfacts", Company(id="X", ticker="X"), True),
    ],
)
def test_e09_per_action_testlist_manual_and_watchlist(store, kind, company, allowed):
    store.set_company(company)
    store.enqueue([request(kind, key=company.id)])
    fake = Fake()
    runner = scheduler(store, fake)
    assert runner.tick() == int(allowed)
    if not allowed:
        assert store.jobs()[0].status == "blocked"
        assert store.jobs()[0].reason == "Freigabe fehlt"


def test_grant_releases_blocked_and_revocation_checked_before_claim(store):
    store.set_company(Company(id="X", ticker="X"))
    store.enqueue([request("documents", key="X")])
    runner = scheduler(store, Fake())
    assert runner.tick() == 0
    store.set_company(Company(id="X", ticker="X", download=True))
    assert runner.tick() == 1
    store.enqueue([request("documents", key="X")])
    store.set_company(Company(id="X", ticker="X"))
    assert runner.tick() == 0


def test_mass_intake_atomic_across_batches(store):
    config = JobsConfig(max_unapproved_companies=2)
    store.enqueue([request(key="X"), request(key="Y")], config=config)
    with pytest.raises(MassIntakeError):
        store.enqueue([request(key="Z"), request(key="Q")], config=config)
    assert len(store.jobs()) == 2
    store.approve_mass_intake(stamp())
    store.enqueue([request(key="Z")], config=config)
    assert len(store.jobs()) == 3


def test_schedules_cannot_bypass_mass_gate_and_approval_persists(store):
    config = JobsConfig(max_unapproved_companies=1)
    store.schedule(request(key="X"), config=config)
    with pytest.raises(MassIntakeError):
        store.schedule(request(key="Y"), config=config)
    store.approve_mass_intake(stamp())
    store.enqueue([request(key="Y")], config=config)
    store.enqueue([request(key="Z")], config=config)
    assert len(store.jobs()) == 2


def test_default_price_schedule_normalizes_weekend_to_next_close(store):
    store.schedule(request(next_run=stamp(5)))
    fake = Fake()
    runner = scheduler(store, fake, now=stamp(6))
    assert runner.tick() == 0
    assert store.status("prices", "MSFT").next_run == stamp(7, 21, 5)
    runner.clock = lambda: stamp(7, 21, 5)
    assert runner.tick() == 1
    assert fake.calls[0].trigger == "schedule"


def test_same_priority_uses_fifo_order(store):
    store.enqueue([request(key="MSFT"), request(key="AAPL"), request(key="KO")])
    fake = Fake()
    assert scheduler(store, fake).tick() == 3
    assert [job.key for job in fake.calls] == ["MSFT", "AAPL", "KO"]


def test_stop_start_does_not_recover_in_process_active_handler(store):
    entered, finish = Event(), Event()

    class Waiting:
        def run(self, job):
            entered.set()
            assert finish.wait(10)
            return Result()

    store.enqueue([request()])
    runner = scheduler(store, Waiting())
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(runner.tick, max_jobs=1)
        try:
            assert entered.wait(10)
            runner.stop()
            runner.start()
            assert store.jobs()[0].status == "running"
        finally:
            finish.set()
        assert pending.result(timeout=10) == 1


def test_e11_daily_limit_manual_and_data_change_exempt(store):
    fake = Fake()
    runner = scheduler(store, fake)
    store.enqueue([request("valuation_price_driven")])
    assert runner.tick() == 1
    store.enqueue([request("valuation_price_driven")])
    assert runner.tick() == 0
    store.enqueue([request("valuation_manual", trigger="manual")])
    assert runner.tick() == 1
    store.enqueue([request("valuation_price_driven", trigger="data_change")])
    assert runner.tick() == 1
    assert len(fake.calls) == 3


def test_e11_is_company_scoped_and_persists_across_restart(tmp_path):
    path = tmp_path / "daily.duckdb"
    with WriterService(path) as writer:
        store = JobStore(writer)
        store.enqueue([request("valuation_price_driven", key="class-a", company_id="MSFT")])
        assert scheduler(store, Fake()).tick() == 1
    with WriterService(path) as writer:
        store = JobStore(writer)
        store.enqueue([request("valuation_price_driven", key="class-b", company_id="MSFT")])
        runner = scheduler(store, Fake())
        assert runner.tick() == 0
        runner.clock = lambda: stamp(7)
        assert runner.tick() == 1


def test_provider_limit_during_concurrent_ticks_and_priority(store):
    entered, finish = Event(), Event()

    class Waiting:
        def run(self, job):
            entered.set()
            assert finish.wait(10)
            return Result()

    store.enqueue([request(priority=1), request(key="AAPL", priority=10)])
    runner = scheduler(store, Waiting())
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = pool.submit(runner.tick, max_jobs=1)
        try:
            assert entered.wait(10)
            assert store.status("prices", "AAPL").status == "running"
            assert pool.submit(runner.tick).result(timeout=5) == 0
        finally:
            finish.set()
        assert pending.result(timeout=10) == 1


def test_stopped_scheduler_never_calls_handler(store):
    store.enqueue([request()])
    fake = Fake()
    runner = Scheduler(store, {JobType.PRICES: fake}, clock=stamp)
    assert runner.tick() == 0
    runner.start()
    runner.stop()
    assert runner.tick() == 0
    assert fake.calls == []


def test_failed_batch_rolls_back_jobs(store):
    def broken():
        yield request()
        raise RuntimeError("synthetic failure")

    with pytest.raises((StorageError, RuntimeError)):
        store.enqueue(broken())
    assert store.jobs() == ()


def test_transaction_failure_rolls_back_partial_job_and_mass_approval(store):
    with pytest.raises(StorageError, match="rolled back"):
        store.enqueue([request(), request(provider="other")])
    assert store.jobs() == ()
    assert store.mass_intake().approved is False
    with pytest.raises(MassIntakeError):
        store.enqueue([request(key="X")], config=JobsConfig(max_unapproved_companies=0))


def test_approval_status_is_visible_and_testlist_configurable(store):
    store.set_company(Company(id="company", ticker="MSFT", watchlist=True))
    approval = store.approvals("company")
    assert approval.test_listed is True
    assert (approval.download_allowed, approval.ai_allowed) == (True, True)
    approval = store.approvals("company", config=JobsConfig(test_tickers=frozenset()))
    assert (approval.test_listed, approval.download_allowed, approval.ai_allowed) == (
        False,
        False,
        False,
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"provider_limits": (("fake", 0),)},
        {"provider_limits": (("fake", -1),)},
        {"market_close": "16:05:00+02:00"},
    ],
)
def test_invalid_config_rejected(changes):
    with pytest.raises(ValidationError):
        JobsConfig(**changes)


def test_exhausted_running_attempt_is_not_replayed(store):
    store.enqueue([request()])
    store.claim(stamp(), JobsConfig(max_attempts=1))
    runner = scheduler(store, Fake(), config=JobsConfig(max_attempts=1))
    assert runner.tick() == 0
    assert (store.jobs()[0].status, store.jobs()[0].attempts) == ("failed", 1)


def test_configured_provider_limit_and_other_provider_can_run(store):
    store.enqueue(
        [request(), request(key="AAPL"), request(key="KO"), request(key="F", provider="second")]
    )
    config = JobsConfig(provider_limits=(("fake", 2),))
    assert store.claim(stamp(), config).key == "MSFT"
    assert store.claim(stamp(), config).key == "AAPL"
    assert store.claim(stamp(), config).key == "F"
    assert store.claim(stamp(), config) is None


def test_retry_cap_and_status_keeps_previous_success(store):
    store.enqueue([request()])
    fake = Fake(Result(), Result(error=ErrorClass.TRANSIENT))
    runner = scheduler(store, fake, config=JobsConfig(backoff_seconds=90, max_backoff_seconds=30))
    assert runner.tick() == 1
    store.enqueue([request()])
    assert runner.tick() == 1
    status = store.status("prices", "MSFT")
    assert status.last_success == status.last_attempt == stamp()
    assert status.next_run == stamp() + timedelta(seconds=30)


def test_circuit_survives_reopen(tmp_path):
    path = tmp_path / "circuit.duckdb"
    with WriterService(path) as writer:
        store = JobStore(writer)
        store.enqueue([request()])
        scheduler(store, Fake(Result(error=ErrorClass.FORBIDDEN))).tick()
    with WriterService(path) as writer:
        store = JobStore(writer)
        store.enqueue([request(key="AAPL")])
        assert scheduler(store, Fake()).tick() == 0
        assert store.status("prices", "AAPL").error == "provider_circuit"


def test_new_york_calendar_without_installed_iana_database(monkeypatch):
    from zoneinfo import ZoneInfoNotFoundError

    from research.jobs import calendar

    def missing(name):
        raise ZoneInfoNotFoundError(name)

    monkeypatch.setattr(calendar, "ZoneInfo", missing)
    assert next_market_close(stamp(4, 20)) == stamp(4, 21, 5)
    before_dst = datetime(2026, 3, 6, 23, tzinfo=UTC)
    assert next_market_close(before_dst) == datetime(2026, 3, 9, 20, 5, tzinfo=UTC)
    before_standard = datetime(2026, 10, 30, 23, tzinfo=UTC)
    assert next_market_close(before_standard) == datetime(2026, 11, 2, 21, 5, tzinfo=UTC)


def test_cancelled_job_does_not_run_and_new_enqueue_is_possible(store):
    job = store.enqueue([request()])[0]
    store.cancel(job.id)
    runner = scheduler(store, Fake())
    assert runner.tick() == 0
    assert store.jobs()[0].status == "cancelled"
    assert store.enqueue([request()])[0].id != job.id
    assert runner.tick() == 1


def test_e11_trading_day_uses_new_york_not_utc(store):
    # 00:30 UTC Tuesday is still Monday in New York.
    now = datetime(2026, 12, 8, 0, 30, tzinfo=UTC)
    store.enqueue([request("valuation_price_driven")])
    runner = scheduler(store, Fake(), now=stamp(7))
    assert runner.tick() == 1
    store.enqueue([request("valuation_price_driven")])
    runner.clock = lambda: now
    assert runner.tick() == 0
    runner.clock = lambda: datetime(2026, 12, 8, 21, 5, tzinfo=UTC)
    assert runner.tick() == 1


def test_migration_0003_checksum_upgrade_and_rollback(tmp_path):
    directory = Path("src/research/storage/migrations")
    copied = tmp_path / "migrations"
    copied.mkdir()
    for name in ("0001_contracts.sql", "0002_price_observations.sql"):
        (copied / name).write_bytes((directory / name).read_bytes())
    path = tmp_path / "upgrade.duckdb"
    with WriterService(path, migrations_dir=copied) as writer:
        with writer._cursor() as db:
            old = db.execute("SELECT * FROM schema_migrations ORDER BY version").fetchall()
    script = directory / "0003_jobs.sql"
    (copied / script.name).write_bytes(script.read_bytes() + b"\nINSERT INTO absent VALUES (1);")
    with pytest.raises(MigrationError):
        WriterService(path, migrations_dir=copied)
    (copied / script.name).write_bytes(script.read_bytes())
    with WriterService(path, migrations_dir=copied) as writer:
        with writer._cursor() as db:
            rows = db.execute("SELECT * FROM schema_migrations ORDER BY version").fetchall()
            assert rows[:2] == old
            assert rows[2][0:3] == (
                3,
                "0003_jobs.sql",
                hashlib.sha256(script.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
            )
    (copied / script.name).write_bytes(script.read_bytes() + b"\n-- changed")
    with pytest.raises(MigrationError, match="checksum"):
        WriterService(path, migrations_dir=copied)
