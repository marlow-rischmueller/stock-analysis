"""M2.14b3: upgrade, write contract and independently computed visibility."""

import random
from datetime import UTC, date, datetime, timedelta, timezone
from itertools import count
from shutil import copyfile

import duckdb
import pytest

from research.domain import Company, Security, TickerAssignment
from research.storage import DuckDBRepository, StorageError, WriterService

from .test_identity_recorded_storage import BRIDGE, LINK, MIGRATIONS, NEW, TICKER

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


_COMPANY_FIELDS = {
    "id": "different-company",
    "name": "Later name",
    "cik": "0000000009",
    "reporting_currency": "EUR",
    "lei": "5493001KJTIIGC8Y1R12",
    "sector": "Technology",
}
_SECURITY_FIELDS = {
    "id": "different-security",
    "company_id": "different-company",
    "share_class": "preferred",
    "trading_currency": "EUR",
    "isin": "US5949181045",
    "mic": "XNAS",
}


@pytest.mark.parametrize(
    "model_type,field,value",
    [
        pytest.param(model_type, field, value, id=f"{model_type.__name__}-{field}")
        for model_type, fields in ((Company, _COMPANY_FIELDS), (Security, _SECURITY_FIELDS))
        for field, value in fields.items()
    ],
)
@pytest.mark.parametrize("method", ["put", "write_batch"])
def test_capture_time_and_immutable_repeats(tmp_path, model_type, field, value, method):
    # E49/E76: immutable input rows and their first capture time survive every retry.
    # With a changed internal ID, the unchanged unique CIK/ISIN still identifies the row.
    assert _COMPANY_FIELDS.keys() == Company.model_fields.keys()
    assert _SECURITY_FIELDS.keys() == Security.model_fields.keys()
    company = _company(0)
    security = Security(
        id="s-0",
        company_id=company.id,
        share_class="common",
        trading_currency="USD",
        isin="US0378331005",
        mic="XNYS",
    )
    model = company if model_type is Company else security
    changed = model_type.model_validate(model.model_dump() | {field: value})
    assert changed != model
    table = "company" if model_type is Company else "security"
    stamps = iter([STAMP.astimezone(timezone(timedelta(hours=-5))), STAMP + SECOND, STAMP + SECOND])
    with WriterService(tmp_path / "write.duckdb") as writer:
        repo = DuckDBRepository(writer, clock=lambda: next(stamps))
        marker = _company(1)
        write = repo.put if method == "put" else lambda item: repo.write_batch([item])
        write(model)
        write(model)
        with pytest.raises(StorageError, match="transaction rolled back"):
            if method == "write_batch":
                repo.write_batch([marker, changed])
            else:
                repo.put(changed)
        with writer._cursor() as db:
            assert db.execute(f"SELECT recorded_at FROM {table}").fetchall() == [(STAMP,)]
        if model_type is Company:
            assert repo.companies(as_of=STAMP) == (model,)
            assert repo.companies() == (model,)
        else:
            assert repo.securities(company.id, as_of=STAMP) == (model,)
            assert repo.securities(company.id) == (model,)
            assert repo.companies() == ()


@pytest.mark.parametrize(
    "field,value",
    [
        ("ticker", "ALT"),
        ("exchange", "XNAS"),
        ("valid_from", date(2027, 1, 1)),
        ("security_id", "other-security"),
        ("valid_to", date(2026, 9, 1)),
    ],
)
def test_ticker_assignment_keys_and_immutable_payload(tmp_path, field, value):
    # Ticker and exchange belong to the independently versioned assignment (0009).
    # An unoccupied key is a new row; a conflicting payload for an occupied key fails.
    changed = TickerAssignment.model_validate(TICKER.model_dump() | {field: value})
    # Moving only the start of this open-ended assignment would overlap its old interval.
    new_key = field in {"ticker", "exchange"}
    ticks = count()
    with WriterService(tmp_path / "ticker.duckdb") as writer:
        repo = DuckDBRepository(writer, clock=lambda: STAMP + next(ticks) * SECOND)
        repo.put(TICKER)
        repo.put(TICKER)
        lookup = (changed.ticker, changed.exchange)
        if new_key:
            repo.put(changed)
            assert changed not in repo.ticker_assignments(*lookup, as_of=STAMP)
            assert changed in repo.ticker_assignments(*lookup, as_of=STAMP + 2 * SECOND)
            conflict = changed.model_copy(update={"security_id": "other-security"})
        else:
            conflict = changed
        marker = _company(1)
        with pytest.raises(StorageError, match="transaction rolled back"):
            repo.write_batch([marker, conflict])
        assert repo.ticker_assignments(TICKER.ticker, TICKER.exchange, as_of=STAMP) == (TICKER,)
        expected = {TICKER: STAMP, changed: STAMP + 2 * SECOND} if new_key else {TICKER: STAMP}
        assert repo.identity_recorded_at([TICKER, changed, conflict]) == expected
        assert repo.companies() == ()


