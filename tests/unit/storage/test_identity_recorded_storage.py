"""M2.14b2f (F21): capture time of the identity tables, migration 0009 (synthetic).

Hand expectations. XOM pattern (E80): old CIK 0000034088 until 2026-07-01, new holding
0002115436 from 2026-07-01; the comparability evidence (10-Q Q3/2026) was filed on
2026-11-03 and is only recorded then.
"""

import hashlib
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path

import duckdb
import pytest

from research.domain import CompanyLink, HistoryContinuity, IssuerCikLink, TickerAssignment
from research.history import build_series
from research.storage import DuckDBRepository, StorageError, WriterService

ROOT = Path(__file__).resolve().parents[3]
MIGRATIONS = ROOT / "src/research/storage/migrations"
# LF-normalized checksums before M2.14b2f; 0001–0008 stay unchanged.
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
    "0007_company_link_events.sql": (
        "bcad72cc78535b4ef96de33d9b41037b0a92554b50a07ec5b5b0334525370757"
    ),
    "0008_share_classes.sql": "e12162a0a4c9c8fb186485f3ecc165f46b4c8b7b71f66143976182d7bf6c79dc",
}
# Fixed after M2.14b2f (review finding #4): 0009 itself must not change either.
PINNED_0009 = "2b4409552f60fe4713e3d9e8a20a54f6e9568e2d18bce3f30812200017883991"
TABLES = ("issuer_cik_link", "company_link", "history_continuity", "ticker_assignment")

OLD_CIK = "0000034088"
NEW_CIK = "0002115436"
CHANGE = date(2026, 7, 1)
T_CHANGE = datetime(2026, 7, 1, 21, tzinfo=UTC)
T_EVIDENCE = datetime(2026, 11, 3, 21, tzinfo=UTC)

OLD = IssuerCikLink(
    issuer_id="xom",
    cik=OLD_CIK,
    valid_from=date(1990, 1, 1),
    valid_to=CHANGE,
    origin="official_filing",
    evidence="8-K12B",
)
NEW = IssuerCikLink(
    issuer_id="xom", cik=NEW_CIK, valid_from=CHANGE, origin="official_filing", evidence="8-K12B"
)
BRIDGE = HistoryContinuity(
    from_issuer_id="xom",
    from_cik=OLD_CIK,
    to_issuer_id="xom",
    to_cik=NEW_CIK,
    comparable=True,
    same_reporting_entity=True,
    no_structural_break=True,
    reason="Redomiciliation 1:1",
    evidence="10-Q Q3/2026 Note 1, Rule 12g-3(a)",
)
LINK = CompanyLink(
    predecessor_id="xom-old",
    successor_id="xom",
    reason="Holding",
    origin="official_filing",
    kind="reorganization",
    effective_on=CHANGE,
)
TICKER = TickerAssignment(
    security_id="xom-common", ticker="XOM", exchange="XNYS", valid_from=CHANGE
)


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


def _checksum(path: Path) -> str:
    content = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return hashlib.sha256(content).hexdigest()


@pytest.fixture
def clock():
    return Clock(T_CHANGE)


@pytest.fixture
def writer(tmp_path):
    with WriterService(tmp_path / "research.duckdb") as service:
        yield service


@pytest.fixture
def repo(writer, clock):
    return DuckDBRepository(writer, clock=clock)


def _legacy_database(tmp_path: Path) -> Path:
    """Database migrated to 0008 with identity rows written by the old schema."""
    copied = tmp_path / "migrations"
    copied.mkdir()
    for name in PINNED:
        (copied / name).write_bytes((MIGRATIONS / name).read_bytes())
    path = tmp_path / "legacy.duckdb"
    with WriterService(path, migrations_dir=copied) as writer:
        with writer._cursor() as db:
            db.execute(
                "INSERT INTO issuer_cik_link (issuer_id, cik, valid_from, valid_to, origin, "
                "evidence) VALUES ('xom', '0000034088', DATE '1990-01-01', DATE '2026-07-01', "
                "'official_filing', '8-K12B'), ('xom', '0002115436', DATE '2026-07-01', NULL, "
                "'official_filing', '8-K12B')"
            )
            db.execute(
                "INSERT INTO history_continuity VALUES (DEFAULT, 'xom', '0000034088', 'xom', "
                "'0002115436', TRUE, TRUE, TRUE, 'Redomiciliation 1:1', "
                "'10-Q Q3/2026 Note 1, Rule 12g-3(a)')"
            )
            db.execute(
                "INSERT INTO company_link (predecessor_id, successor_id, reason, origin, kind, "
                "effective_on) VALUES ('xom-old', 'xom', 'Holding', 'official_filing', "
                "'reorganization', DATE '2026-07-01')"
            )
            db.execute(
                "INSERT INTO ticker_assignment (security_id, ticker, exchange, valid_from) "
                "VALUES ('xom-common', 'XOM', 'XNYS', DATE '2026-07-01')"
            )
    return path


