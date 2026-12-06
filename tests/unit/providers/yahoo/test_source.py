"""Exercise the live implementation with fake modules; never contact Yahoo."""

import socket
import sys
from datetime import date
from types import SimpleNamespace

import pytest

from research.providers.yahoo import PriceError, RateLimiter, YahooPriceSource
from research.providers.yahoo.source import PROCESS_LIMITER, HttpGate


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network forbidden")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)


class Clock:
    def __init__(self):
        self.value = 0.0

    def now(self):
        return self.value

    def sleep(self, seconds):
        self.value += seconds


def test_source_explicit_history_arguments_csv_and_lazy_metadata(monkeypatch, tmp_path):
    calls = []

    class Session:
        def __init__(self, **kwargs):
            calls.append(("session", kwargs))

        def __enter__(self):
            return self

        def __exit__(self, *args):
            calls.append(("close",))

    class Ticker:
        def __init__(self, symbol, session):
            calls.append(("ticker", symbol))

        def history(self, **kwargs):
            calls.append(("history", kwargs))
            return SimpleNamespace(to_csv=lambda: "Date,Close\n2025-01-06,123.4567895\n")

        def get_history_metadata(self):
            class Metadata(dict):
                def __iter__(self):
                    raise AssertionError("Do not resolve lazy metadata")

            return Metadata(
                currency="EUR", exchangeName="GER", exchangeTimezoneName="Europe/Berlin"
            )

    yf = SimpleNamespace(
        Ticker=Ticker,
        __version__="1.8.0",
        set_tz_cache_location=lambda path: calls.append(("cache", path)),
        config=SimpleNamespace(network=SimpleNamespace(retries=99)),
    )
    monkeypatch.setitem(sys.modules, "yfinance", yf)
    monkeypatch.setitem(
        sys.modules, "curl_cffi", SimpleNamespace(requests=SimpleNamespace(Session=Session))
    )
    source = YahooPriceSource(cache_dir=tmp_path / "cache")
    assert source.limiter is PROCESS_LIMITER
    for method in (source.history, source.splits, source.dividends):
        result = method("MSFT", date(2025, 1, 6), date(2025, 1, 11))
        assert result.body == b"Date,Close\n2025-01-06,123.4567895\n"
        assert result.library_version == "1.8.0"
        assert result.metadata["currency"] == "EUR"
    expected = dict(
        start="2025-01-06",
        end="2025-01-11",
        interval="1d",
        auto_adjust=False,
        actions=True,
        repair=False,
        raise_errors=True,
    )
    assert [c[1] for c in calls if c[0] == "history"] == [expected] * 3
    assert yf.config.network.retries == 0
    assert len([c for c in calls if c[0] == "close"]) == 3


def test_http_429_blocks_internal_retry_and_cools_next_endpoint():
    clock = Clock()
    limiter = RateLimiter(monotonic=clock.now, sleep=clock.sleep)
    gate = HttpGate(limiter)
    calls = []

    def request(method, url, **kwargs):
        calls.append(clock.value)
        return SimpleNamespace(status_code=429)

    assert gate.request(request, "GET", "https://example.invalid").status_code == 429
    with pytest.raises(ConnectionError):
        gate.request(request, "GET", "https://example.invalid")
    assert calls == [0.0]
    other = HttpGate(limiter)
    other.request(
        lambda *a, **k: SimpleNamespace(status_code=200), "GET", "https://example.invalid"
    )
    assert clock.value == 30


def test_http_network_failure_and_pacing():
    clock = Clock()
    limiter = RateLimiter(interval=2, monotonic=clock.now, sleep=clock.sleep)
    gate = HttpGate(limiter)

    def success(*a, **k):
        return SimpleNamespace(status_code=200)

    gate.request(success, "GET", "https://example.invalid")
    gate.request(success, "GET", "https://example.invalid")
    assert clock.value == 2

    def fail(*args, **kwargs):
        raise TimeoutError("sensitive message")

    with pytest.raises(TimeoutError):
        gate.request(fail, "GET", "https://example.invalid")
    with pytest.raises(ConnectionError):
        gate.request(success, "GET", "https://example.invalid")
    HttpGate(limiter).request(success, "GET", "https://example.invalid")
    assert clock.value == 34


@pytest.mark.parametrize("interval,cooldown", [(0, 30), (1, 29), (float("nan"), 30)])
def test_conservative_limiter_minimums(interval, cooldown):
    with pytest.raises(ValueError):
        RateLimiter(interval=interval, cooldown=cooldown)


def test_endpoint_does_not_retry_non_network_error():
    # Service classification must never retry parser/auth/ordinary provider errors.
    from research.providers.yahoo.source import retryable

    assert not retryable(ValueError("hidden"))
    assert not retryable(PriceError("hidden"))
    assert retryable(Simple429())


class Simple429(Exception):
    status_code = 429


@pytest.mark.parametrize("endpoint", ["history", "splits", "dividends"])
def test_internal_logs_never_expose_network_messages(monkeypatch, tmp_path, caplog, endpoint):
    import io
    import logging

    secret = "SYNTHETIC_SECRET_PARAMETER"
    logger = logging.getLogger("yfinance")
    child = logging.getLogger("yfinance.network")
    output = io.StringIO()
    handler = logging.StreamHandler(output)
    child.addHandler(handler)
    old_level = logger.level

    class Session:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    class Ticker:
        def __init__(self, *args, **kwargs):
            pass

        def history(self, **kwargs):
            try:
                raise ConnectionError(secret)
            except ConnectionError:
                logger.exception("request %s", secret)
                child.error("request %s", secret, stack_info=True)
                raise

    monkeypatch.setitem(
        sys.modules,
        "yfinance",
        SimpleNamespace(
            Ticker=Ticker,
            config=SimpleNamespace(network=SimpleNamespace(retries=1)),
            set_tz_cache_location=lambda path: None,
        ),
    )
    monkeypatch.setitem(
        sys.modules, "curl_cffi", SimpleNamespace(requests=SimpleNamespace(Session=Session))
    )
    try:
        with caplog.at_level(logging.DEBUG):
            with pytest.raises(ConnectionError):
                getattr(YahooPriceSource(cache_dir=tmp_path), endpoint)(
                    "TEST", date(2025, 1, 1), date(2025, 2, 1)
                )
        assert secret not in caplog.text
        assert all(secret not in str(record.__dict__) for record in caplog.records)
        assert secret not in output.getvalue()
        assert logger.level == old_level
    finally:
        child.removeHandler(handler)
