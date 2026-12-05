"""All SEC unit tests forbid sockets, including accidental urllib requests."""

import socket
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from research.config import Settings
from research.providers.sec.client import RateLimiter, SecClient
from research.storage import DuckDBRepository, RawArchive, WriterService

FIXTURES = Path(__file__).parents[3] / "fixtures" / "sec"


@pytest.fixture(autouse=True)
def no_socket(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("SEC unit tests must never create sockets")

    monkeypatch.setattr(socket, "socket", forbidden)


@pytest.fixture
def settings():
    return Settings(_env_file=None, sec_contact_email="kontakt.test@example.invalid")


@pytest.fixture
def fixture_bytes():
    return lambda name: (FIXTURES / name).read_bytes()


class Clock:
    def __init__(self):
        self.value = 0.0
        self.sleeps = []

    def now(self):
        return self.value

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.value += seconds

    def utc(self):
        return datetime(2025, 1, 1, tzinfo=UTC) + timedelta(seconds=self.value)


class FakeTransport:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, url, headers):
        self.calls.append(url)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


@pytest.fixture
def harness(tmp_path, settings):
    with WriterService(tmp_path / "test.duckdb") as writer:
        repo = DuckDBRepository(writer)
        archive = RawArchive(tmp_path / "archive")
        clock = Clock()

        def make(*responses, **kwargs):
            transport = FakeTransport(*responses)
            client = SecClient(
                settings,
                repo,
                archive,
                transport=transport,
                limiter=RateLimiter(clock=clock.now, sleep=clock.sleep),
                sleep=clock.sleep,
                utcnow=clock.utc,
                **kwargs,
            )
            return client, transport

        yield make, repo, archive, clock
