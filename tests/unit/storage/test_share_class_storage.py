"""M2.15b1: persistence of share classes (migration 0008), as-of reads and composition.

Hand expectations; fixtures are hand-written reproductions (tests/fixtures/shares)."""

import hashlib
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from research.domain import CompanyLink
from research.shares import (
    SHARES_VERSION,
    ShareClassCount,
    ShareClassEquivalence,
    ShareClassMapping,
    ShareCountConflict,
    ShareCountExtraction,
    ShareEvidence,
    SkippedFact,
    parse_share_class_counts,
)
from research.storage import (
    DuckDBRepository,
    Recorded,
    ShareClassStore,
    StorageError,
    WriterService,
    stored_economic_share_count,
)

ROOT = Path(__file__).resolve().parents[3]
MIGRATIONS = ROOT / "src/research/storage/migrations"
FIXTURES = ROOT / "tests/fixtures/shares"
# LF-normalized checksums before M2.15b1; 0001–0007 stay unchanged.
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
}
NEW_TABLES = {
    "share_class_mapping",
    "share_class_equivalence",
    "share_count_extraction",
    "share_class_count",
    "share_count_skipped",
    "share_count_conflict",
}
T0 = datetime(2026, 11, 1, 8, 30, 15, 123456, tzinfo=UTC)
T1 = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)
DAY = date(2026, 11, 10)
AFTER = datetime(2026, 12, 1, tzinfo=UTC)

A = "us-gaap:CommonClassAMember"
B = "us-gaap:CommonClassBMember"
BRK_CIK = "0001067983"
BRK_ACCESSION = "0001193125-26-452412"
BRK_ECONOMIC = (
    "Each share of Class B common stock possesses economic rights equal to "
    "one-fifteen-hundredth (1/1,500) of the economic rights of a share of Class A common stock."
)


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


def _checksum(path: Path) -> str:
    content = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return hashlib.sha256(content).hexdigest()


def _fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="ascii")


def _mapping(
    cik: str,
    member: str | None,
    security: str,
    *,
    valid_from: date = date(2000, 1, 1),
    valid_to: date | None = None,
    evidence: ShareEvidence | None = None,
) -> ShareClassMapping:
    return ShareClassMapping(
        cik=cik,
        class_member=member,
        security_id=security,
        valid_from=valid_from,
        valid_to=valid_to,
        evidence=evidence or ShareEvidence.manual(f"Zuordnung {member}"),
    )


def _eq(
    security: str,
    base: str,
    ratio: str,
    *,
    valid_from: date = date(2000, 1, 1),
    valid_to: date | None = None,
    evidence: ShareEvidence | None = None,
) -> ShareClassEquivalence:
    return ShareClassEquivalence(
        security_id=security,
        base_security_id=base,
        ratio=Decimal(ratio),
        valid_from=valid_from,
        valid_to=valid_to,
        evidence=evidence or ShareEvidence.manual(f"Verhältnis {security} (Testwert)"),
    )


def _count(member: str | None, fact_id: str, value: str, **changes: object) -> ShareClassCount:
    values: dict[str, object] = {
        "concept": "dei:EntityCommonStockSharesOutstanding",
        "class_member": member,
        "class_member_namespace": "http://fasb.org/us-gaap/2026" if member else None,
        "instant": date(2026, 10, 28),
        "value": Decimal(value),
        "fact_id": fact_id,
        "context_id": "c-" + fact_id,
        "hidden": False,
        "raw_text": value,
        "format": "ixt:num-dot-decimal",
        "scale": 0,
        "decimals": "INF",
    }
    return ShareClassCount.model_validate(values | changes)


def _extraction(
    accession: str = "0000123456-26-000001",
    cik: str = "0000123456",
    counts: tuple[ShareClassCount, ...] = (),
    **changes: object,
) -> ShareCountExtraction:
    values: dict[str, object] = {
        "accession": accession,
        "cik": cik,
        "counts": counts,
        "skipped": (),
        "conflicts": (),
        "class_members": tuple(c.class_member for c in counts),
    }
    return ShareCountExtraction.model_validate(values | changes)


@pytest.fixture
def writer(tmp_path):
    with WriterService(tmp_path / "db.duckdb") as owned:
        yield owned


@pytest.fixture
def clock() -> Clock:
    return Clock(T0)


@pytest.fixture
def store(writer, clock) -> ShareClassStore:
    return ShareClassStore(writer, clock=clock)


# --- migration -------------------------------------------------------------------------------