# --- migration -------------------------------------------------------------------------------


def test_migration_0009_on_empty_database(tmp_path):
    for name, checksum in PINNED.items():
        assert _checksum(MIGRATIONS / name) == checksum
    path = tmp_path / "db.duckdb"
    with WriterService(path):
        pass
    with duckdb.connect(str(path), read_only=True) as db:
        rows = db.execute("SELECT version, name, checksum FROM schema_migrations").fetchall()
        columns = {
            table: dict(
                db.execute(
                    "SELECT column_name, data_type FROM information_schema.columns "
                    "WHERE table_name = ?",
                    [table],
                ).fetchall()
            )
            for table in TABLES
        }
    assert [row[0] for row in rows] == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    assert rows[8][1] == "0009_identity_recorded_at.sql"
    assert rows[8][2] == _checksum(MIGRATIONS / "0009_identity_recorded_at.sql") == PINNED_0009
    assert {row[1]: row[2] for row in rows[:8]} == PINNED
    for table in TABLES:
        assert columns[table]["recorded_at"] == "TIMESTAMP WITH TIME ZONE"


def test_migration_0009_keeps_legacy_rows_with_unknown_recorded_at(tmp_path):
    path = _legacy_database(tmp_path)
    with WriterService(path) as writer:
        repo = DuckDBRepository(writer, clock=Clock(T_EVIDENCE))
        assert repo.issuer_cik_links("xom") == (OLD, NEW)
        assert repo.history_continuity("xom") == (BRIDGE,)
        assert repo.company_links("xom") == (LINK,)
        assert repo.ticker_assignments("XOM", "XNYS") == (TICKER,)
        # NULL = unknown, never invented.
        assert repo.identity_recorded_at([OLD, NEW, BRIDGE, LINK, TICKER]) == {
            OLD: None,
            NEW: None,
            BRIDGE: None,
            LINK: None,
            TICKER: None,
        }
        later = IssuerCikLink(
            issuer_id="other",
            cik="0000000999",
            valid_from=CHANGE,
            origin="manual_confirmed",
            evidence="Nutzerbestätigung",
        )
        repo.put(later)
        assert repo.identity_recorded_at([later]) == {later: T_EVIDENCE}
    with duckdb.connect(str(path), read_only=True) as db:
        versions = [r[0] for r in db.execute("SELECT version FROM schema_migrations").fetchall()]
        seqs = db.execute("SELECT seq FROM issuer_cik_link ORDER BY seq").fetchall()
    assert versions == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    assert len(seqs) == 3


# --- round trip ------------------------------------------------------------------------------


def test_round_trip_sets_capture_time_of_the_batch(repo, clock):
    repo.write_batch([OLD, NEW, LINK, TICKER])
    clock.now = T_EVIDENCE
    repo.put(BRIDGE)
    assert repo.identity_recorded_at([OLD, NEW, LINK, TICKER, BRIDGE]) == {
        OLD: T_CHANGE,
        NEW: T_CHANGE,
        LINK: T_CHANGE,
        TICKER: T_CHANGE,
        BRIDGE: T_EVIDENCE,
    }
    # Regression: reads without as_of are unchanged (models only, insertion order).
    assert repo.issuer_cik_links("xom") == (OLD, NEW)
    assert repo.issuer_cik_links_for_cik(OLD_CIK) == (OLD,)
    assert repo.history_continuity("xom") == (BRIDGE,)
    assert repo.company_links("xom") == (LINK,)
    assert repo.ticker_assignments("XOM", "XNYS") == (TICKER,)


def test_capture_time_is_stored_in_utc(repo, clock):
    clock.now = datetime(2026, 11, 3, 16, tzinfo=timezone(timedelta(hours=-5)))
    repo.put(BRIDGE)
    stamp = repo.identity_recorded_at([BRIDGE])[BRIDGE]
    assert stamp == T_EVIDENCE
    assert stamp.utcoffset() == timedelta(0)


def test_identical_repetition_keeps_first_capture_time(repo, clock):
    repo.put(BRIDGE)
    clock.now = T_EVIDENCE
    repo.put(BRIDGE)
    assert repo.identity_recorded_at([BRIDGE]) == {BRIDGE: T_CHANGE}
    assert repo.history_continuity("xom") == (BRIDGE,)


