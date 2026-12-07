"""Versioned, frozen IR registry contracts; no network access anywhere."""

import re
from datetime import date
from enum import StrEnum
from typing import Annotated, Literal, Self
from urllib.parse import parse_qsl, urlsplit, urlunsplit

from pydantic import AfterValidator, BaseModel, ConfigDict, model_validator

from research.domain.models import Text, UtcTimestamp

IR_REGISTRY_VERSION: Literal["1.0"] = "1.0"

IrSourceKind = Literal["ir_home", "rss", "sitemap", "report_index", "api"]
IrSourceStatus = Literal["unverified", "verified", "broken", "retired"]
IrOrigin = Literal["sec_filing", "manual"]

# Preferred structured sources first (docs/03 IR-Adapter); ir_home is the fallback.
KIND_PRIORITY: dict[str, int] = {"rss": 0, "sitemap": 1, "report_index": 2, "api": 3, "ir_home": 4}

# Query parameter names that typically carry credentials or signed tokens.
_SECRET_PARAM = re.compile(
    r"(token|secret|passw|pwd|api[_-]?key|apikey|^key$|signature|^sig$|auth|session|"
    r"credential|x-amz-)",
    re.IGNORECASE,
)
_HOST = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*$")


def normalize_ir_url(value: str) -> str:
    """https only, no credentials/secret query parameters; canonical form."""
    raw = value.strip()
    if not raw or any(ch.isspace() for ch in raw):
        raise ValueError("IR-URL ist leer oder enthält Leerzeichen")
    parts = urlsplit(raw)
    if parts.scheme.lower() != "https":
        raise ValueError("IR-URL muss https verwenden")
    if "@" in parts.netloc:
        raise ValueError("IR-URL darf keine Zugangsdaten enthalten")
    host = (parts.hostname or "").rstrip(".")
    if not host or not _HOST.match(host):
        raise ValueError("IR-URL benötigt einen gültigen Host")
    port = parts.port
    netloc = host if port in (None, 443) else f"{host}:{port}"
    for name, _ in parse_qsl(parts.query, keep_blank_values=True):
        if _SECRET_PARAM.search(name):
            raise ValueError("IR-URL darf keine geheimen Query-Parameter enthalten")
    return urlunsplit(("https", netloc, parts.path or "/", parts.query, ""))


IrUrl = Annotated[str, AfterValidator(normalize_ir_url)]


class IrModel(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        validate_default=True,
        json_schema_extra={"x-ir-registry-version": IR_REGISTRY_VERSION},
    )


class IrSource(IrModel):
    """One state of an IR source; each status change is a new immutable record.

    Validity is the half-open interval [valid_from, valid_to). "verified" means
    manually confirmed by a person (time and note mandatory), never fetched.
    """

    version: Literal["1.0"] = IR_REGISTRY_VERSION
    company_id: Text
    url: IrUrl
    kind: IrSourceKind
    status: IrSourceStatus
    origin: IrOrigin
    origin_reference: Text | None = None
    valid_from: date
    valid_to: date | None = None
    verified_at: UtcTimestamp | None = None
    verified_by: Literal["manual"] | None = None
    note: Text | None = None
    recorded_at: UtcTimestamp

    @model_validator(mode="after")
    def validate_rules(self) -> Self:
        if self.valid_to is not None and self.valid_to <= self.valid_from:
            raise ValueError("Gültigkeitszeitraum muss eine positive Länge haben")
        if self.origin == "sec_filing" and self.origin_reference is None:
            raise ValueError("SEC-Herkunft benötigt einen Filing-Verweis")
        if self.status == "verified":
            if self.verified_at is None or self.verified_by != "manual" or self.note is None:
                raise ValueError("Verifikation benötigt Zeitpunkt, 'manual' und Notiz")
        elif self.verified_at is not None or self.verified_by is not None:
            raise ValueError("Verifikationsangaben nur bei Status verified")
        return self

    def valid_on(self, day: date) -> bool:
        return self.valid_from <= day and (self.valid_to is None or day < self.valid_to)


class IrCoverageStatus(StrEnum):
    NONE = "none"
    UNVERIFIED_ONLY = "unverified_only"
    VERIFIED = "verified"
    BROKEN = "broken"


class IrCoverage(IrModel):
    """Per-company overview for the later API (M2.8); missing sources stay visible."""

    version: Literal["1.0"] = IR_REGISTRY_VERSION
    company_id: Text
    day: date
    status: IrCoverageStatus
    source_count: int