def test_migration_0008_on_empty_database(tmp_path):
    for name, checksum in PINNED.items():
        assert _checksum(MIGRATIONS / name) == checksum
    path = tmp_path / "db.duckdb"
    with WriterService(path):
        pass
    with duckdb.connect(str(path), read_only=True) as db:
        rows = db.execute("SELECT version, name, checksum FROM schema_migrations").fetchall()
        tables = {row[0] for row in db.execute("SHOW TABLES").fetchall()}
        columns = {
            row[0]
            for row in db.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'share_class_count'"
            ).fetchall()
        }
    assert [row[0] for row in rows] == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    assert rows[7][1] == "0008_share_classes.sql"
    assert rows[7][2] == _checksum(MIGRATIONS / "0008_share_classes.sql")
    assert {row[1]: row[2] for row in rows[:7]} == PINNED
    assert NEW_TABLES <= tables
    assert {"recorded_at", "shares_version", "fact_id", "context_id", "raw_text"} <= columns
    assert {"format", "scale", "decimals", "hidden", "value"} <= columns


def test_migration_0008_on_database_filled_by_0001_to_0007(tmp_path):
    copied = tmp_path / "migrations"
    copied.mkdir()
    for name in PINNED:
        (copied / name).write_bytes((MIGRATIONS / name).read_bytes())
    path = tmp_path / "legacy.duckdb"
    link = CompanyLink(
        predecessor_id="old", successor_id="new", reason="Holding", origin="manual_confirmed"
    )
    with WriterService(path, migrations_dir=copied) as writer:
        with writer._cursor() as db:
            # Schema state of 0007 (written as then, without recorded_at of migration 0009).
            db.execute(
                "INSERT INTO company_link (predecessor_id, successor_id, reason, origin) "
                "VALUES ('old', 'new', 'Holding', 'manual_confirmed')"
            )
            tables_before = {row[0] for row in db.execute("SHOW TABLES").fetchall()}
    assert not NEW_TABLES & tables_before
    with WriterService(path) as writer:
        assert DuckDBRepository(writer).company_links("new") == (link,)
        store = ShareClassStore(writer, clock=Clock(T0))
        assert store.mappings(BRK_CIK) == ()
        store.put(_mapping(BRK_CIK, A, "brk-a"))
        assert [r.item.security_id for r in store.mappings(BRK_CIK)] == ["brk-a"]
    with duckdb.connect(str(path), read_only=True) as db:
        versions = [
            row[0] for row in db.execute("SELECT version FROM schema_migrations").fetchall()
        ]
        seqs = db.execute(
            "SELECT (SELECT max(seq) FROM company_link), (SELECT min(seq) FROM share_class_mapping)"
        ).fetchone()
    assert versions == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    assert seqs is not None and seqs[0] < seqs[1]  # shared insertion order continues


# --- round trip ------------------------------------------------------------------------------


def test_round_trip_mappings_and_equivalences_all_fields(store):
    official = ShareEvidence.from_filing(
        _fixture("brk_class_ab.htm"), accession=BRK_ACCESSION, excerpt=BRK_ECONOMIC
    )
    m_official = _mapping(BRK_CIK, A, "brk-a", evidence=official, valid_to=date(2030, 1, 1))
    m_single = _mapping("37996", None, "f", valid_from=date(2001, 2, 3))
    e_exact = _eq("brk-a", "brk-b", "1500.000", evidence=official)
    e_exponent = _eq("x-c", "x-b", "1.25E+5", valid_to=date(2027, 1, 1))
    store.write_batch([m_official, m_single, e_exact, e_exponent])
    assert store.mappings(BRK_CIK) == (Recorded(recorded_at=T0, item=m_official),)
    assert store.mappings("0000037996") == (Recorded(recorded_at=T0, item=m_single),)
    loaded = store.equivalences()
    assert [r.item for r in loaded] == [e_exact, e_exponent]
    assert str(loaded[0].item.ratio) == "1500.000"
    assert str(loaded[1].item.ratio) == "1.25E+5"
    assert loaded[0].item.evidence == official
    assert all(r.recorded_at == T0 and r.recorded_at.utcoffset() == timedelta(0) for r in loaded)
    assert [r.item for r in store.equivalences(base_security_id="x-b")] == [e_exponent]


def test_round_trip_extraction_all_fields(store, clock):
    clock.now = datetime(2026, 11, 1, 10, 30, 15, 123456, tzinfo=timezone(timedelta(hours=2)))
    counts = (
        _count(A, "fa", "480476", hidden=True, raw_text="480,476"),
        _count(B, "fb", "1403805594.50", format=None, scale=-2, decimals=None),
        _count(None, "ft", "12E+3", class_member_namespace=None, scale=3, raw_text=" 12 "),
    )
    skipped = (
        SkippedFact(
            fact_id="fs",
            concept="dei:EntityCommonStockSharesOutstanding",
            context_id="cx",
            reason_code="extra_dimension",
            reason="Weitere Dimensionen",
            class_status="class",
            class_member=A,
            instant=date(2026, 10, 28),
        ),
        SkippedFact(
            fact_id=None,
            concept="dei:EntityCommonStockSharesOutstanding",
            context_id=None,
            reason_code="unknown_context",
            reason="Kontext nicht gefunden",
            class_status="unknown",
        ),
    )
    conflicts = (
        ShareCountConflict(
            concept="dei:EntityCommonStockSharesOutstanding",
            class_member="us-gaap:CommonClassCMember",
            instant=date(2026, 10, 28),
            fact_ids=("fc1", "fc2"),
            values=(Decimal("7"), Decimal("7.10")),
        ),
    )
    extraction = _extraction(
        counts=counts,
        skipped=skipped,
        conflicts=conflicts,
        class_members=(A, B, "us-gaap:CommonClassCMember", None),
    )
    store.put(extraction)
    loaded = store.extractions("123456")
    assert loaded == (
        Recorded(recorded_at=datetime(2026, 11, 1, 8, 30, 15, 123456, UTC), item=extraction),
    )
    item = loaded[0].item
    assert item.version == SHARES_VERSION
    assert [str(c.value) for c in item.counts] == ["480476", "1403805594.50", "1.2E+4"]
    assert [str(v) for v in item.conflicts[0].values] == ["7", "7.10"]
    assert loaded[0].recorded_at.utcoffset() == timedelta(0)


