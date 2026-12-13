"""Independent observation history, including reversions and upgrade from schema 1."""

from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from shutil import copyfile

import duckdb
import pytest

from research.domain import CorporateAction, PriceBar, PriceBasis, Provenance
from research.storage import DuckDBRepository, StorageError, WriterService

DAY = date(2025, 1, 10)
FIRST = datetime(2025, 1, 11, 12, tzinfo=UTC)
BASIS = PriceBasis.SPLIT_AND_DIVIDEND_ADJUSTED


def origin(index):
    return Provenance(
        snapshot_id=f"snapshot-{index}",
        provider="yfinance",
        original_field="Adj Close",
        retrieved_at=FIRST + timedelta(days=index),
    )


def price(index, value="104", **changes):
    return PriceBar(
        security_id="security",
        trading_day=DAY,
        close=value,
        price_basis=BASIS,
        currency="USD",
        delayed=False,
        provenance=origin(index),
    ).model_copy(update=changes)


def action(index, value="0.5", kind="cash_dividend"):
    fields = (
        dict(dividend=value, currency="USD")
        if kind == "cash_dividend"
        else dict(split_numerator=int(value), split_denominator=1)
    )
    return CorporateAction(
        security_id="security", ex_date=DAY, kind=kind, provenance=origin(index), **fields
    )


@pytest.mark.parametrize(
    "event_day,retrieval_offset,visible",
    [
        (date(2025, 1, 10), -1, True),
        (date(2025, 1, 10), 1, False),
        (date(2025, 1, 11), -1, True),
        (date(2025, 1, 11), 0, True),
        (date(2025, 1, 11), 1, False),
        (date(2025, 1, 12), -1, False),
        (date(2025, 1, 12), 1, False),
    ],
)
def test_market_observations_require_both_dates_to_be_visible(
    repository, event_day, retrieval_offset, visible
):
    # 02:00 on January 12 in UTC+14 is still noon on January 11 in UTC.
    cutoff = datetime(2025, 1, 12, 2, tzinfo=timezone(timedelta(hours=14)))
    provenance = origin(0).model_copy(
        update={"retrieved_at": FIRST + timedelta(microseconds=retrieval_offset)}
    )
    bar = price(0, trading_day=event_day, provenance=provenance)
    event = action(0).model_copy(update={"ex_date": event_day, "provenance": provenance})
    repository.write_batch([bar, event])

    assert repository.prices("security", basis=BASIS) == (bar,)
    assert repository.corporate_actions("security") == (event,)
    expected = ((bar,), (event,)) if visible else ((), ())
    assert (
        repository.prices_as_of("security", cutoff, basis=BASIS),
        repository.corporate_actions_as_of("security", cutoff),
    ) == expected


def test_price_reversion_current_as_of_revisions_and_same_snapshot_idempotence(repository):
    items = (price(0), price(1, "103.5"), price(2))
    # Commit order must not substitute for retrieval time.
    repository.write_batch([items[2], items[0], items[1], items[2]])
    assert repository.price_revisions("security", DAY, basis=BASIS) == items
    assert repository.prices("security", basis=BASIS) == (items[2],)
    assert repository.prices_as_of("security", FIRST - timedelta(microseconds=1), basis=BASIS) == ()
    for index in range(3):
        cutoff = (FIRST + timedelta(days=index)).astimezone(timezone(timedelta(hours=2)))
        assert repository.prices_as_of("security", cutoff, basis=BASIS) == (items[index],)
    repository.put(items[0])
    assert repository.price_revisions("security", DAY, basis=BASIS) == items
    assert repository.prices("security", basis=BASIS) == (items[2],)


@pytest.mark.parametrize(
    "kind,values", [("cash_dividend", ("0.5", "0.6", "0.5")), ("split", ("2", "3", "2"))]
)
def test_action_reversion_and_as_of(repository, kind, values):
    items = tuple(action(index, value, kind) for index, value in enumerate(values))
    repository.write_batch([items[2], items[0], items[1], items[2]])
    assert repository.corporate_action_revisions("security", DAY, kind=kind) == items
    assert repository.corporate_actions("security") == (items[2],)
    assert repository.corporate_actions_as_of("security", FIRST - timedelta(microseconds=1)) == ()
    for index in range(3):
        assert repository.corporate_actions_as_of("security", FIRST + timedelta(days=index)) == (
            items[index],
        )
    repository.put(items[0])
    assert repository.corporate_action_revisions("security", DAY, kind=kind) == items


