"""Hand specified prices and expectations; all sockets are forbidden."""

import json
import os
import socket
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from research.domain import PriceBasis, Security, TickerAssignment
from research.providers.yahoo import (
    PriceError,
    PriceIngestService,
    PriceResponse,
    RateLimiter,
    YahooPriceSource,
    parse_history,
    plausibility,
    split_ratio,
)
from research.storage import DuckDBRepository, RawArchive, WriterService

FIXTURES = Path(__file__).parents[3] / "fixtures/yahoo"
NOW = datetime(2025, 1, 10, 15, tzinfo=UTC)
SECURITY = Security(
    id="security", company_id="company", share_class="common", trading_currency="USD"
)
ASSIGNMENT = TickerAssignment(
    security_id="security", ticker="MSFT", exchange="NMS", valid_from=date(2000, 1, 1)
)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network forbidden")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)


def response(name="week", metadata="us"):
    return PriceResponse(
        body=(FIXTURES / f"{name}.csv").read_bytes(),
        metadata=json.loads((FIXTURES / "metadata.json").read_text())[metadata],
        library_version="1.8.0",
    )


class FakeSource:
    def __init__(self, value=None):
        self.value = value or response()
        self.calls = []
        self.errors = []

    def history(self, ticker, start, end):
        self.calls.append(("history", ticker, start, end))
        if self.errors:
            raise self.errors.pop(0)
        return self.value

    def splits(self, ticker, start, end):
        self.calls.append(("splits", ticker, start, end))
        return self.value

    def dividends(self, ticker, start, end):
        self.calls.append(("dividends", ticker, start, end))
        return self.value


class Clock:
    def __init__(self):
        self.time = 0.0
        self.sleeps = []

    def now(self):
        return self.time

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.time += seconds


@pytest.fixture
def setup(tmp_path):
    clock = Clock()
    with WriterService(tmp_path / "prices.duckdb") as writer:
        repo = DuckDBRepository(writer)
        source = FakeSource()
        archive = RawArchive(tmp_path / "archive")
        service = PriceIngestService(
            source,
            repo,
            archive,
            assignment=ASSIGNMENT,
            now=lambda: NOW,
            limiter=RateLimiter(monotonic=clock.now, sleep=clock.sleep),
        )
        yield service, source, repo, archive, clock


def test_week_bases_rounding_provenance_archive_and_idempotence(setup):
    service, source, repo, archive, clock = setup
    result = service.update(SECURITY)
    raw = repo.prices("security", basis=PriceBasis.UNADJUSTED)
    adjusted = repo.prices("security", basis=PriceBasis.SPLIT_AND_DIVIDEND_ADJUSTED)
    assert len(raw) == len(adjusted) == 5
    assert raw[0].open == Decimal("100.123456")  # half even, hand expectation
    assert raw[0].close == Decimal("102")
    assert adjusted[0].close == Decimal("100")
    assert adjusted[0].open is adjusted[0].high is adjusted[0].low is adjusted[0].volume is None
    assert raw[-1].delayed is True and raw[0].delayed is False
    assert raw[0].volume == 1000
    assert raw[0].provenance.original_field == "Open,High,Low,Close,Volume"
    assert adjusted[0].provenance.original_field == "Adj Close"
    assert source.calls[0][2:] == (date(2015, 1, 10), date(2025, 1, 11))
    assert len(result.snapshots) == 3
    for snapshot in result.snapshots:
        envelope = json.loads(archive.read(snapshot))
        assert envelope["response"] == response().body.decode()
        assert envelope["source"] == "Yahoo via yfinance, inoffiziell"
        assert snapshot.library_version == "1.8.0"
        assert snapshot.fetched_at == NOW
    actions = repo.corporate_actions("security")
    assert len(actions) == 1 and actions[0].dividend == Decimal("0.5")
    assert actions[0].provenance.original_field == "Dividends"
    second = service.update(SECURITY)
    assert len(repo.prices("security", basis=PriceBasis.UNADJUSTED)) == 5
    assert len(repo.corporate_actions("security")) == 1
    history = repo.price_revisions("security", date(2025, 1, 10), basis=PriceBasis.UNADJUSTED)
    assert len(history) == 2
    assert history[-1].provenance.snapshot_id == second.snapshots[0].id
    assert source.calls[3][2] == date(2024, 12, 27)  # 10 weekdays before Jan 10
    assert clock.time >= 5