# --- as-of, idempotency ----------------------------------------------------------------------


def test_as_of_filters_by_recorded_at_inclusive(store, clock):
    first = _mapping(BRK_CIK, A, "brk-a")
    store.put(first)
    clock.now = T1
    second = _mapping(BRK_CIK, B, "brk-b")
    store.put(second)
    store.put(_eq("brk-a", "brk-b", "1500"))
    store.put(_extraction(cik=BRK_CIK, accession=BRK_ACCESSION, counts=(_count(A, "fa", "1"),)))
    before = T0 - timedelta(microseconds=1)
    assert store.mappings(BRK_CIK, as_of=before) == ()
    assert [r.item for r in store.mappings(BRK_CIK, as_of=T0)] == [first]
    assert [r.item for r in store.mappings(BRK_CIK, as_of=T1 - timedelta(seconds=1))] == [first]
    assert [r.item for r in store.mappings(BRK_CIK, as_of=T1)] == [first, second]
    assert [r.item for r in store.mappings(BRK_CIK)] == [first, second]
    assert store.equivalences(as_of=T0) == ()
    assert len(store.equivalences(as_of=T1)) == 1
    assert store.extractions(BRK_CIK, as_of=T0) == ()
    assert len(store.extractions(BRK_CIK, as_of=T1)) == 1
    # the same instant in another zone selects the same rows
    other_zone = T1.astimezone(timezone(timedelta(hours=-5)))
    assert len(store.mappings(BRK_CIK, as_of=other_zone)) == 2


def test_naive_as_of_and_naive_clock_are_rejected(store, writer):
    with pytest.raises(ValueError):
        store.mappings(BRK_CIK, as_of=datetime(2026, 11, 1))
    with pytest.raises(ValueError):
        store.extractions(BRK_CIK, as_of=datetime(2026, 11, 1))
    with pytest.raises(ValueError):
        store.equivalences(as_of=datetime(2026, 11, 1))
    naive = ShareClassStore(writer, clock=lambda: datetime(2026, 11, 1))
    with pytest.raises(StorageError):
        naive.put(_mapping(BRK_CIK, A, "brk-a"))
    assert store.mappings(BRK_CIK) == ()


def test_identical_repetition_is_idempotent_and_keeps_first_recorded_at(store, clock, writer):
    mapping = _mapping(BRK_CIK, A, "brk-a")
    extraction = _extraction(cik=BRK_CIK, counts=(_count(A, "fa", "5"),))
    store.write_batch([mapping, _eq("brk-a", "brk-b", "1500"), extraction])
    clock.now = T1
    store.write_batch([mapping, _eq("brk-a", "brk-b", "1500.0"), extraction])
    assert store.mappings(BRK_CIK) == (Recorded(recorded_at=T0, item=mapping),)
    equivalences = store.equivalences()
    assert len(equivalences) == 1 and str(equivalences[0].item.ratio) == "1500"
    assert store.extractions(BRK_CIK) == (Recorded(recorded_at=T0, item=extraction),)
    with writer._cursor() as db:
        counts = [
            db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]  # noqa: S608
            for table in ("share_class_mapping", "share_class_equivalence")
            + ("share_count_extraction", "share_class_count")
        ]
    assert counts == [1, 1, 1, 1]


def test_new_extraction_content_for_same_accession_is_a_revision(store, clock):
    old = _extraction(cik=BRK_CIK, counts=(_count(A, "fa", "5"),))
    store.put(old)
    clock.now = T1
    new = _extraction(cik=BRK_CIK, counts=(_count(A, "fa", "6"),))
    store.put(new)
    assert [r.item for r in store.extractions(BRK_CIK, as_of=T0)] == [old]
    assert store.extractions(BRK_CIK) == (Recorded(recorded_at=T1, item=new),)
    # returning to the old content is idempotent (content already stored), not a new revision
    clock.now = AFTER
    store.put(old)
    assert store.extractions(BRK_CIK) == (Recorded(recorded_at=T1, item=new),)


# --- evidence rule and atomicity -------------------------------------------------------------


