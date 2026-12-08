"""M2.8 security rules: loopback only, Host check, CSRF guard, generic errors (E32)."""

import inspect
import logging

import pytest
from fastapi.testclient import TestClient

from research.api import ApiBindError, Services, create_app, serve

from .conftest import LOOPBACK, NOW, POST_HEADERS, SECRET, FakeJobs, FakeRepository

P = "/api/v1"
INVALID_HOST = {"error": {"code": "invalid_host", "message": "Host not allowed."}}


def test_serve_defaults_are_loopback_and_no_override():
    params = inspect.signature(serve).parameters
    assert params["host"].default == "127.0.0.1"
    assert params["allow_non_loopback"].default is False


@pytest.fixture
def runs(monkeypatch):
    calls = []
    monkeypatch.setattr("research.api.server.uvicorn.run", lambda *a, **k: calls.append((a, k)))
    return calls


@pytest.mark.parametrize("host", ["127.0.0.1", "::1"])
def test_serve_accepts_loopback(host, services, runs):
    serve(services, host=host, port=8765)
    assert len(runs) == 1
    assert runs[0][1]["host"] == host and runs[0][1]["port"] == 8765


@pytest.mark.parametrize(
    "host",
    ["0.0.0.0", "::", "192.168.1.5", "10.0.0.1", "example.com", "localhost", "", "127.0.0.2"],
)
def test_serve_rejects_non_loopback(host, services, runs):
    with pytest.raises(ApiBindError):
        serve(services, host=host, port=8765)
    assert runs == []


def test_serve_non_loopback_only_with_explicit_option(services, runs):
    serve(services, host="0.0.0.0", port=8765, allow_non_loopback=True)
    assert runs[0][1]["host"] == "0.0.0.0"


@pytest.mark.parametrize("port", [0, -1, 65536, True, 8000.0, "8000"])
def test_serve_rejects_invalid_port(port, services, runs):
    with pytest.raises(ApiBindError):
        serve(services, port=port)
    assert runs == []


