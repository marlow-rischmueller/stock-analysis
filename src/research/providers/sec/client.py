"""SEC request policy, immutable archive and repository-backed persistent cache."""

import gzip
import math
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import unquote
from uuid import uuid4

from research.config import SecAccessBlocked, Settings
from research.domain import Provider, SnapshotStatus, SourceSnapshot
from research.storage import RawArchive, Repository

from .errors import SecError
from .transport import HttpResponse, HttpTransport, UrllibTransport, validate_url


class RateLimiter:
    """One process-wide lock serialises reservations and sleep, without bursts."""

    def __init__(
        self,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.clock = clock
        self.sleep = sleep
        self._lock = threading.Lock()
        self._last: float | None = None
        self._previous_interval = 0.0

    def acquire(self, rate: float) -> float:
        if not math.isfinite(rate) or not 0 < rate <= 10:
            raise SecError("Invalid SEC request rate")
        with self._lock:
            interval = max(1 / rate, self._previous_interval)
            if self._last is not None:
                while (delay := self._last + interval - self.clock()) > 0:
                    self.sleep(delay)
            self._last = self.clock()
            self._previous_interval = 1 / rate
            return self._last


_PROCESS_LIMITER = RateLimiter()
DEFAULT_FRESHNESS: dict[str, float | None] = {
    "tickers": 86400,
    "submissions": 3600,
    "companyfacts": 86400,
    "document": None,
}


@dataclass(frozen=True, repr=False)
class SecResponse:
    body: bytes
    snapshot: SourceSnapshot


def _decoded(body: bytes) -> bytes:
    failed = False
    try:
        return gzip.decompress(body) if body.startswith(b"\x1f\x8b") else body
    except (OSError, EOFError):
        failed = True
    if failed:
        raise SecError("Invalid compressed SEC response")
    raise SecError("Invalid SEC response")


class SecClient:
    def __init__(
        self,
        settings: Settings,
        repository: Repository,
        archive: RawArchive,
        *,
        transport: HttpTransport | None = None,
        limiter: RateLimiter | None = None,
        sleep: Callable[[float], None] = time.sleep,
        utcnow: Callable[[], datetime] = lambda: datetime.now(UTC),
        max_attempts: int = 4,
        backoff_seconds: float = 1,
        max_backoff_seconds: float = 60,
        freshness: Mapping[str, float | None] | None = None,
    ) -> None:
        if (
            max_attempts < 1
            or not math.isfinite(backoff_seconds)
            or backoff_seconds <= 0
            or not math.isfinite(max_backoff_seconds)
            or max_backoff_seconds <= 0
        ):
            raise SecError("Invalid SEC retry configuration")
        self.settings = settings
        self.repository = repository
        self.archive = archive
        self.transport = (
            transport
            if transport is not None
            else UrllibTransport(timeout=settings.http_timeout_seconds)
        )
        self.limiter = limiter if limiter is not None else _PROCESS_LIMITER
        self.sleep = sleep
        self.utcnow = utcnow
        self.max_attempts = max_attempts
        self.backoff_seconds = backoff_seconds
        self.max_backoff_seconds = max_backoff_seconds
        self.freshness = DEFAULT_FRESHNESS | dict(freshness or {})
        if any(v is not None and (not math.isfinite(v) or v < 0) for v in self.freshness.values()):
            raise SecError("Invalid SEC cache freshness")
        self._blocked = False
        self._request_lock = threading.Lock()

    @staticmethod
    def endpoint_kind(url: str) -> str:
        if url.endswith("/company_tickers.json"):
            return "tickers"
        if "/submissions/" in url:
            return "submissions"
        if "/companyfacts/" in url:
            return "companyfacts"
        if "/Archives/edgar/data/" in url:
            return "document"
        return "submissions"

    def _guard_content(self, raw: bytes) -> bytes:
        decoded = _decoded(raw)
        contact = self.settings.sec_contact_email.get_secret_value().casefold()
        for content in (raw, decoded):
            for encoding in ("utf-8", "utf-16", "utf-16-le", "utf-16-be"):
                text = unquote(content.decode(encoding, errors="ignore")).casefold()
                if contact and contact in text:
                    self._blocked = True
                    raise SecAccessBlocked("SEC response blocked: confidential content")
        return decoded

    def _delay(self, attempt: int, headers: Mapping[str, str]) -> float:
        delay = min(self.max_backoff_seconds, self.backoff_seconds * 2**attempt)
        retry_after = next((v for k, v in headers.items() if k.lower() == "retry-after"), "")
        try:
            seconds = float(retry_after)
        except ValueError:
            try:
                stamp = parsedate_to_datetime(retry_after)
                seconds = (stamp - self.utcnow()).total_seconds()
            except (TypeError, ValueError, OverflowError):
                seconds = 0
        if not math.isfinite(seconds):
            seconds = 0
        return float(min(self.max_backoff_seconds, max(delay, seconds)))

    def fetch(
        self, url: str, *, offline: bool = False, snapshots: list[SourceSnapshot] | None = None
    ) -> SecResponse:
        # Serialise a client so a 403 closes its circuit before another thread requests.
        with self._request_lock:
            return self._fetch(url, offline=offline, snapshots=snapshots)

    def _fetch(
        self, url: str, *, offline: bool, snapshots: list[SourceSnapshot] | None
    ) -> SecResponse:
        validate_url(url)
        self._guard_content(url.encode())
        cached = [
            s
            for s in (*self.repository.snapshots(), *(snapshots or []))
            if s.provider == Provider.SEC
            and s.endpoint == url
            and s.status == SnapshotStatus.SUCCESS
        ]
        if cached:
            snapshot = max(cached, key=lambda s: s.fetched_at)
            ttl = self.freshness.get(url, self.freshness[self.endpoint_kind(url)])
            age = (self.utcnow() - snapshot.fetched_at).total_seconds()
            if offline or ttl is None or 0 <= age < ttl:
                return SecResponse(self._guard_content(self.archive.read(snapshot)), snapshot)
        if offline:
            raise SecError("SEC offline cache miss")
        if self._blocked:
            raise SecAccessBlocked("SEC access denied; client is blocked")
        for attempt in range(self.max_attempts):
            # Recheck credentials for every request, including retries.
            user_agent = self.settings.sec_user_agent()
            validate_url(url)
            self.limiter.acquire(self.settings.sec_max_requests_per_second)
            response: HttpResponse | None = None
            try:
                response = self.transport.request(
                    url, {"User-Agent": user_agent, "Accept-Encoding": "gzip"}
                )
            except Exception:
                pass  # Never retain upstream exception context or source text.
            if response is not None:
                if response.status == 403:
                    self._blocked = True
                    try:
                        self._archive_response(response, url, snapshots)
                    except Exception:
                        pass  # Archival failure must never reopen or obscure the circuit.
                    raise SecAccessBlocked("SEC access denied; client is blocked")
                result = self._archive_response(response, url, snapshots)
                if result.snapshot.status == SnapshotStatus.SUCCESS:
                    return result
                if response.status != 429 and not 500 <= response.status <= 599:
                    raise SecError("SEC HTTP request failed")
            if attempt + 1 < self.max_attempts:
                self.sleep(self._delay(attempt, response.headers if response else {}))
        raise SecError("SEC request failed after maximum attempts")

    def _archive_response(
        self, response: HttpResponse, url: str, snapshots: list[SourceSnapshot] | None
    ) -> SecResponse:
        body = self._guard_content(response.body)
        status = (
            SnapshotStatus.SUCCESS if 200 <= response.status < 300 else SnapshotStatus.HTTP_ERROR
        )
        snapshot = self.archive.store(
            response.body,
            id=f"sec:{uuid4()}",
            provider=Provider.SEC,
            endpoint=url,
            fetched_at=self.utcnow(),
            http_status=response.status,
            status=status,
        )
        if snapshots is None:
            self.repository.put(snapshot)
        else:
            snapshots.append(snapshot)
        return SecResponse(body, snapshot)
