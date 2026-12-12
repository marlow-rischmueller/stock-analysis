"""M2.9 IR-Registry: Persistenz, Statushistorie, Priorisierung, Stichtag (synthetisch)."""

import hashlib
from datetime import UTC, date, datetime
from pathlib import Path

import duckdb
import pytest

from research.ir import (
    IrCoverageStatus,
    IrQueryMode,
    IrRegistry,
    IrRegistryError,
    IrSource,
)
from research.storage import MigrationError, WriterService

from .conftest import seed_companies

T0 = datetime(2026, 1, 5, 9, 0, tzinfo=UTC)
T1 = datetime(2026, 1, 6, 9, 0, tzinfo=UTC)
T2 = datetime(2026, 1, 7, 9, 0, tzinfo=UTC)
DAY = date(2026, 1, 10)
MIGRATIONS = Path(__file__).resolve().parents[3] / "src/research/storage/migrations"
# LF-normalisierte Prüfsummen vor M2.9; 0001–0005 bleiben unverändert.
PINNED = {
    "0001_contracts.sql": "bacb0e0951730b5f58435765615616be0c7ebde8da0a7bd5cee7a9eb356f059b",
    "0002_price_observations.sql": (
        "10aaa750d03f8ee55dd9ef4b8b59c84be99f74680c3ad79c11b59ef5f5e33987"
    ),
    "0003_jobs.sql": "dd0ffe74c7e175af3aedf8eda4450d11c89ceaf2b84032c14b7e9f677a96e787",
    "0004_job_columns.sql": "4170e11936f7ee92252a17efb2e254a319329a5c55553bf125f8148f53845c7c",
}


def source(url, kind, *, company="company-1", **changes):
    return IrSource.model_validate(
        dict(
            company_id=company,
            url=url,
            kind=kind,
            status="unverified",
            origin="manual",
            valid_from=date(2025, 1, 1),
            recorded_at=T0,
        )
        | changes
    )


HOME = source("https://investor.example.com/", "ir_home")
RSS = source("https://investor.example.com/rss", "rss")
SITEMAP = source("https://investor.example.com/sitemap.xml", "sitemap")
INDEX = source("https://investor.example.com/reports", "report_index")
API = source("https://api.example.com/v1/filings", "api")


@pytest.fixture
def registry(tmp_path):
    with WriterService(tmp_path / "ir.duckdb") as writer:
        seed_companies(writer)
        yield IrRegistry(writer)


def _checksum(path: Path) -> str:
    content = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return hashlib.sha256(content).hexdigest()


def _verify_all(registry, *items):
    for item in items:
        registry.update_status(item.company_id, item.url, "verified", at=T1, note="manuell geprüft")


def test_add_and_verify_history_is_kept(registry):
    registry.add(RSS)
    verified = registry.update_status(
        "company-1", "https://INVESTOR.example.com:443/rss", "verified", at=T1, note="geprüft"
    )
    assert verified.status == "verified"
    assert verified.verified_at == T1 and verified.verified_by == "manual"
    assert verified.note == "geprüft" and verified.recorded_at == T1
    broken = registry.update_status("company-1", RSS.url, "broken", at=T2, note="404")
    assert broken.verified_at is None and broken.verified_by is None
    history = registry.history("company-1", RSS.url)
    assert [h.status for h in history] == ["unverified", "verified", "broken"]
    assert history[0] == RSS and history[1] == verified and history[2] == broken
    assert registry.current("company-1") == (broken,)


def test_verification_without_note_rejected_and_nothing_written(registry):
    registry.add(RSS)
    for note in (None, "", "  "):
        with pytest.raises((IrRegistryError, ValueError)):
            registry.update_status("company-1", RSS.url, "verified", at=T1, note=note)
    assert registry.history("company-1", RSS.url) == (RSS,)


def test_unknown_source_and_transition_rules(registry):
    with pytest.raises(IrRegistryError):
        registry.update_status("company-1", RSS.url, "broken", at=T1, note="x")
    registry.add(RSS)
    with pytest.raises(IrRegistryError):
        registry.update_status("company-1", RSS.url, "unverified", at=T1)  # kein Wechsel
    with pytest.raises(IrRegistryError):
        registry.update_status("company-1", RSS.url, "broken", at=datetime(2025, 1, 1, tzinfo=UTC))
    retired = registry.retire("company-1", RSS.url, at=T1, note="eingestellt")
    assert retired.status == "retired"
    with pytest.raises(IrRegistryError):
        registry.update_status("company-1", RSS.url, "verified", at=T2, note="x")