def test_unstored_entry_has_no_capture_time(repo):
    repo.put(OLD)
    assert repo.identity_recorded_at([OLD, NEW]) == {OLD: T_CHANGE}
    changed = OLD.model_copy(update={"evidence": "anderer Beleg"})
    assert repo.identity_recorded_at([changed]) == {}


def test_naive_clock_rolls_back_and_naive_as_of_is_rejected(writer):
    repo = DuckDBRepository(writer, clock=lambda: datetime(2026, 7, 1, 21))
    with pytest.raises(StorageError):
        repo.put(OLD)
    assert repo.issuer_cik_links("xom") == ()
    with pytest.raises(ValueError):
        repo.issuer_cik_links("xom", as_of=datetime(2026, 7, 1))


# --- as-of reads -----------------------------------------------------------------------------


def test_as_of_filters_recorded_at_inclusive(repo, clock):
    repo.write_batch([OLD, NEW, LINK, TICKER])
    clock.now = T_EVIDENCE
    repo.put(BRIDGE)
    just_before = T_EVIDENCE - timedelta(microseconds=1)
    assert repo.history_continuity("xom", as_of=just_before) == ()
    assert repo.history_continuity("xom", as_of=T_EVIDENCE) == (BRIDGE,)
    assert repo.issuer_cik_links("xom", as_of=T_CHANGE - timedelta(microseconds=1)) == ()
    assert repo.issuer_cik_links("xom", as_of=T_CHANGE) == (OLD, NEW)
    assert repo.issuer_cik_links_for_cik(NEW_CIK, as_of=T_CHANGE) == (NEW,)
    assert repo.company_links("xom", as_of=T_CHANGE) == (LINK,)
    assert repo.company_links("xom", as_of=just_before.replace(year=2025)) == ()
    assert repo.ticker_assignments("XOM", "XNYS", as_of=T_CHANGE) == (TICKER,)
    assert repo.ticker_assignments("XOM", "XNYS", as_of=datetime(2026, 1, 1, tzinfo=UTC)) == ()
    # Offset-aware as_of is compared as an instant.
    eastern = T_EVIDENCE.astimezone(timezone(timedelta(hours=-5)))
    assert repo.history_continuity("xom", as_of=eastern) == (BRIDGE,)


def test_as_of_hides_legacy_rows_with_unknown_capture_time(tmp_path):
    path = _legacy_database(tmp_path)
    far = datetime(2100, 1, 1, tzinfo=UTC)
    with WriterService(path) as writer:
        repo = DuckDBRepository(writer, clock=Clock(T_EVIDENCE))
        assert repo.issuer_cik_links("xom", as_of=far) == ()
        assert repo.history_continuity("xom", as_of=far) == ()
        assert repo.company_links("xom", as_of=far) == ()
        assert repo.ticker_assignments("XOM", "XNYS", as_of=far) == ()


# --- XOM look-back (F21) ---------------------------------------------------------------------


def _xom(repo, as_of):
    links = repo.issuer_cik_links("xom")
    continuity = repo.history_continuity("xom")
    return build_series(
        "xom",
        links,
        (),
        continuity,
        {},
        as_of,
        recorded_at=repo.identity_recorded_at([*links, *continuity]),
    )


def test_confirmation_recorded_after_as_of_breaks_the_historical_run(repo, clock):
    repo.write_batch([OLD, NEW])
    clock.now = T_EVIDENCE
    repo.put(BRIDGE)
    before = _xom(repo, date(2026, 9, 30))
    assert [s.ciks for s in before.series] == [(OLD_CIK,), (NEW_CIK,)]
    assert before.current.boundary == "no_continuity"
    assert before.recorded_unknown == ()
    assert before.lookback_risk is False
    on_day = _xom(repo, date(2026, 11, 3))
    assert [s.ciks for s in on_day.series] == [(OLD_CIK, NEW_CIK)]
    after = _xom(repo, date(2026, 11, 30))
    assert [s.ciks for s in after.series] == [(OLD_CIK, NEW_CIK)]
    assert after.lookback_risk is False


def test_legacy_rows_keep_the_approximation_but_are_flagged(tmp_path):
    path = _legacy_database(tmp_path)
    with WriterService(path) as writer:
        result = _xom(DuckDBRepository(writer), date(2026, 9, 30))
    assert [s.ciks for s in result.series] == [(OLD_CIK, NEW_CIK)]
    assert result.lookback_risk is True
    assert result.recorded_unknown == (OLD, NEW, BRIDGE)
