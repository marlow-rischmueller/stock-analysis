"""urllib only; redirects are refused before forwarding confidential headers."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol
from urllib.error import HTTPError
from urllib.parse import unquote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .errors import SecError


def validate_url(url: str) -> None:
    try:
        parsed = urlsplit(url)
        decoded = unquote(parsed.path)
        valid = (
            parsed.scheme == "https"
            and parsed.hostname in {"www.sec.gov", "data.sec.gov"}
            and parsed.port in {None, 443}
            and not parsed.username
            and not parsed.password
            and not parsed.query
            and not parsed.fragment
            and not any(c.isspace() or ord(c) < 32 for c in url)
            and "\\" not in decoded
            and "@" not in decoded
            and not any(p in {".", ".."} for p in decoded.split("/"))
        )
    except ValueError:
        valid = False
    if not valid:
        raise SecError("SEC endpoint is not allowed")


@dataclass(frozen=True, repr=False)
class HttpResponse:
    status: int
    headers: Mapping[str, str]
    body: bytes


class HttpTransport(Protocol):
    def request(self, url: str, headers: Mapping[str, str]) -> HttpResponse: ...


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


class UrllibTransport:
    def __init__(self, timeout: float = 30, max_bytes: int = 100_000_000) -> None:
        self.timeout = timeout
        self.max_bytes = max_bytes

    def request(self, url: str, headers: Mapping[str, str]) -> HttpResponse:
        validate_url(url)
        response = None
        failed = False
        try:
            opener = build_opener(_NoRedirect())
            try:
                response = opener.open(Request(url, headers=dict(headers)), timeout=self.timeout)
            except HTTPError as error:
                response = error
            with response:
                body = response.read(self.max_bytes + 1)
                if len(body) > self.max_bytes:
                    raise SecError("SEC response size limit exceeded")
                return HttpResponse(response.code, dict(response.headers.items()), body)
        except Exception:
            failed = True
        if failed:
            raise SecError("SEC transport failed")
        raise SecError("SEC transport failed")