def test_double_active_rejected_readd_after_retire(registry):
    registry.add(RSS)
    with pytest.raises(IrRegistryError):
        registry.add(RSS.model_copy(update={"recorded_at": T1}))
    with pytest.raises(IrRegistryError):  # gleiche URL nach Normalisierung
        registry.add(source("https://Investor.example.com:443/rss#x", "rss", recorded_at=T1))
    with pytest.raises(IrRegistryError):  # neuer Eintrag muss mit unverified/verified starten
        registry.add(SITEMAP.model_copy(update={"status": "retired"}))
    other = source(RSS.url, "rss", company="company-2")
    registry.add(other)  # andere Firma, gleiche URL zulässig
    registry.retire("company-1", RSS.url, at=T1, note="alt")
    again = RSS.model_copy(update={"recorded_at": T2})
    registry.add(again)
    assert [h.status for h in registry.history("company-1", RSS.url)] == [
        "unverified",
        "retired",
        "unverified",
    ]
    assert registry.current("company-1") == (again,)


def test_active_sources_prioritized_verified_only_by_default(registry):
    for item in (HOME, API, INDEX, SITEMAP, RSS):
        registry.add(item)
    assert registry.active_sources("company-1", DAY) == ()
    _verify_all(registry, HOME, API, INDEX, SITEMAP, RSS)
    urls = [s.url for s in registry.active_sources("company-1", DAY)]
    assert urls == [RSS.url, SITEMAP.url, INDEX.url, API.url, HOME.url]
    registry.update_status("company-1", SITEMAP.url, "broken", at=T2, note="404")
    registry.retire("company-1", API.url, at=T2, note="abgeschaltet")
    urls = [s.url for s in registry.active_sources("company-1", DAY)]
    assert urls == [RSS.url, INDEX.url, HOME.url]


def test_active_sources_include_unverified_option(registry):
    registry.add(HOME)
    registry.add(RSS)
    _verify_all(registry, HOME)
    assert [s.url for s in registry.active_sources("company-1", DAY)] == [HOME.url]
    got = registry.active_sources("company-1", DAY, include_unverified=True)
    assert [(s.url, s.status) for s in got] == [(RSS.url, "unverified"), (HOME.url, "verified")]


def test_active_sources_respect_validity_on_day(registry):
    old = source(
        "https://old.example.com/rss", "rss", valid_from=date(2020, 1, 1), valid_to=date(2026, 1, 1)
    )
    new = source("https://new.example.com/rss", "rss", valid_from=date(2026, 1, 1))
    registry.add(old)
    registry.add(new)
    _verify_all(registry, old, new)
    # M2.18b: Erfassung erst 2026-01-05/06; fachliche Gültigkeit davor nur über as_valid_on
    # (Standard as_known_at kennt die Quellen am 2025-12-31 bzw. 2026-01-01 noch nicht).
    valid = IrQueryMode.AS_VALID_ON
    got = registry.active_sources("company-1", date(2025, 12, 31), mode=valid)
    assert [s.url for s in got] == [old.url]
    got = registry.active_sources("company-1", date(2026, 1, 1), mode=valid)
    assert [s.url for s in got] == [new.url]
    assert registry.active_sources("company-1", date(2019, 12, 31), mode=valid) == ()
    assert registry.active_sources("company-1", date(2025, 12, 31)) == ()
    assert [s.url for s in registry.active_sources("company-1", date(2026, 1, 6))] == [new.url]


def test_coverage_states(registry):
    none = registry.coverage("company-x", DAY)
    assert none.status is IrCoverageStatus.NONE and none.source_count == 0
    registry.add(HOME)
    assert registry.coverage("company-1", DAY).status is IrCoverageStatus.UNVERIFIED_ONLY
    registry.update_status("company-1", HOME.url, "broken", at=T1, note="DNS")
    cov = registry.coverage("company-1", DAY)
    assert cov.status is IrCoverageStatus.BROKEN and cov.source_count == 1
    registry.add(RSS)
    assert registry.coverage("company-1", DAY).status is IrCoverageStatus.UNVERIFIED_ONLY
    _verify_all(registry, RSS)
    cov = registry.coverage("company-1", DAY)
    assert cov.status is IrCoverageStatus.VERIFIED and cov.source_count == 2
    registry.retire("company-1", RSS.url, at=T2, note="weg")
    registry.retire("company-1", HOME.url, at=T2, note="weg")
    assert registry.coverage("company-1", DAY).status is IrCoverageStatus.NONE
    assert registry.coverage("company-1", date(2024, 1, 1)).status is IrCoverageStatus.NONE


