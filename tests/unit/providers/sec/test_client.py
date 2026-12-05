"""Deterministic transport, scheduling and archive tests."""

import gzip
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from email.utils import format_datetime
from urllib.parse import quote

import pytest

from research.config import SecAccessBlocked, Settings
from research.providers.sec.client import RateLimiter, SecClient, SecError
from research.providers.sec.transport import HttpResponse, UrllibTransport, validate_url

from .conftest import Clock, FakeTransport

URL = "https://www.sec.gov/files/company_tickers.json"


def test_rate_limiter_threads_share_spacing():
    clock = Clock()
    limiter = RateLimiter(clock=clock.now, sleep=clock.sleep)
    with ThreadPoolExecutor(max_workers=8) as pool:
        times = list(pool.map(lambda _: limiter.acquire(2), range(12)))
    assert sorted(times) == [i / 2 for i in range(12)]


@pytest.mark.parametrize(
    "url",
    [
        "http://www.sec.gov/x",
        "https://evil.invalid/x",
        "https://data.sec.gov.evil.invalid/x",
        "https://user@data.sec.gov/x",
        "https://data.sec.gov:444/x",
        "https://data.sec.gov/x?secret=x",
        "https://data.sec.gov/../x",
        "https://data.sec.gov/%2e%2e/x",
    ],
)
def test_host_allowlist(url, harness):
    client, transport = harness[0]()
    with pytest.raises(SecError):
        client.fetch(url)
    assert not transport.calls
    with pytest.raises(SecError):
        validate_url(url)


def test_default_clients_share_process_limiter(harness, settings):
    make, repo, archive, clock = harness
    first = SecClient(settings, repo, archive)
    second = SecClient(settings, repo, archive)
    assert first.limiter is second.limiter
    assert isinstance(first.transport, UrllibTransport)


def test_missing_contact_blocks_every_network_request(harness):
    client, transport = harness[0](HttpResponse(200, {}, b"{}"))
    client.settings = Settings(_env_file=None, sec_contact_email="<kontakt-email>")
    with pytest.raises(SecAccessBlocked):
        client.fetch(URL)
    assert not transport.calls


def test_gzip_cache_freshness_offline_and_raw_integrity(harness):
    make, repo, archive, clock = harness
    raw = gzip.compress(b'{"ok": true}', mtime=0)
    client, transport = make(
        HttpResponse(200, {"Content-Encoding": "gzip"}, raw),
        HttpResponse(200, {}, b"new"),
        freshness={"tickers": 10},
    )
    result = client.fetch(URL)
    assert result.body == b'{"ok": true}'
    assert archive.read(result.snapshot) == raw
    assert result.snapshot.http_status == 200
    assert client.fetch(URL).snapshot == result.snapshot
    clock.value = 11
    assert client.fetch(URL, offline=True).snapshot == result.snapshot
    assert client.fetch(URL).body == b"new"
    assert len(transport.calls) == 2
    with pytest.raises(SecError, match="cache"):
        client.fetch("https://data.sec.gov/unknown", offline=True)
    assert len(repo.snapshots()) == 2


@pytest.mark.parametrize(
    "retry_after,expected",
    [
        ("5", 5),
        ("9999", 60),
        ("bad", 1),
        (format_datetime(datetime(2025, 1, 1, 0, 0, 8, tzinfo=UTC)), 8),
    ],
)
def test_retry_after_and_cap(harness, retry_after, expected):
    client, transport = harness[0](
        HttpResponse(429, {"Retry-After": retry_after}, b"busy"), HttpResponse(200, {}, b"ok")
    )
    assert client.fetch(URL).body == b"ok"
    assert harness[3].sleeps == [expected]
    assert harness[1].snapshots()[0].status.value == "http_error"
    assert len(transport.calls) == 2


def test_network_errors_exponential_backoff_and_max_attempts(harness):
    client, transport = harness[0](*[OSError("sensitive upstream message")] * 4)
    with pytest.raises(SecError, match="failed") as caught:
        client.fetch(URL)
    assert len(transport.calls) == 4
    assert harness[3].sleeps == [1, 2, 4]
    assert caught.value.__context__ is None


