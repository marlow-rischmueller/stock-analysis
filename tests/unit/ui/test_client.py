"""M2.11a: read-only UI API client (hand-written expectations, MockTransport, no network)."""

import json
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any

import httpx
import pytest

from research.ui.client import ApiClient, ApiClientError, ClientConfigError

CONTRACT = {"X-API-Contract-Version": "1.0.0"}


def make(handler: Callable[[httpx.Request], httpx.Response], **kwargs: Any) -> ApiClient:
    return ApiClient("http://127.0.0.1:8000", transport=httpx.MockTransport(handler), **kwargs)


def ok(body: str, headers: dict[str, str] | None = None) -> httpx.Response:
    return httpx.Response(
        200,
        content=body.encode(),
        headers={"content-type": "application/json"} | (headers or CONTRACT),
    )


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8000",
        "http://localhost:8501",
        "http://[::1]:9000",
        "http://127.0.0.1:8000/",
    ],
)
def test_loopback_urls_accepted(url: str) -> None:
    ApiClient(url, transport=httpx.MockTransport(lambda r: ok("{}")))


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com:8000",
        "http://127.0.0.1.evil.com:8000",
        "http://0.0.0.0:8000",
        "http://192.168.1.5:8000",
        "https://127.0.0.1:8000",
        "http://127.0.0.1",  # port required
        "http://user@127.0.0.1:8000",
        "http://127.0.0.1:8000@evil.com",
        "http://127.0.0.1:8000/path",
        "http://127.0.0.1:8000?x=1",
        "http://127.0.0.1:99999",
        "ftp://127.0.0.1:8000",
        "",
    ],
)
def test_non_loopback_urls_rejected(url: str) -> None:
    with pytest.raises(ClientConfigError):
        ApiClient(url)


def test_health_get_and_path() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return ok('{"status":"ok","contract_version":"1.0.0","software_version":"0.1.0"}')

    data = make(handler).health()
    assert data["software_version"] == "0.1.0"
    assert seen[0].method == "GET"
    assert seen[0].url.path == "/api/v1/health"


def test_timeout_configurable() -> None:
    assert make(lambda r: ok("{}"), timeout=2.5).timeout == 2.5


def test_decimal_string_stays_string() -> None:
    body = '{"company_id":"C","items":[{"value":"12345678901234567890.123"}]}'
    data = make(lambda r: ok(body)).facts("C")
    value = data["items"][0]["value"]
    assert value == "12345678901234567890.123"
    assert type(value) is str


def test_json_number_never_becomes_float() -> None:
    data = make(lambda r: ok('{"items":[{"value":0.10}]}')).facts("C")
    assert data["items"][0]["value"] == "0.10"
    assert type(data["items"][0]["value"]) is str


def test_facts_query_encoding() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return ok("{}")

    as_of = datetime(2024, 3, 31, 23, 59, 59, tzinfo=UTC)
    make(handler).facts("C 1", concept="Revenues", as_of=as_of)
    request = seen[0]
    assert request.url.raw_path.split(b"?")[0] == b"/api/v1/companies/C%201/facts"
    assert request.url.params["concept"] == "Revenues"
    assert request.url.params["as_of"] == "2024-03-31T23:59:59+00:00"
    query = request.url.query.decode()
    assert "%2B00" in query and "+" not in query


def test_facts_offset_as_of_keeps_offset() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return ok("{}")

    zone = timezone(timedelta(hours=2))
    make(handler).facts("C", as_of=datetime(2024, 1, 1, 12, 0, tzinfo=zone))
    assert seen[0].url.params["as_of"] == "2024-01-01T12:00:00+02:00"


def test_facts_without_optionals_sends_no_params() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return ok("{}")

    make(handler).facts("C")
    assert seen[0].url.query == b""


def test_redirects_not_followed() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(307, headers={"location": "http://evil.example/x", **CONTRACT})

    with pytest.raises(ApiClientError):
        make(handler).health()
    assert len(calls) == 1


def test_proxy_environment_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.example:3128")
    monkeypatch.setenv("ALL_PROXY", "http://proxy.example:3128")
    client = ApiClient("http://127.0.0.1:8000")
    assert client._http.trust_env is False
    assert not client._http._mounts


