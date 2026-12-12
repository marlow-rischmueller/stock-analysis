"""M2.14b3: upgrade, write contract and independently computed visibility."""

import random
from datetime import UTC, datetime, timedelta, timezone
from shutil import copyfile

import duckdb
import pytest

from research.domain import Company, Security
from research.storage import DuckDBRepository, StorageError, WriterService

from .test_identity_recorded_storage import MIGRATIONS

STAMP = datetime(2026, 8, 1, 12, tzinfo=UTC)
SECOND = timedelta(seconds=1)
PINNED_0010 = "dee2c143ea8438584a085527d0f2d3a4504e4f10488489e8323dbd0ce3bfc3b5"


def _company(n):
    return Company(id=f"c-{n}", name=f"Company {n}", cik=str(n + 1), reporting_currency="USD")


def _security(n, company):
    return Security(
        id=f"s-{n}", company_id=company.id, share_class="common", trading_currency="USD"
    )


def test_migration_0010_preserves_0009_rows_and_history(tmp_path):
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    for script in sorted(MIGRATIONS.glob("*.sql"))[:9]:
        copyfile(script, migrations / script.name)
    path = tmp_path / "legacy.duckdb"
    with WriterService(path, migrations_dir=migrations):
        pass
    with duckdb.connect(str(path)) as db:
        db.execute(
            "INSERT INTO company (id, name, cik, reporting_currency, lei, sector) "
            "VALUES ('c-0', 'Company 0', '0000000001', 'USD', NULL, 'Tech')"
        )
        db.execute(
            "INSERT INTO security (id, company_id, share_class, trading_currency, isin, mic) "
            "VALUES ('s-0', 'c-0', 'common', 'USD', NULL, 'XNYS')"
        )
        tables = ("company", "security", "schema_migrations")
        before = {table: db.execute(f"SELECT * FROM {table}").fetchall() for table in tables}
        assert [row[0] for row in before["schema_migrations"]] == list(range(1, 10))
    with WriterService(path) as writer:
        repo = DuckDBRepository(writer, clock=lambda: STAMP)
        # Idempotent repeats preserve the unknown capture time of old rows.
        repo.write_batch([repo.companies()[0], repo.securities("c-0")[0]])
    with duckdb.connect(str(path), read_only=True) as db:
        for table in ("company", "security"):
            assert db.execute(f"SELECT * FROM {table}").fetchall() == [
                (*row, None) for row in before[table]
            ]
            assert db.execute(f"SELECT typeof(recorded_at) FROM {table}").fetchone() == (
                "TIMESTAMP WITH TIME ZONE",
            )
        rows = db.execute("SELECT * FROM schema_migrations ORDER BY version").fetchall()
        assert rows[:9] == before["schema_migrations"]
        assert len(rows) == 10
        assert rows[9][:3] == (10, "0010_company_security_recorded_at.sql", PINNED_0010)


@pytest.mark.parametrize("model_type", [Company, Security])
@pytest.mark.parametrize("method", ["put", "write_batch"])
def test_capture_time_and_immutable_repeats(tmp_path, model_type, method):
    company = _company(0)
    security = _security(0, company)
    model = company if model_type is Company else security
    changes = {"name": "Later name"} if model_type is Company else {"share_class": "preferred"}
    table = "company" if model_type is Company else "security"
    stamps = iter([STAMP.astimezone(timezone(timedelta(hours=-5))), STAMP + SECOND, STAMP + SECOND])
    with WriterService(tmp_path / "write.duckdb") as writer:
        repo = DuckDBRepository(writer, clock=lambda: next(stamps))
        write = repo.put if method == "put" else lambda item: repo.write_batch([item])
        write(model)
        write(model)
        with pytest.raises(StorageError, match="transaction rolled back"):
            write(model.model_copy(update=changes))
        with writer._cursor() as db:
            assert db.execute(f"SELECT recorded_at FROM {table}").fetchall() == [(STAMP,)]
        if model_type is Company:
            assert repo.companies(as_of=STAMP) == (model,)
        else:
            assert repo.securities(company.id, as_of=STAMP) == (model,)


def test_batch_uses_one_instant_and_rolls_back_on_conflict(tmp_path):
    company = _company(0)
    security = _security(0, company)
    other = _company(1)
    stamps = iter([STAMP, STAMP + SECOND])
    with WriterService(tmp_path / "batch.duckdb") as writer:
        repo = DuckDBRepository(writer, clock=lambda: next(stamps))
        repo.write_batch([company, security])
        with pytest.raises(StorageError, match="transaction rolled back"):
            repo.write_batch([other, company.model_copy(update={"name": "Later name"})])
        assert repo.companies(as_of=STAMP) == (company,)
        assert repo.securities(company.id, as_of=STAMP) == (security,)
        assert repo.companies() == (company,)


def test_naive_write_clock_rolls_back_master_data(tmp_path):
    company = _company(0)
    with WriterService(tmp_path / "naive.duckdb") as writer:
        repo = DuckDBRepository(writer, clock=lambda: STAMP.replace(tzinfo=None))
        with pytest.raises(StorageError, match="transaction rolled back"):
            repo.write_batch([company, _security(0, company)])
        assert repo.companies() == ()
        assert repo.securities(company.id) == ()


def test_random_write_sequences_against_capture_time_oracle(tmp_path):
    rng = random.Random(21403)
    companies = [_company(i) for i in range(12)]
    securities = [_security(i, rng.choice(companies)) for i in range(30)]
    candidates = [*companies, *securities]
    captured = {}
    with WriterService(tmp_path / "oracle.duckdb") as writer:
        now = STAMP
        repo = DuckDBRepository(writer, clock=lambda: now)
        for _ in range(80):
            now += timedelta(seconds=rng.randrange(1, 20))
            batch = rng.choices(candidates, k=rng.randrange(1, 6))
            repo.write_batch(batch)
            for model in batch:
                captured.setdefault(model, now)
        moments = [STAMP, now, *captured.values()]
        moments.extend(STAMP + timedelta(seconds=rng.randrange(900)) for _ in range(40))
        assert len(moments) * (1 + len(companies)) >= 500
        for cutoff in moments:
            expected = [model for model, stamp in captured.items() if stamp <= cutoff]
            assert repo.companies(as_of=cutoff) == tuple(
                model for model in expected if isinstance(model, Company)
            )
            for company in companies:
                assert repo.securities(company.id, as_of=cutoff) == tuple(
                    model
                    for model in expected
                    if isinstance(model, Security) and model.company_id == company.id
                )