def test_403_circuit_no_retry_even_other_endpoint(harness):
    client, transport = harness[0](HttpResponse(403, {}, b"denied"))
    for url in (URL, "https://data.sec.gov/submissions/CIK0000000001.json"):
        with pytest.raises(SecAccessBlocked):
            client.fetch(url)
    assert len(transport.calls) == 1
    assert harness[1].snapshots()[0].http_status == 403


@pytest.mark.parametrize("variant", ["plain", "upper", "encoded", "utf16", "gzip"])
def test_contact_echo_never_archived(harness, variant):
    contact = "kontakt.test@example.invalid"
    body = {
        "plain": contact.encode(),
        "upper": contact.upper().encode(),
        "encoded": quote(contact, safe="").upper().encode(),
        "utf16": contact.encode("utf-16"),
        "gzip": gzip.compress(contact.encode()),
    }[variant]
    client, _ = harness[0](HttpResponse(200, {}, body))
    with pytest.raises(SecAccessBlocked) as caught:
        client.fetch(URL)
    assert contact not in str(caught.value)
    assert not harness[1].snapshots()
    assert not (harness[2].root / "raw").exists()


def test_5xx_retry_and_no_retry_other_status(harness):
    client, transport = harness[0](HttpResponse(503, {}, b"busy"), HttpResponse(404, {}, b"gone"))
    with pytest.raises(SecError):
        client.fetch(URL)
    assert len(transport.calls) == 2
    assert [s.http_status for s in harness[1].snapshots()] == [503, 404]


def test_offline_cache_survives_client_reconstruction_without_credentials(harness):
    make, repo, archive, clock = harness
    client, transport = make(HttpResponse(200, {}, b"ok"))
    snapshot = client.fetch(URL).snapshot
    offline = SecClient(
        Settings(_env_file=None, sec_contact_email="<kontakt-email>"),
        repo,
        archive,
        transport=transport,
    )
    assert offline.fetch(URL, offline=True).snapshot == snapshot
    assert len(transport.calls) == 1


def test_contact_error_response_not_archived_and_blocks_client(harness):
    client, transport = harness[0](HttpResponse(403, {}, b"KONTAKT.TEST%40EXAMPLE.INVALID"))
    with pytest.raises(SecAccessBlocked):
        client.fetch(URL)
    with pytest.raises(SecAccessBlocked):
        client.fetch("https://data.sec.gov/submissions/CIK0000000001.json")
    assert len(transport.calls) == 1
    assert not harness[1].snapshots()


def test_corrupt_cache_does_not_fall_back_to_network(harness):
    client, transport = harness[0](HttpResponse(200, {}, b"ok"))
    result = client.fetch(URL)
    path = harness[2].root / result.snapshot.raw_path
    path.write_bytes(b"corrupt")
    from research.storage import ArchiveError

    with pytest.raises(ArchiveError):
        client.fetch(URL, offline=True)
    assert len(transport.calls) == 1


def test_urllib_redirect_refusal_and_safe_exception(monkeypatch):
    from research.providers.sec.transport import _NoRedirect

    assert _NoRedirect().redirect_request(None, None, 302, "", {}, "https://evil.invalid") is None

    class Opener:
        def open(self, request, timeout):
            assert request.get_header("User-agent") == "synthetic-agent"
            raise OSError("private upstream data")

    monkeypatch.setattr("research.providers.sec.transport.build_opener", lambda *args: Opener())
    with pytest.raises(SecError) as caught:
        UrllibTransport().request(URL, {"User-Agent": "synthetic-agent"})
    assert caught.value.__context__ is None
    assert "private" not in str(caught.value)


def test_freshness_categories():
    from research.providers.sec.client import DEFAULT_FRESHNESS

    assert DEFAULT_FRESHNESS == {
        "tickers": 86400,
        "submissions": 3600,
        "companyfacts": 86400,
        "document": None,
    }


