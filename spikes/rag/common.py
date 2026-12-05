"""Versionierte Verträge, sichere Archivpfade und injizierbarer Ollama-Zugriff."""

import hashlib
import math
import time
from datetime import UTC, datetime
from http.client import HTTPException, IncompleteRead
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.parse import urlsplit

from pydantic import Field, model_validator

from spikes.ollama.contracts import Contract, parse_json
from spikes.ollama.run import Client, Response, http, write_json

CHUNKING_VERSION = "rag-word-v1"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def safe_path(root: Path, relative: str | None = None) -> Path:
    """Keine Symlinks/Junctions, Traversierung oder absoluten Manifestpfade."""
    if relative is not None:
        part = Path(relative)
        if part.is_absolute() or part.drive or ".." in part.parts or ":" in relative:
            raise ValueError("Unsicherer Archivpfad")
        path = root / part
    else:
        path = root
    if ".." in path.parts:
        raise ValueError("Unsicherer Archivpfad")
    for item in (path, *path.parents):
        if item.is_symlink() or item.is_junction():
            raise ValueError("Verknüpfungen sind nicht erlaubt")
    return path.absolute()


def load(path: Path) -> Any:
    if path.name == ".env":
        raise ValueError("Keine Umgebungsdateien")
    return parse_json(safe_path(path).read_bytes())


def new_out(out: Path, *inputs: Path) -> Path:
    out = safe_path(out)
    for source in inputs:
        source = safe_path(source)
        if out == source or (source.is_dir() and out.is_relative_to(source)):
            raise ValueError("Ausgabe muss außerhalb des Originalarchivs liegen")
    out.mkdir(parents=True, exist_ok=False)
    return out


class Metadata(Contract):
    firma: str | None = None
    dokumenttyp: str | None = None
    datum: str | None = None


class Chunk(Metadata):
    id: str
    document: str
    document_hash: str
    text: str
    page: int | None = Field(default=None, gt=0)
    section: str | None = None
    char_start: int = Field(ge=0)
    char_end: int = Field(gt=0)
    word_start: int = Field(ge=0)
    word_end: int = Field(gt=0)


class Corpus(Contract):
    version: int = 1
    chunking_version: str = CHUNKING_VERSION
    size: int = Field(gt=0)
    overlap: int = Field(ge=0)
    chunks: list[Chunk]
    sources: list[dict[str, Any]] = Field(default_factory=list)

    @model_validator(mode="after")
    def valid(self) -> "Corpus":
        if self.overlap >= self.size or len({c.id for c in self.chunks}) != len(self.chunks):
            raise ValueError("Ungültige Chunk-Konfiguration oder doppelte IDs")
        return self


class Anchor(Contract):
    document: str | None = None
    page: int | None = Field(default=None, gt=0)
    section: str | None = None
    phrase: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def valid(self) -> "Anchor":
        if not self.phrase and not (self.document and (self.page or self.section)):
            raise ValueError("Dokument mit Seite/Abschnitt oder Pflichtphrase erforderlich")
        return self

    def matches(self, chunk: Chunk) -> bool:
        return all(
            [
                self.document is None or self.document == chunk.document,
                self.page is None or self.page == chunk.page,
                self.section is None or self.section == chunk.section,
                self.phrase is None or self.phrase in chunk.text,
            ]
        )


class Filter(Contract):
    firma: str | None = None
    document: str | None = None

    def matches(self, chunk: Chunk) -> bool:
        return (self.firma is None or self.firma == chunk.firma) and (
            self.document is None or self.document == chunk.document
        )


class Question(Contract):
    id: str = Field(min_length=1)
    frage: str = Field(min_length=1)
    filter: Filter = Field(default_factory=Filter)
    relevante_anker: list[Anchor]
    fehlt: bool

    @model_validator(mode="after")
    def valid(self) -> "Question":
        if self.fehlt == bool(self.relevante_anker):
            raise ValueError("Goldanker müssen zur Evidenzerwartung passen")
        return self


class Questions(Contract):
    version: int
    questions: list[Question] = Field(min_length=1)

    @model_validator(mode="after")
    def valid(self) -> "Questions":
        if self.version != 1 or len({q.id for q in self.questions}) != len(self.questions):
            raise ValueError("Fragenset-Version oder IDs ungültig")
        return self


class ArchiveClient:
    """Rohbytes und SHA je Versuch; höchstens ein Retry wie im M1.5-Harness.

    HTTP-Transport, Redirectsperre und partielle Lesefehler aus M1.5 wiederverwendet.
    """

    def __init__(self, out: Path, base: str, client: Client = http, timeout: float = 300):
        url = urlsplit(base)
        if (
            url.scheme not in {"http", "https"}
            or not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
            or url.path not in {"", "/"}
            or not math.isfinite(timeout)
            or timeout <= 0
        ):
            raise ValueError("Ungültige Ollama-Konfiguration")
        self.out, self.base, self.client, self.timeout = out, base.rstrip("/"), client, timeout
        self.requests: list[dict[str, Any]] = []
        safe_path(out, "raw").mkdir()

    def fetch(self, endpoint: str, payload: dict[str, Any] | None = None) -> Any:
        if endpoint not in {"/api/version", "/api/tags", "/api/embed"}:
            raise ValueError("Endpunkt nicht erlaubt")
        for attempt in range(2):
            start = time.perf_counter()
            try:
                response = self.client(self.base, endpoint, payload, self.timeout)
            except (HTTPException, URLError, OSError) as exc:
                response = Response(
                    None, exc.partial if isinstance(exc, IncompleteRead) else b"", read_error=True
                )
            name = f"raw/{len(self.requests):06d}.bin"
            safe_path(self.out, name).write_bytes(response.body)
            error = None
            retry = response.read_error or response.status is None
            value = None
            if retry:
                error = "Netzwerk/Lesefehler"
            elif response.status is not None and 200 <= response.status < 300:
                try:
                    value = parse_json(response.body)
                    if not isinstance(value, dict) or value.get("error"):
                        raise ValueError("Ungültige Antwort")
                except (ValueError, UnicodeError):
                    error = "Ungültige API-Antwort"
            else:
                error = "HTTP-Fehler"
                retry = response.status is not None and 500 <= response.status < 600
            self.requests.append(
                {
                    "endpoint": endpoint,
                    "payload": payload,
                    "attempt": attempt + 1,
                    "at": datetime.now(UTC).isoformat(),
                    "status": response.status,
                    "path": name,
                    "sha256": sha(response.body),
                    "size": len(response.body),
                    "error": error,
                    "seconds": time.perf_counter() - start,
                }
            )
            write_json(safe_path(self.out, "requests.json"), self.requests)
            if not error:
                return value
            if not retry or attempt == 1:
                raise ValueError("Ollama-Anfrage fehlgeschlagen; siehe Roharchiv")
        raise AssertionError("Unerreichbar")
