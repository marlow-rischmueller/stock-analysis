"""M2.14a Persistenz der CIK-Verknüpfungen und Vergleichbarkeit (synthetisch)."""

import hashlib
from datetime import date
from pathlib import Path

import duckdb
import pytest

from research.domain import Company, HistoryContinuity, IssuerCikLink, cik_at
from research.storage import StorageError, WriterService

CUTOVER = date(2025, 6, 1)
OLD = IssuerCikLink(
    issuer_id="issuer-1",
    cik="34088",
    valid_from=date(2000, 1, 1),
    valid_to=CUTOVER,
    origin="official_filing",
    evidence="8-K12B 0000034088-25-000010",
)
NEW = IssuerCikLink(
    issuer_id="issuer-1",
    cik="2115436",
    valid_from=CUTOVER,
    origin="manual_confirmed",
    evidence="Nutzerbestätigung",
)
BRIDGE = HistoryContinuity(
    from_issuer_id="issuer-1",
    from_cik="34088",
    to_issuer_id="issuer-1",
    to_cik="2115436",
    comparable=True,
    same_reporting_entity=True,
    no_structural_break=True,
    reason="Holding-Umstrukturierung",
    evidence="8-K12B Item 8.01",
)
MIGRATIONS = Path(__file__).resolve().parents[3] / "src/research/storage/migrations"
# Prüfsummen (LF-normalisiert) des Stands vor M2.14a; 0001–0004 bleiben unverändert.
PINNED = {
    "0001_contracts.sql": "bacb0e0951730b5f58435765615616be0c7ebde8da0a7bd5cee7a9eb356f059b",
    "0002_price_observations.sql": (
        "10aaa750d03f8ee55dd9ef4b8b59c84be99f74680c3ad79c11b59ef5f5e33987"
    ),
    "0003_jobs.sql": "dd0ffe74c7e175af3aedf8eda4450d11c89ceaf2b84032c14b7e9f677a96e787",
    "0004_job_columns.sql": "4170e11936f7ee92252a17efb2e254a319329a5c55553bf125f8148f53845c7c",
}


def _checksum(path: Path) -> str:
    content = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return hashlib.sha256(content).hexdigest()


def test_migration_0005_recorded_and_earlier_unchanged(tmp_path):
    for name, checksum in PINNED.items():
        assert _checksum(MIGRATIONS / name) == checksum
    path = tmp_path / "db.duckdb"
    with WriterService(path):
        pass
    with duckdb.connect(str(path), read_only=True) as db:
        rows = db.execute("SELECT version, name, checksum FROM schema_migrations").fetchall()
        tables = {row[0] for row in db.execute("SHOW TABLES").fetchall()}
    assert [row[0] for row in rows] == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    assert rows[4][1] == "0005_issuer_identity.sql"
    assert rows[4][2] == _checksum(MIGRATIONS / "0005_issuer_identity.sql")
    assert {row[1]: row[2] for row in rows[:4]} == PINNED
    assert {"issuer_cik_link", "history_continuity"} <= tables


def test_round_trip_and_queries(repository):
    repository.write_batch([NEW, OLD, BRIDGE])
    repository.put(OLD)  # identische Wiederholung ist idempotent
    assert repository.issuer_cik_links("issuer-1") == (OLD, NEW)
    assert repository.issuer_cik_links_for_cik("0000034088") == (OLD,)
    assert repository.issuer_cik_links("other") == ()
    assert repository.history_continuity("issuer-1") == (BRIDGE,)
    assert repository.history_continuity("other") == ()


def test_existing_company_gets_no_implicit_cik_link(repository):
    repository.put(Company(id="issuer-1", name="X", cik="34088", reporting_currency="USD"))
    assert repository.issuer_cik_links("issuer-1") == ()
    assert cik_at(repository.issuer_cik_links("issuer-1"), "issuer-1", CUTOVER) is None


def test_overlap_and_double_assignment_roll_back(repository):
    overlapping = NEW.model_copy(update={"valid_from": date(2025, 5, 1)})
    with pytest.raises(StorageError):
        repository.write_batch([OLD, overlapping])
    assert repository.issuer_cik_links("issuer-1") == ()
    repository.put(OLD)
    taken = IssuerCikLink(
        issuer_id="issuer-2",
        cik="34088",
        valid_from=date(2020, 1, 1),
        origin="manual_confirmed",
        evidence="Beleg",
    )
    with pytest.raises(StorageError):
        repository.write_batch([BRIDGE, taken])
    assert repository.issuer_cik_links_for_cik("34088") == (OLD,)
    assert repository.history_continuity("issuer-1") == ()


def test_conflicting_primary_key_rejected(repository):
    repository.put(OLD)
    with pytest.raises(StorageError):
        repository.put(OLD.model_copy(update={"evidence": "anderer Beleg"}))
    repository.put(BRIDGE)
    with pytest.raises(StorageError):
        repository.put(BRIDGE.model_copy(update={"reason": "anders"}))
    assert repository.history_continuity("issuer-1") == (BRIDGE,)