def test_revision_preserves_old_adjusted_close_and_uses_one_batch(setup, monkeypatch):
    service, source, repo, archive, clock = setup
    calls = []
    write = repo.write_batch
    monkeypatch.setattr(repo, "write_batch", lambda models: (calls.append(1), write(models)))
    original = service.update(SECURITY)
    source.value = response("revision")
    service.now = lambda: NOW + timedelta(days=1)
    revised = service.update(SECURITY)
    source.value = response()
    service.now = lambda: NOW + timedelta(days=2)
    returned = service.update(SECURITY)
    assert len(calls) == 3
    basis = PriceBasis.SPLIT_AND_DIVIDEND_ADJUSTED
    adjusted = repo.price_revisions("security", date(2025, 1, 10), basis=basis)
    assert [p.close for p in adjusted] == [
        Decimal("104"),
        Decimal("103.5"),
        Decimal("104"),
    ]
    assert [p.provenance.snapshot_id for p in adjusted] == [
        original.snapshots[0].id,
        revised.snapshots[0].id,
        returned.snapshots[0].id,
    ]
    assert repo.prices("security", basis=basis)[-1] == adjusted[-1]
    assert repo.prices_as_of("security", NOW + timedelta(days=1), basis=basis)[-1] == adjusted[1]


def test_splits_nan_eur_and_exchange_date(setup):
    service, source, repo, archive, clock = setup
    source.value = response("edge", "europe")
    service.update(SECURITY)
    bars = repo.prices("security", basis=PriceBasis.UNADJUSTED)
    assert bars[0].trading_day == date(2025, 1, 7)  # UTC Jan 6, Berlin Jan 7
    assert bars[0].currency == "EUR"
    assert bars[-1].close is bars[-1].volume is None
    actions = repo.corporate_actions("security")
    assert [(a.split_numerator, a.split_denominator) for a in actions] == [(2, 1), (3, 2), (1, 10)]
    assert actions[1].provenance.original_field == "Stock Splits"


@pytest.mark.parametrize("value,expected", [(2.0, (2, 1)), (1.5, (3, 2)), (0.1, (1, 10))])
def test_exact_split(value, expected):
    assert split_ratio(value) == expected


@pytest.mark.parametrize("value", [float("nan"), float("inf"), 0, -1, "garbage", True])
def test_invalid_split(value):
    with pytest.raises(PriceError):
        split_ratio(value)


@pytest.mark.parametrize("value", [0.3333333, "1001", "0.0001"])
def test_split_must_be_a_simple_exact_fraction(value):
    with pytest.raises(PriceError):
        split_ratio(value)


def test_split_limit_configurable_and_applied_after_reduction(setup):
    assert split_ratio("1500/1000", max_component=3) == (3, 2)
    assert split_ratio("1001", max_component=1001) == (1001, 1)
    with pytest.raises(PriceError):
        split_ratio(1.5, max_component=2)
    service, source, repo, archive, clock = setup
    source.value = response("edge", "europe")
    service.split_max_component = 2
    with pytest.raises(PriceError):
        service.update(SECURITY)
    assert repo.corporate_actions("security") == ()


def test_missing_currency_archived_without_partial_prices(setup):
    service, source, repo, archive, clock = setup
    source.value = response(metadata="missing_currency")
    result = service.update(SECURITY)
    assert result.gaps == ("missing_currency",)
    assert len(repo.snapshots()) == 3
    assert repo.prices("security", basis=PriceBasis.UNADJUSTED) == ()


def test_retry_limit_cooldown_and_sanitized_errors(setup):
    service, source, repo, archive, clock = setup
    source.errors = [ConnectionError("private value"), ConnectionError("private value")]
    with pytest.raises(PriceError, match="ConnectionError") as caught:
        service.update(SECURITY)
    assert "private value" not in str(caught.value)
    assert caught.value.__context__ is None
    assert len(source.calls) == 2 and clock.time >= 30
    assert not repo.snapshots()