@pytest.mark.parametrize(
    "host",
    [
        "127.0.0.1",
        "127.0.0.1:8000",
        "127.0.0.1:65535",
        "localhost",
        "localhost:9",
        "[::1]",
        "[::1]:8000",
    ],
)
def test_allowed_hosts(client, host):
    assert client.get(f"{P}/health", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize(
    "host",
    [
        "evil.example",
        "evil.example:8000",
        "127.0.0.1.evil.example",
        "localhost.evil.example",
        "127.0.0.1:abc",
        "127.0.0.1:99999999",
        "127.0.0.1:65536",
        "0.0.0.0:8000",
        "[::2]",
        "::1",
        "127.0.0.1@evil.example",
        "testserver",
        "",
    ],
)
def test_dns_rebinding_hosts_rejected_on_all_routes(client, host):
    for path in ("/health", "/openapi.json", "/companies", "/nope"):
        response = client.get(f"{P}{path}", headers={"Host": host})
        assert response.status_code == 400, (host, path)
        assert response.json() == INVALID_HOST
        assert response.headers["X-API-Contract-Version"] == "1.0.0"


def test_host_checked_before_post_action(client, jobs):
    response = client.post(
        f"{P}/mass-intake/approve", headers={**POST_HEADERS, "Host": "evil.example"}
    )
    assert response.status_code == 400
    assert jobs.calls == []


def test_post_without_requested_with_header_is_403_and_does_nothing(client, jobs):
    for path in ("approve", "revoke"):
        response = client.post(f"{P}/mass-intake/{path}")
        assert response.status_code == 403
        assert response.json() == {
            "error": {"code": "csrf_rejected", "message": "Request rejected."}
        }
    # browser form posts (simple requests) cannot carry the custom header
    response = client.post(
        f"{P}/mass-intake/approve",
        content="a=b",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert response.status_code == 403
    assert jobs.calls == []


@pytest.mark.parametrize("content_type", ["text/plain", "application/x-www-form-urlencoded"])
def test_post_with_non_json_body_is_415_even_with_header(client, jobs, content_type):
    response = client.post(
        f"{P}/mass-intake/approve",
        content="x=1",
        headers={**POST_HEADERS, "Content-Type": content_type},
    )
    assert response.status_code == 415
    assert response.json()["error"]["code"] == "unsupported_media_type"
    assert jobs.calls == []


def test_chunked_body_without_content_length_is_checked(client, jobs):
    def chunks():
        yield b"x=1"

    bad = client.post(
        f"{P}/mass-intake/approve",
        content=chunks(),
        headers={**POST_HEADERS, "Content-Type": "text/plain"},
    )
    assert bad.status_code == 415
    assert jobs.calls == []
    good = client.post(
        f"{P}/mass-intake/approve",
        content=chunks(),
        headers={**POST_HEADERS, "Content-Type": "application/json"},
    )
    assert good.status_code == 200


def test_post_with_foreign_origin_is_403(client, jobs):
    response = client.post(
        f"{P}/mass-intake/approve", headers={**POST_HEADERS, "Origin": "https://evil.example"}
    )
    assert response.status_code == 403
    assert jobs.calls == []
    ok = client.post(
        f"{P}/mass-intake/approve", headers={**POST_HEADERS, "Origin": "http://localhost:8000"}
    )
    assert ok.status_code == 200


def test_post_with_json_content_type_and_header_ok(client, jobs):
    response = client.post(
        f"{P}/mass-intake/approve",
        content="{}",
        headers={**POST_HEADERS, "Content-Type": "application/json"},
    )
    assert response.status_code == 200
    assert jobs.calls == [("approve", NOW)]


def test_no_cors_by_default(client):
    headers = {"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}
    assert (
        "access-control-allow-origin" not in client.options(f"{P}/health", headers=headers).headers
    )
    got = client.get(f"{P}/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in got.headers


def test_unexpected_error_is_generic_and_leaks_nothing(caplog):
    class Boom(FakeRepository):
        def companies(self):
            raise RuntimeError(f"C:\\secret\\path SELECT * FROM x {SECRET}")

    services = Services(repository=Boom(), jobs=FakeJobs(), ir=None, clock=lambda: NOW)
    with TestClient(create_app(services), base_url=LOOPBACK) as test_client:
        with caplog.at_level(logging.DEBUG):
            response = test_client.get(f"{P}/companies")
    assert response.status_code == 500
    assert response.json() == {"error": {"code": "internal_error", "message": "Internal error."}}
    assert response.headers["X-API-Contract-Version"] == "1.0.0"
    for text in (response.text, caplog.text):
        for leak in (SECRET, "secret", "SELECT", "Traceback", "RuntimeError"):
            assert leak not in text, leak


def test_secret_never_in_any_response(client, monkeypatch):
    monkeypatch.setenv("SEC_CONTACT_EMAIL", SECRET)
    texts = [
        client.get(f"{P}/health").text,
        client.get(f"{P}/openapi.json").text,
        client.get(f"{P}/companies/nope").text,
        client.get(f"{P}/companies/c-a/facts", params={"as_of": SECRET}).text,
        client.get(f"{P}/jobs/status", params={"kind": SECRET, "key": SECRET}).text,
        client.post(f"{P}/mass-intake/approve").text,
        client.get(f"{P}/missing/route").text,
        client.delete(f"{P}/jobs").text,
    ]
    assert all(SECRET not in t for t in texts)


def test_unknown_route_and_method_use_generic_errors(client):
    missing = client.get(f"{P}/missing")
    assert missing.status_code == 404
    assert missing.json() == {"error": {"code": "not_found", "message": "Not found."}}
    wrong = client.delete(f"{P}/jobs", headers=POST_HEADERS)
    assert wrong.status_code == 405
    assert wrong.json()["error"]["code"] == "method_not_allowed"


def test_apps_are_independent_and_creation_has_no_side_effects(services):
    other = Services(repository=FakeRepository(), jobs=FakeJobs(), ir=None, clock=lambda: NOW)
    with TestClient(create_app(services), base_url=LOOPBACK) as one:
        with TestClient(create_app(other), base_url=LOOPBACK) as two:
            assert len(one.get(f"{P}/companies").json()["items"]) == 2
            assert two.get(f"{P}/companies").json()["items"] == []