def test_official_filing_without_evidence_is_rejected_on_persist(store, writer):
    forged = ShareEvidence.model_construct(
        origin="official_filing", accession=BRK_ACCESSION, excerpt=None, document_sha256=None
    )
    for model in (
        ShareClassMapping.model_construct(
            cik=BRK_CIK,
            class_member=A,
            security_id="brk-a",
            valid_from=date(2000, 1, 1),
            valid_to=None,
            evidence=forged,
        ),
        ShareClassEquivalence.model_construct(
            security_id="brk-a",
            base_security_id="brk-b",
            ratio=Decimal("1500"),
            valid_from=date(2000, 1, 1),
            valid_to=None,
            evidence=forged,
        ),
    ):
        with pytest.raises(StorageError):
            store.write_batch([_mapping(BRK_CIK, B, "brk-b"), model])
    assert store.mappings(BRK_CIK) == ()
    assert store.equivalences() == ()


@pytest.mark.parametrize(
    "evidence",
    [
        "'official_filing', NULL, 'Auszug mit genug Zeichen', '" + "a" * 64 + "', NULL",
        "'official_filing', '0001193125-26-452412', 'Auszug mit genug Zeichen', NULL, NULL",
        "'official_filing', '0001193125-26-452412', 'Auszug mit genug Zeichen', '"
        + "a" * 64
        + "', 'Notiz'",
        "'manual_confirmed', NULL, NULL, NULL, NULL",
        "'manual_confirmed', '0001193125-26-452412', NULL, NULL, 'Notiz'",
        "'guessed', NULL, NULL, NULL, 'Notiz'",
    ],
)
def test_database_check_enforces_evidence_shape(writer, evidence):
    with pytest.raises(duckdb.ConstraintException):
        with writer._cursor() as db:
            db.execute(
                "INSERT INTO share_class_mapping (record_id, cik, class_member, security_id, "
                "valid_from, valid_to, origin, accession, excerpt, document_sha256, note, "
                "shares_version, recorded_at) VALUES ('r', '0001067983', NULL, 's', "
                f"DATE '2020-01-01', NULL, {evidence}, '1.1.0', "
                "TIMESTAMPTZ '2026-11-01 00:00:00+00')"
            )


def test_database_check_rejects_self_equivalence_and_empty_period(writer):
    for values in (
        "'r1', 'x', 'x', '2', DATE '2020-01-01', NULL",
        "'r2', 'x', 'y', '2', DATE '2020-01-01', DATE '2020-01-01'",
    ):
        with pytest.raises(duckdb.ConstraintException):
            with writer._cursor() as db:
                db.execute(
                    "INSERT INTO share_class_equivalence (record_id, security_id, "
                    "base_security_id, ratio, valid_from, valid_to, origin, note, "
                    f"shares_version, recorded_at) VALUES ({values}, 'manual_confirmed', 'n', "
                    "'1.1.0', TIMESTAMPTZ '2026-11-01 00:00:00+00')"
                )


def test_unsupported_model_is_rejected(store):
    with pytest.raises(StorageError):
        store.put(
            CompanyLink(predecessor_id="a", successor_id="b", reason="r", origin="manual_confirmed")
        )  # type: ignore[arg-type]


# --- end to end: fixtures → store → economic_share_count -------------------------------------


def _persist_and_compute(
    store: ShareClassStore,
    *,
    fixture: str,
    accession: str,
    cik: str,
    mappings: list[ShareClassMapping],
    equivalences: list[ShareClassEquivalence],
    base: str,
):
    extraction = parse_share_class_counts(_fixture(fixture), accession=accession, cik=cik)
    store.write_batch([extraction, *mappings, *equivalences])
    return stored_economic_share_count(store, cik=cik, day=DAY, as_of=AFTER, base_security_id=base)


def test_end_to_end_brk_in_b_equivalents(store):
    official = ShareEvidence.from_filing(
        _fixture("brk_class_ab.htm"), accession=BRK_ACCESSION, excerpt=BRK_ECONOMIC
    )
    result = _persist_and_compute(
        store,
        fixture="brk_class_ab.htm",
        accession=BRK_ACCESSION,
        cik="1067983",
        mappings=[_mapping(BRK_CIK, A, "brk-a"), _mapping(BRK_CIK, B, "brk-b")],
        equivalences=[_eq("brk-a", "brk-b", "1500", evidence=official)],
        base="brk-b",
    )
    assert result.status == "ok"
    assert result.value == Decimal("2124519594")  # 480476 × 1500 + 1403805594
    assert any(BRK_ECONOMIC in text and BRK_ACCESSION in text for text in result.evidence)