def test_retry_once_success_and_explicit_start(setup):
    service, source, repo, archive, clock = setup
    source.errors = [TimeoutError("hidden")]
    service.update(SECURITY, start=date(2025, 1, 6))
    assert len(source.calls) == 4
    assert source.calls[0][2] == date(2025, 1, 6)
    assert clock.time >= 32


def test_pure_plausibility(setup):
    service, source, repo, archive, clock = setup
    service.update(SECURITY)
    bar = repo.prices("security", basis=PriceBasis.UNADJUSTED)[0]
    bad = bar.model_copy(
        update={"high": Decimal("1"), "low": Decimal("200"), "close": Decimal("0")}
    )
    codes = {w.code for w in plausibility([bad], [])}
    assert codes == {"high_below_body", "low_above_body", "nonpositive_price"}
    jump = bar.model_copy(
        update={"trading_day": date(2025, 1, 17), "close": Decimal("153"), "high": Decimal("154")}
    )
    assert {w.code for w in plausibility([bar, jump], [])} == {"gap", "jump"}
    action = repo.corporate_actions("security")[0].model_copy(
        update={"kind": "split", "ex_date": jump.trading_day}
    )
    assert {w.code for w in plausibility([bar, jump], [action])} == {"gap"}
    assert bad.close == 0


@pytest.mark.parametrize("volume", ["-1", "1.5", "inf"])
def test_invalid_volume_is_error(setup, volume):
    service, source, repo, archive, clock = setup
    source.value = PriceResponse(
        body=response().body.replace(b",1000,", f",{volume},".encode()),
        metadata=response().metadata,
        library_version="1.8.0",
    )
    with pytest.raises(PriceError, match="volume"):
        service.update(SECURITY)
    assert not repo.prices("security", basis=PriceBasis.UNADJUSTED)
    assert len(repo.snapshots()) == 3


def test_partial_fetch_failure_keeps_received_snapshot(setup, monkeypatch):
    service, source, repo, archive, clock = setup

    def fail(*args):
        raise ValueError("private value")

    monkeypatch.setattr(source, "splits", fail)
    with pytest.raises(PriceError, match="ValueError"):
        service.update(SECURITY)
    assert len(repo.snapshots()) == 1
    assert json.loads(archive.read(repo.snapshots()[0]))["response"] == response().body.decode()
    assert not repo.prices("security", basis=PriceBasis.UNADJUSTED)


def test_import_does_not_load_yfinance():
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; import research.providers.yahoo; assert 'yfinance' not in sys.modules",
        ],
        env=dict(os.environ, PYTHONPATH="src"),
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0
    assert YahooPriceSource is not None and parse_history is not None


@pytest.mark.parametrize("line_ending", [b"\n", b"\r\n"], ids=["lf", "crlf"])
def test_overlap_uses_observed_sessions_over_weekday_estimates(setup, line_ending):
    service, source, repo, archive, clock = setup
    # Jan 8 absent: the two previous observed sessions before Jan 10 are Jan 7/9.
    body = line_ending.join(response().body.splitlines()) + line_ending
    absent_row = b"2025-01-08T00:00:00-05:00,103,105,102,104,102,1200,0.5,0"
    lines = body.splitlines()
    assert lines.count(absent_row) == 1
    source.value = PriceResponse(
        line_ending.join(line for line in lines if line != absent_row) + line_ending,
        response().metadata,
        "1.8.0",
    )
    service.overlap_days = 2
    service.update(SECURITY)
    service.update(SECURITY)
    assert source.calls[3][2] == date(2025, 1, 7)


def test_holiday_calendar_for_overlap_and_gap_threshold(setup):
    service, source, repo, archive, clock = setup
    holiday = date(2025, 1, 8)
    service.is_trading_day = lambda day: day.weekday() < 5 and day != holiday
    service.overlap_days = 5
    service.update(SECURITY)
    service.update(SECURITY)
    assert source.calls[3][2] == date(2025, 1, 2)
    bar = repo.prices("security", basis=PriceBasis.UNADJUSTED)[0]
    last = bar.model_copy(update={"trading_day": date(2025, 1, 15)})
    assert {w.code for w in plausibility([bar, last], [])} == {"gap"}
    assert plausibility([bar, last], [], is_trading_day=service.is_trading_day) == ()