def test_multiple_clients_share_injected_rate_limiter(harness, settings):
    make, repo, archive, clock = harness
    limiter = RateLimiter(clock=clock.now, sleep=clock.sleep)
    for url in (URL, "https://data.sec.gov/submissions/CIK0000000001.json"):
        client = SecClient(
            settings,
            repo,
            archive,
            limiter=limiter,
            sleep=clock.sleep,
            utcnow=clock.utc,
            transport=FakeTransport(HttpResponse(200, {}, b"ok")),
        )
        client.fetch(url)
    assert clock.value == 0.5


def test_gzip_fixture_uses_same_exact_values(fixture_bytes, harness):
    from research.providers.sec.companyfacts import parse_companyfacts

    client, _ = harness[0](
        HttpResponse(200, {"Content-Encoding": "gzip"}, fixture_bytes("companyfacts.json.gz"))
    )
    result = client.fetch("https://data.sec.gov/api/xbrl/companyfacts/CIK0000000001.json")
    facts = parse_companyfacts(result.body, "sec:0000000001", result.snapshot)
    from decimal import Decimal

    assert facts.facts[0].value == Decimal("9007199254740993")
    assert harness[2].read(result.snapshot) == fixture_bytes("companyfacts.json.gz")


def test_403_circuit_closed_even_if_archive_fails(harness, monkeypatch):
    client, transport = harness[0](HttpResponse(403, {}, b"denied"), HttpResponse(200, {}, b"oops"))

    def fail(*args, **kwargs):
        raise OSError("archive unavailable")

    monkeypatch.setattr(client.archive, "store", fail)
    with pytest.raises((SecAccessBlocked, OSError)):
        client.fetch(URL)
    with pytest.raises(SecAccessBlocked):
        client.fetch("https://data.sec.gov/submissions/CIK0000000001.json")
    assert len(transport.calls) == 1


def test_urllib_reads_http_error_bytes_without_redirect(monkeypatch):
    import io
    from urllib.error import HTTPError

    class Opener:
        def open(self, request, timeout):
            raise HTTPError(
                URL, 403, "Forbidden", {"Content-Type": "text/plain"}, io.BytesIO(b"denied")
            )

    monkeypatch.setattr("research.providers.sec.transport.build_opener", lambda *args: Opener())
    response = UrllibTransport().request(URL, {"User-Agent": "synthetic-agent"})
    assert response.status == 403
    assert response.body == b"denied"


def test_retry_attempts_configurable(harness):
    client, transport = harness[0](HttpResponse(503, {}, b"busy"), max_attempts=1)
    with pytest.raises(SecError):
        client.fetch(URL)
    assert len(transport.calls) == 1
    assert not harness[3].sleeps


def test_document_cache_never_expires(harness):
    client, transport = harness[0](HttpResponse(200, {}, b"<html/>"))
    url = "https://www.sec.gov/Archives/edgar/data/1/000000000125000001/annual.htm"
    result = client.fetch(url)
    harness[3].value = 10 * 365 * 86400
    assert client.fetch(url).snapshot == result.snapshot
    assert len(transport.calls) == 1


def test_freshness_override_per_endpoint(harness):
    url = "https://data.sec.gov/submissions/CIK0000000001.json"
    client, transport = harness[0](
        HttpResponse(200, {}, b"first"), HttpResponse(200, {}, b"second"), freshness={url: 1}
    )
    client.fetch(url)
    harness[3].value = 2
    assert client.fetch(url).body == b"second"
    assert len(transport.calls) == 2


def test_403_always_reports_access_denied_on_archive_error(harness, monkeypatch):
    client, _ = harness[0](HttpResponse(403, {}, b"denied"))

    def fail(*args, **kwargs):
        raise OSError("archive unavailable")

    monkeypatch.setattr(client.archive, "store", fail)
    with pytest.raises(SecAccessBlocked) as caught:
        client.fetch(URL)
    assert caught.value.__context__ is None