def test_end_to_end_visa_five_classes_as_converted(store):
    cik = "0001403161"
    rate_text = (
        "The class B-1 common stock converts into class A common stock at a conversion rate "
        "of 1.5430 as of September 30, 2026."
    )
    accession = "0001403161-26-000134"
    official = ShareEvidence.from_filing(
        _fixture("v_five_classes.htm"), accession=accession, excerpt=rate_text
    )
    valid = {"valid_from": date(2026, 9, 30), "valid_to": date(2026, 12, 31)}
    result = _persist_and_compute(
        store,
        fixture="v_five_classes.htm",
        accession=accession,
        cik=cik,
        mappings=[
            _mapping(cik, A, "v-a"),
            _mapping(cik, "v:CommonClassB1Member", "v-b1"),
            _mapping(cik, "v:CommonClassB2Member", "v-b2"),
            _mapping(cik, "v:CommonClassB3Member", "v-b3"),
            _mapping(cik, "us-gaap:CommonClassCMember", "v-c"),
        ],
        equivalences=[
            _eq("v-b1", "v-a", "1.5430", evidence=official, **valid),
            _eq("v-b2", "v-a", "1.5310", **valid),
            _eq("v-b3", "v-a", "1.5875", **valid),
            _eq("v-c", "v-a", "4", **valid),
        ],
        base="v-a",
    )
    assert result.status == "ok"
    # 1724473215 + 3363968.3640 + 745090.2390 + 96186420.2125 + 36320880
    assert result.value == Decimal("1861089573.8155")
    assert [str(i.product) for i in result.inputs] == [
        "1724473215",
        "3363968.3640",
        "745090.2390",
        "96186420.2125",
        "36320880",
    ]


def test_end_to_end_ford_common_and_class_b(store):
    cik = "0000037996"
    result = _persist_and_compute(
        store,
        fixture="f_common_class_b.htm",
        accession="0000037996-26-000191",
        cik=cik,
        mappings=[
            _mapping(cik, "us-gaap:CommonStockMember", "f"),
            _mapping(cik, B, "f-b"),
        ],
        equivalences=[_eq("f-b", "f", "1")],
        base="f",
    )
    assert result.status == "ok"
    assert result.value == Decimal("3993217466")  # 3922365390 + 70852076


def test_end_to_end_googl_scale_six(store):
    cik = "0001652044"
    result = _persist_and_compute(
        store,
        fixture="googl_scale6.htm",
        accession="0001652044-26-000084",
        cik=cik,
        mappings=[
            _mapping(cik, A, "googl"),
            _mapping(cik, B, "goog-b"),
            _mapping(cik, "goog:CapitalClassCMember", "goog"),
        ],
        equivalences=[_eq("googl", "goog", "1"), _eq("goog-b", "goog", "1")],
        base="goog",
    )
    assert result.status == "ok"
    assert result.value == Decimal("12294000000")  # (5888 + 827 + 5579) × 10^6


def test_end_to_end_f22_counter_example_foreign_class_fact_blocks(store):
    # BRK fixture plus one class fact of a context with a deviating scheme spelling
    doc = _fixture("brk_class_ab.htm")
    foreign_context = (
        '<xbrli:context id="C_foreign"><xbrli:entity><xbrli:identifier '
        'scheme="http://www.sec.gov/CIK/">0001067983</xbrli:identifier><xbrli:segment>'
        '<xbrldi:explicitMember dimension="us-gaap:StatementClassOfStockAxis">'
        "us-gaap:CommonClassBMember</xbrldi:explicitMember></xbrli:segment></xbrli:entity>"
        "<xbrli:period><xbrli:instant>2026-10-28</xbrli:instant></xbrli:period></xbrli:context>"
    )
    foreign_fact = (
        '<ix:nonFraction id="F_X" contextRef="C_foreign" '
        'name="dei:EntityCommonStockSharesOutstanding" unitRef="U_shares" decimals="INF" '
        'format="ixt:num-dot-decimal">7</ix:nonFraction>'
    )
    doc = doc.replace("<xbrli:unit ", foreign_context + "<xbrli:unit ", 1).replace(
        "</table>", f"</table><p>{foreign_fact}</p>", 1
    )
    extraction = parse_share_class_counts(doc, accession=BRK_ACCESSION, cik=BRK_CIK)
    store.write_batch(
        [
            extraction,
            _mapping(BRK_CIK, A, "brk-a"),
            _mapping(BRK_CIK, B, "brk-b"),
            _eq("brk-a", "brk-b", "1500"),
        ]
    )
    stored = store.extractions(BRK_CIK)[0].item
    assert [(s.fact_id, s.class_status) for s in stored.skipped] == [("F_X", "class")]
    result = stored_economic_share_count(
        store, cik=BRK_CIK, day=DAY, as_of=AFTER, base_security_id="brk-b"
    )
    assert (result.status, result.reason_code) == ("not_assessable", "skipped_class_fact")


# --- composition: which stored filing, which as-of -------------------------------------------


def _two_class(accession: str, instant: date, a: str, b: str) -> ShareCountExtraction:
    return _extraction(
        accession=accession,
        cik=BRK_CIK,
        counts=(_count(A, "fa", a, instant=instant), _count(B, "fb", b, instant=instant)),
    )


