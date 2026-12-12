"""Writer ownership, transaction visibility and versioned SQL migrations."""

import hashlib
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

import duckdb
import pytest

from research.config import Settings
from research.storage import (
    DuckDBRepository,
    MigrationError,
    StorageError,
    WriterBusyError,
    WriterService,
)

from .conftest import STAMP, make_fact


def test_fresh_migration_and_reopen_idempotence(tmp_path):
    path = tmp_path / "db.duckdb"
    for _ in range(2):
        with WriterService(path):
            pass
        with duckdb.connect(str(path), read_only=True) as db:
            db.execute("SET TimeZone = 'UTC'")
            rows = db.execute(
                "SELECT version, name, checksum, applied_at FROM schema_migrations"
            ).fetchall()
            assert len(rows) == 10
            assert rows[0][0] == 1
            assert rows[0][1].startswith("0001_")
            assert rows[1][0] == 2
            assert rows[1][1].startswith("0002_")
            assert rows[2][0:2] == (3, "0003_jobs.sql")
            assert rows[3][0:2] == (4, "0004_job_columns.sql")
            assert rows[4][0:2] == (5, "0005_issuer_identity.sql")
            assert rows[5][0:2] == (6, "0006_ir_registry.sql")
            assert rows[6][0:2] == (7, "0007_company_link_events.sql")
            assert rows[7][0:2] == (8, "0008_share_classes.sql")
            assert rows[8][0:2] == (9, "0009_identity_recorded_at.sql")
            assert rows[9][0:2] == (10, "0010_company_security_recorded_at.sql")
            assert len(rows[0][2]) == 64
            assert rows[0][3].utcoffset().total_seconds() == 0
            tables = {row[0] for row in db.execute("SHOW TABLES").fetchall()}
            assert {
                "company",
                "security",
                "ticker_assignment",
                "company_link",
                "source_snapshot",
                "filing",
                "financial_fact",
                "price_bar",
                "corporate_action",
            } <= tables
        if _ == 0:
            original = rows
        else:
            assert rows == original


def test_changed_checksum_and_newer_database_rejected(tmp_path):
    directory = tmp_path / "migrations"
    directory.mkdir()
    first = directory / "0001_test.sql"
    first.write_text("CREATE TABLE original (id INTEGER PRIMARY KEY);", encoding="utf-8")
    path = tmp_path / "db.duckdb"
    with WriterService(path, migrations_dir=directory):
        pass
    first.write_text("CREATE TABLE changed (id INTEGER);", encoding="utf-8")
    with pytest.raises(MigrationError, match="checksum"):
        WriterService(path, migrations_dir=directory)
    first.write_text("CREATE TABLE original (id INTEGER PRIMARY KEY);", encoding="utf-8")
    second = directory / "0002_next.sql"
    second.write_text("CREATE TABLE next_table (id INTEGER);", encoding="utf-8")
    with WriterService(path, migrations_dir=directory):
        pass
    second.unlink()
    with pytest.raises(MigrationError, match="newer"):
        WriterService(path, migrations_dir=directory)


_LF_SQL = b"CREATE TABLE sample (id INTEGER PRIMARY KEY);\nINSERT INTO sample VALUES (7);\n"
_SQL_LINE_ENDINGS = [
    pytest.param(_LF_SQL, id="lf"),
    pytest.param(_LF_SQL.replace(b"\n", b"\r\n"), id="crlf"),
    pytest.param(_LF_SQL.replace(b"\n", b"\r"), id="cr"),
    pytest.param(_LF_SQL.replace(b";\n", b";\r\n", 1).replace(b"(7);\n", b"(7);\r"), id="mixed"),
]


@pytest.mark.parametrize("sql", _SQL_LINE_ENDINGS)
def test_migration_checksum_is_independent_of_line_endings(tmp_path, sql):
    directory = tmp_path / "migrations"
    directory.mkdir()
    (directory / "0001_sample.sql").write_bytes(sql)
    path = tmp_path / "db.duckdb"
    with WriterService(path, migrations_dir=directory):
        pass
    with duckdb.connect(str(path), read_only=True) as db:
        assert db.execute("SELECT checksum FROM schema_migrations").fetchall() == [
            (hashlib.sha256(_LF_SQL).hexdigest(),)
        ]
        assert db.execute("SELECT id FROM sample").fetchall() == [(7,)]


