"""M2.14b2c Persistenz von CompanyLink.kind/effective_on, Migration 0007 (synthetisch)."""

import hashlib
from datetime import date
from pathlib import Path

import duckdb
import pytest

from research.domain import CompanyLink
from research.storage import DuckDBRepository, StorageError, WriterService

MIGRATIONS = Path(__file__).resolve().parents[3] / "src/research/storage/migrations"
# LF-normalisierte Prüfsummen vor M2.14b2c; 0001–0006 bleiben unverändert.
PINNED = {
    "0001_contracts.sql": "bacb0e0951730b5f58435765615616be0c7ebde8da0a7bd5cee7a9eb356f059b",
    "0002_price_observations.sql": (
        "10aaa750d03f8ee55dd9ef4b8b59c84be99f74680c3ad79c11b59ef5f5e33987"
    ),
    "0003_jobs.sql": "dd0ffe74c7e175af3aedf8eda4450d11c89ceaf2b84032c14b7e9f677a96e787",
    "0004_job_columns.sql": "4170e11936f7ee92252a17efb2e254a319329a5c55553bf125f8148f53845c7c",
    "0005_issuer_identity.sql": (
        "274946f7a87f9b7ac086f892edd52e466f4f93451ac50cde04068285384eda9e"
    ),
    "0006_ir_registry.sql": "ceaa9ad4a8368e69014c770441455d1943eeec0e8a30d2e170613edb75e08192",
}
KNOWN = CompanyLink(
    predecessor_id="a",
    successor_id="s",
    reason="Form 10, Ausschüttung",
    origin="official_filing",
    kind="spin_off",
    effective_on=date(2026, 7, 1),
)
UNKNOWN = CompanyLink(
    predecessor_id="a", successor_id="b", reason="Übergang", origin="manual_confirmed"
)


def _checksum(path: Path) -> str:
    content = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return hashlib.sha256(content).hexdigest()


def test_migration_0007_recorded_and_earlier_unchanged(tmp_path):
    for name, checksum in PINNED.items():
        assert _checksum(MIGRATIONS / name) == checksum
    path = tmp_path / "db.duckdb"
    with WriterService(path):
        pass
    with duckdb.connect(str(path), read_only=True) as db:
        rows = db.execute("SELECT version, name, checksum FROM schema_migrations").fetchall()
        columns = {row[0]: row[1] for row in db.execute("DESCRIBE company_link").fetchall()}
    assert [row[0] for row in rows] == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    assert rows[6][1] == "0007_company_link_events.sql"
    assert rows[6][2] == _checksum(MIGRATIONS / "0007_company_link_events.sql")
    assert {row[1]: row[2] for row in rows[:6]} == PINNED
    assert columns["kind"] == "VARCHAR"
    assert columns["effective_on"] == "DATE"


def test_round_trip_with_and_without_event_fields(repository):
    repository.write_batch([KNOWN, UNKNOWN])
    repository.put(KNOWN)  # identische Wiederholung ist idempotent
    assert repository.company_links("a") == (KNOWN, UNKNOWN)
    assert repository.company_links("s") == (KNOWN,)
    assert repository.company_links("b")[0].kind is None
    assert repository.company_links("b")[0].effective_on is None


def test_kind_change_on_existing_pair_is_conflict(repository):
    repository.put(UNKNOWN)
    with pytest.raises(StorageError):
        repository.put(UNKNOWN.model_copy(update={"kind": "reorganization"}))
    with pytest.raises(StorageError):
        repository.put(UNKNOWN.model_copy(update={"effective_on": date(2026, 7, 1)}))
    assert repository.company_links("b") == (UNKNOWN,)


def test_legacy_row_survives_upgrade_as_unknown(tmp_path):
    copied = tmp_path / "migrations"
    copied.mkdir()
    for name in PINNED:
        (copied / name).write_bytes((MIGRATIONS / name).read_bytes())
    path = tmp_path / "legacy.duckdb"
    with WriterService(path, migrations_dir=copied) as writer:
        with writer._cursor() as db:
            db.execute(
                "INSERT INTO company_link (predecessor_id, successor_id, reason, origin) "
                "VALUES ('old', 'new', 'Holding', 'official_filing'), "
                "('x', 'new', 'Fusion', 'manual_confirmed')"
            )
    with WriterService(path) as writer:
        links = DuckDBRepository(writer).company_links("new")
        DuckDBRepository(writer).put(KNOWN)
    assert links == (
        CompanyLink(
            predecessor_id="old", successor_id="new", reason="Holding", origin="official_filing"
        ),
        CompanyLink(
            predecessor_id="x", successor_id="new", reason="Fusion", origin="manual_confirmed"
        ),
    )
    with duckdb.connect(str(path), read_only=True) as db:
        seqs = db.execute("SELECT seq FROM company_link ORDER BY seq").fetchall()
    assert len(seqs) == 3 and seqs[0][0] < seqs[1][0] < seqs[2][0]


def test_database_rejects_invalid_kind_and_self_link(tmp_path):
    with WriterService(tmp_path / "db.duckdb") as writer:
        for values in (
            "('a', 'b', 'r', 'official_filing', 'Merger', NULL)",
            "('a', 'a', 'r', 'official_filing', NULL, NULL)",
            "('a', 'b', 'r', 'guessed', NULL, NULL)",
        ):
            with pytest.raises(duckdb.ConstraintException):
                with writer._cursor() as db:
                    db.execute(
                        "INSERT INTO company_link (predecessor_id, successor_id, reason, origin, "
                        f"kind, effective_on) VALUES {values}"
                    )
        with writer._cursor() as db:
            db.execute(
                "INSERT INTO company_link (predecessor_id, successor_id, reason, origin, kind, "
                "effective_on) VALUES ('a', 'b', 'r', 'official_filing', 'split_up', DATE "
                "'2026-07-01')"
            )
            with pytest.raises(duckdb.ConstraintException):
                db.execute(
                    "INSERT INTO company_link (predecessor_id, successor_id, reason, origin) "
                    "VALUES ('a', 'b', 'r', 'official_filing')"
                )