def _brk_reference(store: ShareClassStore) -> None:
    store.write_batch(
        [
            _mapping(BRK_CIK, A, "brk-a"),
            _mapping(BRK_CIK, B, "brk-b"),
            _eq("brk-a", "brk-b", "1500"),
        ]
    )


def test_latest_instant_not_after_day_is_used(store):
    _brk_reference(store)
    store.write_batch(
        [
            _two_class("0001067983-26-000001", date(2026, 7, 20), "1", "1"),
            _two_class("0001067983-26-000002", date(2026, 10, 28), "2", "3"),
            _two_class("0001067983-26-000003", date(2027, 1, 30), "4", "4"),
        ]
    )
    result = stored_economic_share_count(
        store, cik=BRK_CIK, day=DAY, as_of=AFTER, base_security_id="brk-b"
    )
    assert result.status == "ok"
    assert result.value == Decimal("3003")  # 2 × 1500 + 3
    assert result.instant == date(2026, 10, 28)
    earlier = stored_economic_share_count(
        store, cik=BRK_CIK, day=date(2026, 8, 1), as_of=AFTER, base_security_id="brk-b"
    )
    assert earlier.value == Decimal("1501")  # 1 × 1500 + 1


def test_as_of_hides_later_recorded_filing_and_reference_data(store, clock):
    _brk_reference(store)
    store.put(_two_class("0001067983-26-000001", date(2026, 7, 20), "1", "1"))
    clock.now = T1
    store.put(_two_class("0001067983-26-000002", date(2026, 10, 28), "2", "3"))
    at_t0 = stored_economic_share_count(
        store, cik=BRK_CIK, day=DAY, as_of=T0, base_security_id="brk-b"
    )
    assert (at_t0.status, at_t0.value) == ("ok", Decimal("1501"))
    at_t1 = stored_economic_share_count(
        store, cik=BRK_CIK, day=DAY, as_of=T1, base_security_id="brk-b"
    )
    assert at_t1.value == Decimal("3003")
    before = stored_economic_share_count(
        store, cik=BRK_CIK, day=DAY, as_of=T0 - timedelta(seconds=1), base_security_id="brk-b"
    )
    assert (before.status, before.reason_code) == ("not_assessable", "no_count")


@pytest.mark.parametrize("newest_counts", [(_count(A, "fa", "2"),), ()])
def test_newest_filing_with_conflict_blocks_instead_of_falling_back(store, newest_counts):
    # also when the newest filing has no usable count at all (only the conflict is dated)
    _brk_reference(store)
    conflicted = _extraction(
        accession="0001067983-26-000002",
        cik=BRK_CIK,
        counts=newest_counts,
        conflicts=(
            ShareCountConflict(
                concept="dei:EntityCommonStockSharesOutstanding",
                class_member=B,
                instant=date(2026, 10, 28),
                fact_ids=("f1", "f2"),
                values=(Decimal("3"), Decimal("4")),
            ),
        ),
        class_members=(A, B),
    )
    store.write_batch([_two_class("0001067983-26-000001", date(2026, 7, 20), "1", "1"), conflicted])
    result = stored_economic_share_count(
        store, cik=BRK_CIK, day=DAY, as_of=AFTER, base_security_id="brk-b"
    )
    assert (result.status, result.reason_code) == ("not_assessable", "conflict")


def test_two_filings_same_instant_different_values_are_ambiguous(store):
    _brk_reference(store)
    store.write_batch(
        [
            _two_class("0001067983-26-000001", date(2026, 10, 28), "2", "3"),
            _two_class("0001067983-26-000002", date(2026, 10, 28), "2", "4"),
        ]
    )
    result = stored_economic_share_count(
        store, cik=BRK_CIK, day=DAY, as_of=AFTER, base_security_id="brk-b"
    )
    assert (result.status, result.reason_code) == ("not_assessable", "ambiguous")
    assert result.reason is not None and "0001067983-26-000002" in result.reason


def test_ambiguous_result_carries_united_class_members_and_instant(store):
    """M2.15b2b (E116): ambiguous must not hide the class dimension; the quality lock reads
    the united class members of all filings on that date (accession order)."""
    _brk_reference(store)
    other = _extraction(
        accession="0001067983-26-000002",
        cik=BRK_CIK,
        counts=(_count(A, "fa", "2"),),
        class_members=(A, "x:CommonClassCMember"),
    )
    store.write_batch([_two_class("0001067983-26-000001", date(2026, 10, 28), "2", "3"), other])
    result = stored_economic_share_count(
        store, cik=BRK_CIK, day=DAY, as_of=AFTER, base_security_id="brk-b"
    )
    assert (result.status, result.reason_code) == ("not_assessable", "ambiguous")
    assert result.class_members == (A, B, "x:CommonClassCMember")
    assert result.document_instant == date(2026, 10, 28)
    assert result.accession is None


def test_two_filings_same_instant_same_result_are_ok(store):
    _brk_reference(store)
    store.write_batch(
        [
            _two_class("0001067983-26-000001", date(2026, 10, 28), "2", "3"),
            _two_class("0001067983-26-000002", date(2026, 10, 28), "2", "3"),
        ]
    )
    result = stored_economic_share_count(
        store, cik=BRK_CIK, day=DAY, as_of=AFTER, base_security_id="brk-b"
    )
    assert (result.status, result.value) == ("ok", Decimal("3003"))