def test_equal_values_in_new_snapshots_are_observations_and_ties_are_stable(repository):
    a = price(0)
    b = price(1, provenance=origin(1).model_copy(update={"retrieved_at": FIRST}))
    repository.write_batch([a, b, a])
    assert repository.price_revisions("security", DAY, basis=BASIS) == (a, b)
    assert repository.prices_as_of("security", FIRST, basis=BASIS) == (b,)
    other_basis = price(0, price_basis=PriceBasis.UNADJUSTED)
    other_day = price(0, trading_day=date(2025, 1, 9))
    other_security = price(0, security_id="other")
    repository.write_batch([other_basis, other_day, other_security])
    assert repository.prices("security", basis=BASIS) == (b, other_day)
    assert repository.prices("other", basis=BASIS) == (other_security,)
    assert repository.price_revisions("security", DAY, basis=PriceBasis.UNADJUSTED) == (
        other_basis,
    )


@pytest.mark.parametrize(
    "model,conflict", [(price(0), price(0, "99")), (action(0), action(0, "0.9"))]
)
def test_same_snapshot_conflict_rolls_back_batch(repository, model, conflict):
    repository.put(model)
    with pytest.raises(StorageError):
        repository.write_batch([price(1), conflict])
    assert repository.price_revisions("security", DAY, basis=BASIS) == (
        (model,) if isinstance(model, PriceBar) else ()
    )


def test_observation_queries_validate_cutoff_and_empty_series(repository):
    assert repository.price_revisions("missing", DAY, basis=BASIS) == ()
    assert repository.corporate_action_revisions("missing", DAY, kind="split") == ()
    with pytest.raises(ValueError):
        repository.prices_as_of("security", datetime(2025, 1, 1), basis=BASIS)
    with pytest.raises(ValueError):
        repository.corporate_actions_as_of("security", datetime(2025, 1, 1))
    with pytest.raises(ValueError):
        repository.prices_as_of("security", FIRST, basis="unknown")


def test_upgrade_preserves_legacy_rows_and_their_idempotence(tmp_path):
    migrations = tmp_path / "schema1"
    migrations.mkdir()
    copyfile(
        Path("src/research/storage/migrations/0001_contracts.sql"),
        migrations / "0001_contracts.sql",
    )
    path = tmp_path / "upgrade.duckdb"
    with WriterService(path, migrations_dir=migrations):
        pass
    old_price, old_action = price(0), action(0)
    with duckdb.connect(str(path)) as db:
        db.execute(
            "INSERT INTO price_bar (record_id,security_id,trading_day,close,price_basis,"
            "currency,delayed,provenance) VALUES (?,?,?,?,?,?,?,?)",
            [
                "legacy-price",
                "security",
                DAY,
                "104",
                BASIS.value,
                "USD",
                False,
                old_price.provenance.model_dump_json(),
            ],
        )
        db.execute(
            "INSERT INTO corporate_action (record_id,security_id,ex_date,kind,dividend,"
            "currency,provenance) VALUES (?,?,?,?,?,?,?)",
            [
                "legacy-action",
                "security",
                DAY,
                "cash_dividend",
                "0.5",
                "USD",
                old_action.provenance.model_dump_json(),
            ],
        )
        original_migration = db.execute("SELECT * FROM schema_migrations").fetchall()[0]
    for _ in range(2):
        with WriterService(path) as writer:
            repo = DuckDBRepository(writer)
            repo.write_batch(
                [old_price, old_action, price(1, "103.5"), price(2), action(1), action(2)]
            )
            assert repo.price_revisions("security", DAY, basis=BASIS) == (
                old_price,
                price(1, "103.5"),
                price(2),
            )
            assert repo.corporate_action_revisions("security", DAY, kind="cash_dividend") == (
                old_action,
                action(1),
                action(2),
            )
            assert repo.prices_as_of("security", FIRST, basis=BASIS) == (old_price,)
        with duckdb.connect(str(path), read_only=True) as db:
            history = db.execute("SELECT * FROM schema_migrations ORDER BY version").fetchall()
            assert [row[0] for row in history] == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
            assert history[2][1] == "0003_jobs.sql"
            assert history[3][1] == "0004_job_columns.sql"
            assert history[0] == original_migration
            assert db.execute(
                "SELECT snapshot_id, retrieved_at FROM price_bar WHERE record_id='legacy-price'"
            ).fetchone() == ("snapshot-0", FIRST)