def test_batch_uses_one_instant_and_rolls_back_on_conflict(tmp_path):
    company = _company(0)
    security = _security(0, company)
    other = _company(1)
    ticks = count()
    identity = [NEW, TICKER, BRIDGE, LINK]
    with WriterService(tmp_path / "batch.duckdb") as writer:
        repo = DuckDBRepository(writer, clock=lambda: STAMP + next(ticks) * SECOND)
        # E76: commit of one batch is a single capture event across 0009 and 0010.
        repo.write_batch([company, NEW, security, TICKER, BRIDGE, LINK])
        assert next(ticks) == 1
        with writer._cursor() as db:
            assert db.execute("SELECT recorded_at FROM company").fetchall() == [(STAMP,)]
            assert db.execute("SELECT recorded_at FROM security").fetchall() == [(STAMP,)]
        assert repo.identity_recorded_at(identity) == dict.fromkeys(identity, STAMP)
        with pytest.raises(StorageError, match="transaction rolled back"):
            repo.write_batch([other, company.model_copy(update={"name": "Later name"})])
        assert repo.companies(as_of=STAMP) == (company,)
        assert repo.securities(company.id, as_of=STAMP) == (security,)
        assert repo.companies() == (company,)


@pytest.mark.parametrize("microsecond", [123456, 987654])
@pytest.mark.parametrize(
    "zone", [UTC, timezone(timedelta(hours=5, minutes=45))], ids=["utc", "offset"]
)
def test_batch_preserves_capture_time_to_the_microsecond(tmp_path, microsecond, zone):
    # E76/E114: capture time is an instant. Rounding in either direction would move
    # the visibility boundary. Fractions below and above half cover both roundings.
    captured = STAMP.replace(microsecond=microsecond)
    just_before = captured - timedelta(microseconds=1)
    company = Company(id=NEW.issuer_id, name="Issuer", cik=NEW.cik, reporting_currency="USD")
    security = Security(
        id=TICKER.security_id, company_id=company.id, share_class="common", trading_currency="USD"
    )
    identity = [NEW, TICKER, BRIDGE, LINK]
    with WriterService(tmp_path / "microseconds.duckdb") as writer:
        repo = DuckDBRepository(writer, clock=lambda: captured.astimezone(zone))
        repo.write_batch([company, security, *identity])
        with writer._cursor() as db:
            for table in (
                "company",
                "security",
                "issuer_cik_link",
                "ticker_assignment",
                "history_continuity",
                "company_link",
            ):
                assert db.execute(f"SELECT recorded_at FROM {table}").fetchall() == [(captured,)], (
                    table
                )
        assert repo.identity_recorded_at(identity) == dict.fromkeys(identity, captured)
        for cutoff, visible in ((just_before, False), (captured, True)):
            assert repo.companies(as_of=cutoff) == ((company,) if visible else ())
            assert repo.securities(company.id, as_of=cutoff) == ((security,) if visible else ())
            assert repo.issuer_cik_links(NEW.issuer_id, as_of=cutoff) == ((NEW,) if visible else ())
            assert repo.issuer_cik_links_for_cik(NEW.cik, as_of=cutoff) == (
                (NEW,) if visible else ()
            )
            assert repo.ticker_assignments(TICKER.ticker, TICKER.exchange, as_of=cutoff) == (
                (TICKER,) if visible else ()
            )
            assert repo.history_continuity(BRIDGE.from_issuer_id, as_of=cutoff) == (
                (BRIDGE,) if visible else ()
            )
            assert repo.company_links(LINK.successor_id, as_of=cutoff) == (
                (LINK,) if visible else ()
            )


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