def test_composition_requires_aware_as_of(store):
    with pytest.raises(ValueError):
        stored_economic_share_count(
            store, cik=BRK_CIK, day=DAY, as_of=datetime(2026, 12, 1), base_security_id="brk-b"
        )


# --- fix-1: review 1 (B1 model-invalid but CHECK-valid fields, H1 blocking dates only) -------

_SHA = "a" * 64
_FORGED_EVIDENCE = [
    # official form complete (passes the database CHECK), but invalid for the contract
    {"accession": BRK_ACCESSION, "excerpt": "xxxxx", "document_sha256": _SHA},  # < 20 chars
    {"accession": BRK_ACCESSION, "excerpt": "x" * 30, "document_sha256": "zz"},  # bad hash
    {"accession": "not-an-accession", "excerpt": "x" * 30, "document_sha256": _SHA},
]


@pytest.mark.parametrize("fields", _FORGED_EVIDENCE)
def test_model_invalid_evidence_passing_check_is_rejected(store, fields):
    forged = ShareEvidence.model_construct(origin="official_filing", note=None, **fields)
    for model in (
        ShareClassMapping.model_construct(
            cik=BRK_CIK,
            class_member=A,
            security_id="brk-a",
            valid_from=date(2000, 1, 1),
            valid_to=None,
            evidence=forged,
        ),
        ShareClassEquivalence.model_construct(
            security_id="brk-a",
            base_security_id="brk-b",
            ratio=Decimal("1500"),
            valid_from=date(2000, 1, 1),
            valid_to=None,
            evidence=forged,
        ),
    ):
        with pytest.raises(StorageError):
            store.write_batch([_mapping(BRK_CIK, B, "brk-b"), model])
    assert store.mappings(BRK_CIK) == ()
    assert store.equivalences() == ()


@pytest.mark.parametrize(
    "count_changes",
    [
        {"value": Decimal("NaN")},
        {"value": Decimal("Infinity")},
        {"fact_id": " "},
        {"unit": "USD"},
    ],
)
def test_extraction_with_model_invalid_nested_count_is_rejected(store, writer, count_changes):
    valid = _count(A, "fa", "5")
    nested = ShareClassCount.model_construct(**(valid.model_dump() | count_changes))
    extraction = ShareCountExtraction.model_construct(
        version=SHARES_VERSION,
        accession=BRK_ACCESSION,
        cik=BRK_CIK,
        counts=(nested,),
        skipped=(),
        conflicts=(),
        class_members=(A,),
    )
    with pytest.raises(StorageError):
        store.write_batch([_mapping(BRK_CIK, B, "brk-b"), extraction])
    assert store.extractions(BRK_CIK) == ()
    assert store.mappings(BRK_CIK) == ()
    with writer._cursor() as db:
        rows = db.execute("SELECT count(*) FROM share_class_count").fetchone()
    assert rows == (0,)


def test_extraction_with_model_invalid_accession_is_rejected(store):
    extraction = ShareCountExtraction.model_construct(
        version=SHARES_VERSION,
        accession="0001193125-26-45241",  # one digit short
        cik=BRK_CIK,
        counts=(_count(A, "fa", "5"),),
        skipped=(),
        conflicts=(),
        class_members=(A,),
    )
    with pytest.raises(StorageError):
        store.put(extraction)
    assert store.extractions(BRK_CIK) == ()


def _skip(status: str, instant: date, reason_code: str = "extra_dimension") -> SkippedFact:
    return SkippedFact.model_validate(
        {
            "fact_id": "fs",
            "concept": "dei:EntityCommonStockSharesOutstanding",
            "context_id": "cs",
            "reason_code": reason_code,
            "reason": "Testgrund",
            "class_status": status,
            "class_member": A if status == "class" else None,
            "instant": instant,
        }
    )


@pytest.mark.parametrize(
    ("status", "reason_code"),
    [("no_class", "extra_dimension"), ("other_entity", "entity_mismatch")],
)
def test_non_blocking_skipped_fact_after_day_does_not_discard_filing(store, status, reason_code):
    # counts 15.08., non-blocking skipped fact 20.08., day 16.08. → this filing, ok
    _brk_reference(store)
    older = _two_class("0001067983-26-000001", date(2026, 5, 1), "1", "1")
    newer = _two_class("0001067983-26-000002", date(2026, 8, 15), "2", "3").model_copy(
        update={"skipped": (_skip(status, date(2026, 8, 20), reason_code),)}
    )
    store.write_batch([older, newer])
    result = stored_economic_share_count(
        store, cik=BRK_CIK, day=date(2026, 8, 16), as_of=AFTER, base_security_id="brk-b"
    )
    assert (result.status, result.value, result.instant) == (
        "ok",
        Decimal("3003"),
        date(2026, 8, 15),
    )