@pytest.mark.parametrize("bad_id", ["a/b", "a?b=1", "a#b", "../x"])
def test_company_id_is_percent_encoded(bad_id: str) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return ok("{}")

    client = make(handler)
    client.facts(bad_id)
    client.ir_sources(bad_id)
    for request in seen:
        path = request.url.raw_path.split(b"?")[0]
        assert path.startswith(b"/api/v1/companies/") and path.count(b"/") == 5
        assert b"%2F" in path or b"%3F" in path or b"%23" in path or b"%2E" in path or b".." in path


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:0",
        " http://127.0.0.1:8000",
        "http://127.0.0.1:8000 ",
        "http://127.0.0.1:8000\n",
        "http://127.0.0.1:8000\t",
        "http://127.0.0.1: 8000",
        "http://127.0.0.1:80\x0000",
        "http://127.0.0.1:8000\x7f",
    ],
)
def test_port_zero_and_whitespace_urls_rejected(url: str) -> None:
    with pytest.raises(ClientConfigError):
        ApiClient(url)


def test_naive_as_of_rejected() -> None:
    with pytest.raises(ValueError):
        make(lambda r: ok("{}")).facts("C", as_of=datetime(2024, 1, 1))


def test_ir_sources_params() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return ok("{}")

    make(handler).ir_sources("C", day=date(2024, 5, 6), mode="as_valid_on", include_unverified=True)
    request = seen[0]
    assert request.url.path == "/api/v1/companies/C/ir-sources"
    assert dict(request.url.params) == {
        "day": "2024-05-06",
        "mode": "as_valid_on",
        "include_unverified": "true",
    }


def test_other_endpoints_paths() -> None:
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        paths.append(request.url.path)
        return ok("{}")

    client = make(handler)
    client.companies()
    client.jobs()
    client.mass_intake()
    assert paths == ["/api/v1/companies", "/api/v1/jobs", "/api/v1/mass-intake"]


@pytest.mark.parametrize("version", ["1.0.0", "1.7.3"])
def test_contract_major_1_accepted(version: str) -> None:
    make(lambda r: ok("{}", {"X-API-Contract-Version": version})).health()


@pytest.mark.parametrize(
    "headers",
    [
        {"X-API-Contract-Version": "2.0.0"},
        {"X-API-Contract-Version": "x"},
        {},
        {"X-API-Contract-Version": "0.9.0"},
    ],
)
def test_contract_version_unsupported(headers: dict[str, str]) -> None:
    client = make(lambda r: httpx.Response(200, content=b"{}", headers=headers))
    with pytest.raises(ApiClientError) as info:
        client.health()
    assert "Vertragsversion nicht unterstützt" in str(info.value)


def error_response(status: int) -> httpx.Response:
    body = json.dumps({"error": {"code": "secret_code", "message": "Server detail /etc/passwd"}})
    return httpx.Response(status, content=body.encode(), headers=CONTRACT)


@pytest.mark.parametrize(
    ("status", "text"),
    [(404, "nicht gefunden"), (422, "Ungültige Anfrage"), (500, "Fehler")],
)
def test_api_errors_mapped_generic(status: int, text: str) -> None:
    client = make(lambda r: error_response(status))
    with pytest.raises(ApiClientError) as info:
        client.facts("SECRETCOMPANY", concept="SECRETCONCEPT")
    message = str(info.value)
    assert text in message
    for leaked in (
        "SECRETCOMPANY",
        "SECRETCONCEPT",
        "/etc/passwd",
        "secret_code",
        "127.0.0.1",
        "http",
    ):
        assert leaked not in message
    assert info.value.__cause__ is None or not isinstance(
        info.value.__cause__, httpx.HTTPStatusError
    )


@pytest.mark.parametrize(
    "exc", [httpx.ConnectError("boom http://127.0.0.1:8000/x?q=1"), httpx.ReadTimeout("slow")]
)
def test_network_errors_mapped(exc: Exception) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise exc

    with pytest.raises(ApiClientError) as info:
        make(handler).health()
    message = str(info.value)
    assert "nicht erreichbar" in message
    assert "boom" not in message
    assert "127.0.0.1" not in message


def test_invalid_json_mapped() -> None:
    client = make(lambda r: httpx.Response(200, content=b"<html>", headers=CONTRACT))
    with pytest.raises(ApiClientError) as info:
        client.health()
    assert "html" not in str(info.value)


def test_non_object_json_mapped() -> None:
    with pytest.raises(ApiClientError):
        make(lambda r: ok("[1,2]")).health()


def test_client_is_read_only() -> None:
    public = {n for n in dir(ApiClient) if not n.startswith("_")}
    assert public.isdisjoint({"post", "put", "delete", "approve", "revoke", "approve_mass_intake"})