@pytest.mark.parametrize("sql", _SQL_LINE_ENDINGS[1:])
def test_lf_history_reopens_after_line_ending_change_but_detects_content_change(tmp_path, sql):
    directory = tmp_path / "migrations"
    directory.mkdir()
    script = directory / "0001_sample.sql"
    script.write_bytes(_LF_SQL)
    path = tmp_path / "db.duckdb"
    with WriterService(path, migrations_dir=directory):
        pass
    with duckdb.connect(str(path), read_only=True) as db:
        original = db.execute("SELECT * FROM schema_migrations").fetchall()
        assert original[0][2] == hashlib.sha256(_LF_SQL).hexdigest()
    script.write_bytes(sql)
    with WriterService(path, migrations_dir=directory):
        pass
    with duckdb.connect(str(path), read_only=True) as db:
        assert db.execute("SELECT * FROM schema_migrations").fetchall() == original
        assert db.execute("SELECT id FROM sample").fetchall() == [(7,)]
    script.write_bytes(sql.replace(b"VALUES (7)", b"VALUES (8)"))
    with pytest.raises(MigrationError, match="checksum"):
        WriterService(path, migrations_dir=directory)
    with duckdb.connect(str(path), read_only=True) as db:
        assert db.execute("SELECT * FROM schema_migrations").fetchall() == original
        assert db.execute("SELECT id FROM sample").fetchall() == [(7,)]


def test_failed_migration_rolls_back_ddl_and_tracking(tmp_path):
    directory = tmp_path / "migrations"
    directory.mkdir()
    (directory / "0001_invalid.sql").write_text(
        "CREATE TABLE partial (id INTEGER); INSERT INTO absent VALUES (1);", encoding="utf-8"
    )
    path = tmp_path / "db.duckdb"
    with pytest.raises(MigrationError):
        WriterService(path, migrations_dir=directory)
    with duckdb.connect(str(path), read_only=True) as db:
        assert db.execute("SHOW TABLES").fetchall() == []
    (directory / "0001_invalid.sql").write_text("CREATE TABLE complete (id INTEGER);", "utf-8")
    with WriterService(path, migrations_dir=directory):
        pass


def test_second_writer_process_and_path_alias_rejected_then_release(tmp_path):
    path = tmp_path / "db.duckdb"
    with WriterService(path):
        with pytest.raises(WriterBusyError):
            WriterService(path.parent / "." / path.name)
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                """
import sys
from research.storage import WriterService, WriterBusyError
try:
    with WriterService(sys.argv[1]):
        sys.exit(7)
except WriterBusyError:
    print('writer busy')
""",
                str(path),
            ],
            env=dict(os.environ, PYTHONPATH=str(Path("src").resolve())),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == "writer busy"
    with WriterService(path):
        pass


def test_concurrent_batches_are_serialized(tmp_path):
    with WriterService(tmp_path / "db.duckdb") as writer:
        repo = DuckDBRepository(writer)
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(
                pool.map(
                    lambda i: repo.write_batch(
                        [make_fact(concept=f"concept-{i}", value=str(j)) for j in range(3)]
                    ),
                    range(12),
                )
            )
        assert len(repo.facts("company")) == 36
        for i in range(12):
            assert (
                str(repo.facts_as_of("company", STAMP, concepts=[f"concept-{i}"])[0].value) == "2"
            )


def test_reader_sees_only_committed_batches(tmp_path):
    entered, finish = Event(), Event()
    with WriterService(tmp_path / "db.duckdb") as writer:
        repo = DuckDBRepository(writer)
        repo.put(make_fact(concept="Committed"))

        def broken_batch():
            yield make_fact(concept="Uncommitted")
            entered.set()
            assert finish.wait(10)
            raise RuntimeError("batch source failed")

        with ThreadPoolExecutor(max_workers=2) as pool:
            pending = pool.submit(repo.write_batch, broken_batch())
            try:
                assert entered.wait(10)
                reading = pool.submit(repo.facts, "company")
                assert reading.result(timeout=5) == (make_fact(concept="Committed"),)
            finally:
                finish.set()
            with pytest.raises(StorageError):
                pending.result(timeout=10)
        assert repo.facts("company") == (make_fact(concept="Committed"),)


def test_settings_paths_and_closed_writer(tmp_path):
    settings = Settings(data_dir=tmp_path / "data", _env_file=None)
    writer = WriterService(settings=settings)
    assert writer.path == (settings.data_dir / "db/research.duckdb").resolve()
    repo = DuckDBRepository(writer)
    writer.close()
    writer.close()
    with pytest.raises(StorageError, match="closed"):
        repo.put(make_fact())
    with pytest.raises(StorageError, match="closed"):
        repo.companies()