def test_persistence_roundtrip_and_determinism(tmp_path):
    def run(path):
        with WriterService(path) as writer:
            seed_companies(writer)
            reg = IrRegistry(writer)
            for item in (HOME, RSS, SITEMAP):
                reg.add(item)
            _verify_all(reg, RSS, HOME)
            reg.update_status("company-1", SITEMAP.url, "broken", at=T2, note="404")
        with WriterService(path) as writer:
            reg = IrRegistry(writer)
            return (
                reg.history("company-1"),
                reg.active_sources("company-1", DAY),
                reg.coverage("company-1", DAY),
            )

    first = run(tmp_path / "a.duckdb")
    second = run(tmp_path / "b.duckdb")
    assert first == second
    history, active, coverage = first
    assert len(history) == 6
    assert [s.url for s in active] == [RSS.url, HOME.url]
    assert coverage.status is IrCoverageStatus.VERIFIED


def test_migration_0006_recorded_and_earlier_unchanged(tmp_path):
    for name, checksum in PINNED.items():
        assert _checksum(MIGRATIONS / name) == checksum
    path = tmp_path / "db.duckdb"
    with WriterService(path):
        pass
    with duckdb.connect(str(path), read_only=True) as db:
        rows = db.execute(
            "SELECT version, name, checksum FROM schema_migrations ORDER BY version"
        ).fetchall()
        tables = {row[0] for row in db.execute("SHOW TABLES").fetchall()}
    assert [row[0] for row in rows] == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    assert rows[5][1] == "0006_ir_registry.sql"
    assert rows[5][2] == _checksum(MIGRATIONS / "0006_ir_registry.sql")
    assert {row[1]: row[2] for row in rows[:4]} == PINNED
    assert "ir_source_event" in tables


def test_migration_0006_upgrade_rollback_and_checksum(tmp_path):
    copied = tmp_path / "migrations"
    copied.mkdir()
    for path in sorted(MIGRATIONS.glob("000[1-5]_*.sql")):
        (copied / path.name).write_bytes(path.read_bytes())
    db_path = tmp_path / "upgrade.duckdb"
    with WriterService(db_path, migrations_dir=copied):
        pass
    script = MIGRATIONS / "0006_ir_registry.sql"
    (copied / script.name).write_bytes(script.read_bytes() + b"\nINSERT INTO absent VALUES (1);")
    with pytest.raises(MigrationError):
        WriterService(db_path, migrations_dir=copied)
    with duckdb.connect(str(db_path), read_only=True) as db:
        assert db.execute("SELECT max(version) FROM schema_migrations").fetchone() == (5,)
        tables = {row[0] for row in db.execute("SHOW TABLES").fetchall()}
        assert "ir_source_event" not in tables
    (copied / script.name).write_bytes(script.read_bytes())
    with WriterService(db_path, migrations_dir=copied) as writer:
        with writer._cursor() as db:
            assert db.execute("SELECT max(version) FROM schema_migrations").fetchone() == (6,)

    # The current repository requires the schema including company/security recorded_at.
    for path in sorted(MIGRATIONS.glob("*.sql")):
        if path.name > script.name:
            (copied / path.name).write_bytes(path.read_bytes())
    with WriterService(db_path, migrations_dir=copied) as writer:
        seed_companies(writer)
        IrRegistry(writer).add(RSS)
    (copied / script.name).write_bytes(script.read_bytes() + b"\n-- changed")
    with pytest.raises(MigrationError, match="checksum"):
        WriterService(db_path, migrations_dir=copied)


def test_database_rejects_invalid_status_row(tmp_path):
    path = tmp_path / "db.duckdb"
    with WriterService(path) as writer:
        with pytest.raises(duckdb.ConstraintException):
            with writer._cursor() as db:
                db.execute(
                    "INSERT INTO ir_source_event (company_id, url, status, recorded_at, payload) "
                    "VALUES ('c', 'https://x.example/', 'bogus', now(), '{}')"
                )
