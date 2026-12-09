"""M2.11b: client methods for securities, prices and quality (hand-written expectations)."""

import json
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any

import httpx
import pytest

from research.ui.client import PRICE_BASES, ApiClient, ApiClientError

CONTRACT = {"X-API-Contract-Version": "1.1.0"}


def ok(body: str) -> httpx.Response:
    return httpx.Response(
        200, content=body.encode(), headers={"content-type": "application/json"} | CONTRACT
    )


def make(handler: Callable[[httpx.Request], httpx.Response]) -> ApiClient:
    return ApiClient("http://127.0.0.1:8000", transport=httpx.MockTransport(handler))


def recording(body: str = "{}") -> tuple[ApiClient, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return ok(body)

    return make(handler), seen


def test_price_bases_are_exactly_the_three_api_bases() -> None:
    assert PRICE_BASES == ("unadjusted", "split_adjusted", "split_and_dividend_adjusted")


def test_securities_path_and_encoding() -> None:
    client, seen = recording('{"company_id":"C 1","items":[]}')
    assert client.securities("C 1")["company_id"] == "C 1"
    assert seen[0].method == "GET"
    assert seen[0].url.raw_path == b"/api/v1/companies/C%201/securities"


def test_prices_params_basis_only() -> None:
    client, seen = recording()
    client.prices("S1", basis="split_adjusted")
    assert seen[0].url.path == "/api/v1/securities/S1/prices"
    assert dict(seen[0].url.params) == {"basis": "split_adjusted"}


def test_prices_full_params_with_microsecond_end_of_day() -> None:
    client, seen = recording()
    as_of = datetime(2024, 3, 31, 23, 59, 59, 999999, tzinfo=UTC)
    client.prices(
        "S1",
        basis="unadjusted",
        as_of=as_of,
        from_day=date(2024, 1, 2),
        to_day=date(2024, 3, 29),
    )
    params = seen[0].url.params
    assert params["as_of"] == "2024-03-31T23:59:59.999999+00:00"
    assert params["from"] == "2024-01-02"
    assert params["to"] == "2024-03-29"
    assert params["basis"] == "unadjusted"
    query = seen[0].url.query.decode()
    assert "%2B00" in query and "+" not in query


def test_prices_security_id_percent_encoded() -> None:
    client, seen = recording()
    client.prices("a/b?c", basis="unadjusted")
    path = seen[0].url.raw_path.split(b"?")[0]
    assert path == b"/api/v1/securities/a%2Fb%3Fc/prices"


@pytest.mark.parametrize("basis", ["", "adjusted", "UNADJUSTED", "unadjusted,split_adjusted", "x"])
def test_prices_rejects_basis_outside_allowed_set(basis: str) -> None:
    client, seen = recording()
    with pytest.raises(ValueError):
        client.prices("S1", basis=basis)
    assert seen == []


def test_prices_naive_as_of_rejected() -> None:
    client, seen = recording()
    with pytest.raises(ValueError):
        client.prices("S1", basis="unadjusted", as_of=datetime(2024, 1, 1))
    assert seen == []


def test_prices_offset_as_of_keeps_offset() -> None:
    client, seen = recording()
    zone = timezone(timedelta(hours=-5))
    client.prices("S1", basis="unadjusted", as_of=datetime(2024, 1, 1, 12, 0, tzinfo=zone))
    assert seen[0].url.params["as_of"] == "2024-01-01T12:00:00-05:00"


def test_prices_decimal_strings_stay_exact() -> None:
    body = (
        '{"security_id":"S1","items":[{"open":"1234567890.123456","close":0.10,'
        '"high":"0.000001","low":"100","volume":9007199254740993}]}'
    )
    client, _ = recording(body)
    item = client.prices("S1", basis="unadjusted")["items"][0]
    assert item["open"] == "1234567890.123456" and type(item["open"]) is str
    assert item["close"] == "0.10" and type(item["close"]) is str
    assert item["high"] == "0.000001"
    assert item["volume"] == 9007199254740993


def test_quality_params_and_path() -> None:
    client, seen = recording('{"company_id":"C"}')
    client.quality("C")
    assert seen[0].url.path == "/api/v1/companies/C/quality"
    assert seen[0].url.query == b""
    as_of = datetime(2024, 3, 31, 23, 59, 59, 999999, tzinfo=UTC)
    client.quality("C", as_of=as_of)
    assert seen[1].url.params["as_of"] == "2024-03-31T23:59:59.999999+00:00"


def test_quality_naive_as_of_rejected() -> None:
    client, seen = recording()
    with pytest.raises(ValueError):
        client.quality("C", as_of=datetime(2024, 1, 1))
    assert seen == []


def test_quality_decimal_strings_exact() -> None:
    client, _ = recording('{"quality":{"score":"87.500000000000001","coverage":0.50}}')
    quality = client.quality("C")["quality"]
    assert quality["score"] == "87.500000000000001"
    assert quality["coverage"] == "0.50"


def error_response(status: int) -> httpx.Response:
    body = json.dumps({"error": {"code": "data_conflict", "message": "SERVERDETAIL /etc/x"}})
    return httpx.Response(status, content=body.encode(), headers=CONTRACT)


CALLS: dict[str, Callable[[ApiClient], Any]] = {
    "securities": lambda c: c.securities("SECRETID"),
    "prices": lambda c: c.prices("SECRETID", basis="unadjusted"),
    "quality": lambda c: c.quality("SECRETID"),
}


@pytest.mark.parametrize("name", list(CALLS))
@pytest.mark.parametrize(
    ("status", "text", "kind"),
    [
        (404, "nicht gefunden", "not_found"),
        (409, "Identität mehrdeutig, bitte prüfen", "conflict"),
        (422, "Ungültige Anfrage", "invalid_request"),
        (500, "Fehler", "api_error"),
    ],
)
def test_error_mapping_generic(name: str, status: int, text: str, kind: str) -> None:
    client = make(lambda r: error_response(status))
    with pytest.raises(ApiClientError) as info:
        CALLS[name](client)
    message = str(info.value)
    assert text in message
    assert info.value.kind == kind
    for leaked in ("SECRETID", "SERVERDETAIL", "/etc/x", "data_conflict", "127.0.0.1", "http"):
        assert leaked not in message


@pytest.mark.parametrize("name", list(CALLS))
def test_contract_header_required(name: str) -> None:
    client = make(lambda r: httpx.Response(200, content=b"{}"))
    with pytest.raises(ApiClientError):
        CALLS[name](client)


@pytest.mark.parametrize("name", list(CALLS))
def test_redirect_not_followed(name: str) -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(307, headers={"location": "http://evil.example/x", **CONTRACT})

    with pytest.raises(ApiClientError):
        CALLS[name](make(handler))
    assert len(calls) == 1
