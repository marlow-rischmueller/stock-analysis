"""Read-only HTTP client for the local API (loopback only, contract major version 1)."""

import json
from datetime import date, datetime
from typing import Any
from urllib.parse import quote, urlsplit

import httpx

PREFIX = "/api/v1"
CONTRACT_HEADER = "X-API-Contract-Version"
SUPPORTED_MAJOR = 1
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
# Price bases of API contract 1.1.0 (never mixed; the API requires exactly one).
PRICE_BASES = ("unadjusted", "split_adjusted", "split_and_dividend_adjusted")

type JsonObject = dict[str, Any]


class ClientConfigError(ValueError):
    """Refused base URL or option."""


class ApiClientError(Exception):
    """Generic German message only: no URL, query, stack trace or server text."""

    def __init__(self, message: str, *, kind: str = "api_error") -> None:
        super().__init__(message)
        self.kind = kind


def validate_loopback_url(url: str) -> str:
    """Return the normalized base URL (no trailing slash) or raise ClientConfigError."""
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in url):
        raise ClientConfigError("Ungültige API-Adresse.")
    try:
        parts = urlsplit(url)
        port = parts.port
        host = parts.hostname
    except ValueError:
        raise ClientConfigError("Ungültige API-Adresse.") from None
    valid = (
        parts.scheme == "http"
        and host in LOOPBACK_HOSTS
        and port is not None
        and port >= 1
        and parts.username is None
        and parts.password is None
        and parts.path in ("", "/")
        and not parts.query
        and not parts.fragment
        and "@" not in parts.netloc
    )
    if not valid:
        raise ClientConfigError(
            "Die API-Adresse muss http://127.0.0.1|localhost|[::1]:<Port> sein."
        )
    shown = f"[{host}]" if host == "::1" else host
    return f"http://{shown}:{port}"


def _unsupported() -> ApiClientError:
    return ApiClientError("Vertragsversion nicht unterstützt.", kind="contract")


def _check_contract(response: httpx.Response) -> None:
    value = response.headers.get(CONTRACT_HEADER, "")
    major = value.split(".", 1)[0]
    if not major.isascii() or not major.isdigit() or int(major) != SUPPORTED_MAJOR:
        raise _unsupported()


_STATUS_MESSAGES = {
    404: ("Eintrag nicht gefunden.", "not_found"),
    409: ("Identität mehrdeutig, bitte prüfen.", "conflict"),
    422: ("Ungültige Anfrage.", "invalid_request"),
}


def _add_as_of(params: dict[str, str], as_of: datetime | None) -> None:
    if as_of is None:
        return
    if as_of.tzinfo is None:
        raise ValueError("as_of must be timezone-aware.")
    params["as_of"] = as_of.isoformat()


class ApiClient:
    """GET only; responses are returned as parsed JSON, decimals stay strings."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._base_url = validate_loopback_url(base_url)
        self.timeout = timeout
        self._http = httpx.Client(
            base_url=self._base_url,
            timeout=timeout,
            transport=transport,
            follow_redirects=False,
            trust_env=False,
        )

    def _get(self, path: str, params: dict[str, str] | None = None) -> JsonObject:
        try:
            response = self._http.get(PREFIX + path, params=params)
        except httpx.HTTPError:
            raise ApiClientError("API nicht erreichbar.", kind="unreachable") from None
        _check_contract(response)
        if response.status_code != 200:
            message, kind = _STATUS_MESSAGES.get(
                response.status_code, ("Die API meldete einen Fehler.", "api_error")
            )
            raise ApiClientError(message, kind=kind)
        try:
            data = json.loads(response.text, parse_float=str)
        except ValueError:
            raise ApiClientError("Ungültige Antwort der API.", kind="bad_response") from None
        if not isinstance(data, dict):
            raise ApiClientError("Ungültige Antwort der API.", kind="bad_response")
        return data

    def health(self) -> JsonObject:
        return self._get("/health")

    def companies(self) -> JsonObject:
        return self._get("/companies")

    def facts(
        self, company_id: str, *, concept: str | None = None, as_of: datetime | None = None
    ) -> JsonObject:
        params: dict[str, str] = {}
        if concept:
            params["concept"] = concept
        _add_as_of(params, as_of)
        return self._get(f"/companies/{quote(company_id, safe='')}/facts", params or None)

    def ir_sources(
        self,
        company_id: str,
        *,
        day: date | None = None,
        mode: str = "as_known_at",
        include_unverified: bool = False,
    ) -> JsonObject:
        params = {"mode": mode, "include_unverified": "true" if include_unverified else "false"}
        if day is not None:
            params["day"] = day.isoformat()
        return self._get(f"/companies/{quote(company_id, safe='')}/ir-sources", params)

    def jobs(self) -> JsonObject:
        return self._get("/jobs")

    def mass_intake(self) -> JsonObject:
        return self._get("/mass-intake")

    def securities(self, company_id: str) -> JsonObject:
        return self._get(f"/companies/{quote(company_id, safe='')}/securities")

    def prices(
        self,
        security_id: str,
        *,
        basis: str,
        as_of: datetime | None = None,
        from_day: date | None = None,
        to_day: date | None = None,
    ) -> JsonObject:
        if basis not in PRICE_BASES:
            raise ValueError("Unknown price basis.")
        params = {"basis": basis}
        _add_as_of(params, as_of)
        if from_day is not None:
            params["from"] = from_day.isoformat()
        if to_day is not None:
            params["to"] = to_day.isoformat()
        return self._get(f"/securities/{quote(security_id, safe='')}/prices", params)

    def quality(self, company_id: str, *, as_of: datetime | None = None) -> JsonObject:
        params: dict[str, str] = {}
        _add_as_of(params, as_of)
        return self._get(f"/companies/{quote(company_id, safe='')}/quality", params or None)