@pytest.mark.parametrize("status", ["class", "class_like", "unknown"])
def test_blocking_skipped_fact_after_day_still_dates_the_filing(store, status):
    # a blocking skipped fact dated after day makes the filing later than day: older one used
    _brk_reference(store)
    older = _two_class("0001067983-26-000001", date(2026, 5, 1), "1", "1")
    newer = _two_class("0001067983-26-000002", date(2026, 8, 15), "2", "3").model_copy(
        update={"skipped": (_skip(status, date(2026, 8, 20)),)}
    )
    store.write_batch([older, newer])
    result = stored_economic_share_count(
        store, cik=BRK_CIK, day=date(2026, 8, 16), as_of=AFTER, base_security_id="brk-b"
    )
    assert (result.status, result.value) == ("ok", Decimal("1501"))


@pytest.mark.parametrize(
    "skip_in", [None, "0000123456-26-000001", "0000123456-26-000002"], ids=["none", "1", "2"]
)
def test_same_result_on_same_date_keeps_class_information_of_all_filings(store, skip_in):
    """M2.15b2c B1 (review-2 M2.15b2b): two filings on 2026-10-28 both count only A = 480,476;
    one of them additionally skips a class-like fact (2026-09-30). The class information must
    survive regardless of the accession order, so the classless 480,476 on 2026-11-05 (one
    class only) is locked. Gegenprobe without skip: unchanged single-class result, valued."""
    from research.normalization import normalize
    from research.quality import evaluate
    from tests.unit.normalization.test_share_classes import _base_facts, _shares_fact

    cik = "0000123456"
    skip = SkippedFact(
        fact_id="fs",
        concept="dei:EntityCommonStockSharesOutstanding",
        context_id="c-fs",
        reason_code="unresolved_prefix",
        reason="Präfix nicht gebunden",
        class_status="class_like",
        instant=date(2026, 9, 30),
    )
    store.write_batch(
        [
            _mapping(cik, A, "x-0"),
            *(
                _extraction(
                    accession=accession,
                    cik=cik,
                    counts=(_count(A, "fa", "480476"),),
                    skipped=(skip,) if accession == skip_in else (),
                )
                for accession in ("0000123456-26-000001", "0000123456-26-000002")
            ),
        ]
    )
    result = stored_economic_share_count(
        store, cik=cik, day=DAY, as_of=AFTER, base_security_id="x-0"
    )
    assert (result.status, result.value) == ("ok", Decimal("480476"))
    assert result.class_members == (A,)
    assert result.class_like_skipped == (("fs",) if skip_in else ())
    facts = [*_base_facts(), _shares_fact("480476", date(2026, 11, 5))]
    quality = evaluate(normalize(facts, date(2026, 11, 10), share_counts=(result,)))
    locked = any(
        "share_classes" in r and "2026-11-05" in r
        for r in quality.blocking_reasons
        if "shares_outstanding" in r
    )
    assert locked is (skip_in is not None)


@pytest.mark.parametrize(
    ("members", "mapped", "expected_members", "expected_locked"),
    [
        ((A,), True, (A, B), True),  # filing counts only A, B is mapped
        ((A, None), True, (A, B), True),  # A plus a value without dimension
        ((None,), True, (A, B), True),  # only a value without dimension, two mappings
        ((None,), False, (), False),  # Gegenprobe: no valid mapping stays single-class
    ],
    ids=["only-a", "a-plus-total", "only-total", "no-mapping"],
)
def test_mapping_mismatch_keeps_classes_of_valid_mappings(
    store, members, mapped, expected_members, expected_locked
):
    """M2.15b2c fix-1 B1 (review-1): BRK mappings A → brk-a and B → brk-b (ratio 1500); the
    filing omits B or tags it without dimension. mapping_mismatch must carry the classes of the
    valid mappings so the classless 480,476 on 2026-11-05 (Class A only) is locked."""
    from research.normalization import normalize
    from research.quality import evaluate
    from tests.unit.normalization.test_share_classes import _base_facts, _shares_fact

    if mapped:
        _brk_reference(store)
    store.put(
        _extraction(
            accession="0001067983-26-000001",
            cik=BRK_CIK,
            counts=tuple(_count(m, f"f{i}", "480476") for i, m in enumerate(members)),
        )
    )
    result = stored_economic_share_count(
        store, cik=BRK_CIK, day=DAY, as_of=AFTER, base_security_id="brk-b"
    )
    assert (result.status, result.reason_code) == ("not_assessable", "mapping_mismatch")
    assert set(result.class_members) == set(expected_members)
    facts = [*_base_facts(), _shares_fact("480476", date(2026, 11, 5))]
    quality = evaluate(normalize(facts, date(2026, 11, 10), share_counts=(result,)))
    locked = any(
        "share_classes" in r and "2026-11-05" in r
        for r in quality.blocking_reasons
        if "shares_outstanding" in r
    )
    assert locked is expected_locked
