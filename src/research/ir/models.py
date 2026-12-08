"""Versioned, frozen IR registry contracts; no network access anywhere."""

import re
import string
import unicodedata
from collections.abc import Mapping
from datetime import date
from enum import StrEnum
from typing import Annotated, Literal, Self
from urllib.parse import SplitResult, unquote, urlsplit, urlunsplit

from pydantic import AfterValidator, BaseModel, ConfigDict, ValidationError, model_validator

from research.domain.models import Text, UtcTimestamp

# 1.1 (M2.18a): stricter URL validation; no productive data in 1.0 so far.
# 1.2 (M2.18b): point-in-time queries from the event history (default as_known_at),
# verified_at <= recorded_at; payloads 1.1 are no longer readable (no productive data).
# 1.3 (M2.18c): canonical path (RFC 3986), IP/numeric/non-ASCII hosts and port 0 rejected;
# stored URL identity changes, payloads 1.2 are no longer readable (no productive data).
IR_REGISTRY_VERSION: Literal["1.3"] = "1.3"

IrSourceKind = Literal["ir_home", "rss", "sitemap", "report_index", "api"]
IrSourceStatus = Literal["unverified", "verified", "broken", "retired"]
IrOrigin = Literal["sec_filing", "manual"]

# Preferred structured sources first (docs/03 IR-Adapter); ir_home is the fallback.
KIND_PRIORITY: dict[str, int] = {"rss": 0, "sitemap": 1, "report_index": 2, "api": 3, "ir_home": 4}

_HOST = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*$")
# Special-use / non-public names (E95), compared as whole name or label suffix:
# localhost (RFC 6761 6.3), local (RFC 6762 mDNS), home.arpa (RFC 8375), internal
# (ICANN board resolution 2024-07-29, private-use TLD), localdomain (common resolver default).
# RFC 2606 example names stay allowed (test fixtures). Single-label hosts are rejected too.
SPECIAL_USE_SUFFIXES: tuple[str, ...] = (
    "localhost",
    "local",
    "home.arpa",
    "internal",
    "localdomain",
)
# RFC 1035 2.3.4 / RFC 1123 2.1: label <= 63 octets, name <= 253 characters without root dot.
MAX_LABEL_LENGTH = 63
MAX_HOST_LENGTH = 253
# RFC 3986 2.3: unreserved characters (decoded during path normalisation).
_UNRESERVED = frozenset(string.ascii_letters + string.digits + "-._~")

# --- Confidential URL parts (M2.18a; rules and sources in README.md) -------------------
# Names are compared after normalisation: percent-decoding ("+" as space), NFKC,
# tokenisation (non-alphanumerics, camelCase/acronyms, letter/digit), casefold.
# Names that are still non-ASCII after NFKC are rejected (homoglyphs).
# Only parameter NAMES are inspected, never values; error messages stay generic.

# Percent-decoding rounds; a name still changing after this many rounds is rejected.
MAX_DECODE_ROUNDS = 3

# A token equal to one of these marks the name as confidential.
SECRET_TOKENS: frozenset[str] = frozenset(
    {
        "token", "tokens", "secret", "secrets", "password", "passwords", "passwd", "pwd",
        "passw", "pass", "passphrase", "kennwort", "credential", "credentials", "cred",
        "creds", "auth", "authn", "authz", "authorization", "oauth", "apikey", "key", "keys",
        "sig", "sigs", "signature", "signatures", "session", "sessions", "sessionid", "sid",
        "jsessionid", "phpsessid", "aspsessionid", "cfid", "cftoken", "otp", "totp", "mfa",
        "bearer", "jwt", "private", "cookie", "cookies", "nonce", "hmac", "csrf", "xsrf",
        "saml", "ticket", "pin", "pw",
        # CloudFront signed URLs (Policy), Cloudflare token authentication (verify)
        "policy", "verify",
        # CDN signatures/hashes (Tencent sign, Akamai __gda__, generic URL signing)
        "sign", "signed", "hash", "digest", "mac", "urlsig", "tkn", "gda",
    }
)  # fmt: skip
# Stems rejected anywhere in the joined normalised name (all tokens without separators),
# e.g. "userpwd", "sess_id", "awscreds", "idjwt". No exceptions except AUTH_RELEASED_WORDS.
SECRET_SUBSTRINGS: tuple[str, ...] = (
    "token", "secret", "passw", "pwd", "pass", "credential", "creds", "apikey",
    "privatekey", "privkey", "passkey", "signature", "jwt", "bearer", "session", "sessid",
    "otp", "saml", "cookie", "nonce",
    # Akamai EdgeAuth tokens; RFC 7521/7523 client assertions; RFC 7636 PKCE verifier
    "hdnts", "hdnea", "assertion", "verifier",
    # hash names split at letter/digit boundaries ("md5" -> md, 5), so match joined
    "md5", "sha1", "sha256", "urlsig",
)  # fmt: skip
# "auth" is a stem as well; whole tokens from this list are ignored for it.
AUTH_RELEASED_WORDS: frozenset[str] = frozenset(
    {"author", "authors", "authority", "authorities", "authorship", "authored"}
)
# "key": rejected anywhere in the joined name ("accountkey", "key1", "keyfigures",
# "key_figures", "monkey"); only whole tokens from this list are ignored for it.
KEY_RELEASED_WORDS: frozenset[str] = frozenset({"keyword", "keywords"})
# Whole normalised names (tokens joined) that are confidential (S3/GCS V2 signed URLs).
SECRET_COMPACT_NAMES: frozenset[str] = frozenset({"googleaccessid", "awsaccesskeyid"})
# Signed-URL prefixes of AWS SigV4 (X-Amz-*) and Google Cloud Storage V4 (X-Goog-*).
SIGNED_URL_PREFIXES: tuple[str, ...] = ("xamz", "xgoog")
# "code" is confidential only as the whole name (OAuth) or with one of these qualifiers
# (as a token, or directly before "code" at the end of the joined name), so that
# country_code, zipcode, postcode, currencycode or langcode stay valid.
CODE_QUALIFIERS: frozenset[str] = frozenset(
    {
        "auth", "authorization", "oauth", "access", "verification", "verify", "activation",
        "reset", "confirm", "confirmation", "login", "security", "otp", "mfa", "pass", "sms",
        "invite", "promo", "pin", "twofa", "2fa", "recovery",
    }
)  # fmt: skip
# Azure SAS: "sv" (signed version) together with one of these marks a signed URL.
AZURE_SAS_COMPANIONS: frozenset[str] = frozenset({"se", "sp", "sr", "st", "srt", "ss", "spr"})
# Expiry parameters: next to any other parameter of the same group (query or fragment)
# they mark a signed, time-limited link (nginx secure_link, Limelight h/e, CloudFront
# Expires); IR sources are permanent addresses, so expiry times are never legitimate.
EXPIRY_TOKENS: frozenset[str] = frozenset(
    {"expires", "expiry", "expire", "exp", "e", "ttl", "deadline"}
)
EXPIRY_COMPACT_NAMES: frozenset[str] = frozenset({"validuntil"})

_SECRET_PART_MESSAGE = (
    "IR-URL enthält einen vertraulich wirkenden Parameter (Query, Matrix oder Fragment)"
)


def _decode_name(raw: str) -> str:
    """Percent-decode up to MAX_DECODE_ROUNDS times ("+" counts as space)."""
    current = raw
    for _ in range(MAX_DECODE_ROUNDS):
        decoded = unquote(current.replace("+", " "))
        if decoded == current:
            return current
        current = decoded
    if unquote(current.replace("+", " ")) != current:
        raise ValueError(_SECRET_PART_MESSAGE)  # encoded deeper than the limit
    return current


def _split_tokens(text: str) -> list[str]:
    """Split at non-alphanumerics, camelCase/acronym and letter/digit boundaries.

    Character-based on purpose: no regex replacement strings (M2.18 review-2).
    """
    tokens: list[str] = []
    current: list[str] = []
    for index, char in enumerate(text):
        if not char.isalnum():
            if current:
                tokens.append("".join(current))
                current = []
            continue
        if current:
            prev = current[-1]
            nxt = text[index + 1] if index + 1 < len(text) else ""
            boundary = (
                prev.isalpha() != char.isalpha()
                or (prev.islower() and char.isupper())
                or (prev.isupper() and char.isupper() and nxt.islower())
            )
            if boundary:
                tokens.append("".join(current))
                current = []
        current.append(char)
    if current:
        tokens.append("".join(current))
    return [token.casefold() for token in tokens]


def _normalized_name(raw_name: str) -> str:
    return unicodedata.normalize("NFKC", _decode_name(raw_name))


def _name_tokens(raw_name: str) -> list[str]:
    return _split_tokens(_normalized_name(raw_name))


def _is_code_secret(tokens: list[str], compact: str) -> bool:
    if compact == "code":
        return True
    if "code" in tokens and CODE_QUALIFIERS.intersection(tokens):
        return True
    return any(compact.endswith((f"{q}code", f"{q}codes")) for q in CODE_QUALIFIERS)


def _is_key_secret(tokens: list[str]) -> bool:
    return "key" in "".join(token for token in tokens if token not in KEY_RELEASED_WORDS)


def _is_secret_name(raw_name: str) -> bool:
    normalized = _normalized_name(raw_name)
    # Control characters (C0, DEL, C1) would otherwise act as separators ("tok%00en").
    if any(unicodedata.category(char) == "Cc" for char in normalized):
        return True
    # Homoglyphs NFKC does not fold (Cyrillic "о", "İ") cannot be compared reliably.
    if not normalized.isascii():
        return True
    tokens = _split_tokens(normalized)
    if not tokens:
        return False
    compact = "".join(tokens)
    if compact in SECRET_COMPACT_NAMES or compact.startswith(SIGNED_URL_PREFIXES):
        return True
    if any(token in SECRET_TOKENS for token in tokens):
        return True
    if any(stem in compact for stem in SECRET_SUBSTRINGS):
        return True
    if "auth" in "".join(token for token in tokens if token not in AUTH_RELEASED_WORDS):
        return True
    return _is_key_secret(tokens) or _is_code_secret(tokens, compact)


def _pair_names(text: str, separators: str, *, require_equals: bool) -> list[str]:
    pieces = [text]
    for separator in separators:
        pieces = [part for piece in pieces for part in piece.split(separator)]
    return [
        piece.partition("=")[0]
        for piece in pieces
        if piece and (not require_equals or "=" in piece)
    ]


def _is_expiring_group(names: list[str]) -> bool:
    """An expiry parameter plus at least one further parameter (signed, expiring URL)."""
    if len(names) < 2:
        return False
    for name in names:
        tokens = _name_tokens(name)
        if EXPIRY_TOKENS.intersection(tokens) or "".join(tokens) in EXPIRY_COMPACT_NAMES:
            return True
    return False


def _check_url_parts(path: str, query: str, fragment: str) -> None:
    """Reject confidential-looking query, matrix (RFC 3986 ';') or fragment parameter names."""
    query_names = _pair_names(query, "&;", require_equals=False)
    matrix_names: list[str] = []
    for segment in path.split("/"):
        params = _decode_name(segment).split(";")[1:]
        matrix_names.extend(param.partition("=")[0] for param in params if param)
    # Decode first (same logic as names) so "%3D"/"%26" cannot hide a parameter.
    fragment_names = _pair_names(_decode_name(fragment), "&;?", require_equals=True)
    for name in (*query_names, *matrix_names, *fragment_names):
        if _is_secret_name(name):
            raise ValueError(_SECRET_PART_MESSAGE)
    if _is_expiring_group(query_names) or _is_expiring_group(fragment_names):
        raise ValueError(_SECRET_PART_MESSAGE)
    compact_query = {"".join(_name_tokens(name)) for name in query_names}
    if "sv" in compact_query and AZURE_SAS_COMPANIONS.intersection(compact_query):
        raise ValueError(_SECRET_PART_MESSAGE)


def _split_url(raw: str) -> tuple[SplitResult, str | None, int | None] | None:
    """urlsplit plus hostname/port; any parser error becomes None (its text may echo input)."""
    try:
        parts = urlsplit(raw)
        return parts, parts.hostname, parts.port
    except ValueError:
        return None


def _normalize_percent(path: str) -> str:
    """RFC 3986 6.2.2.1/6.2.2.2: decode unreserved octets, upper-case all other hex digits."""
    out: list[str] = []
    index = 0
    while index < len(path):
        char = path[index]
        if char != "%":
            out.append(char)
            index += 1
            continue
        digits = path[index + 1 : index + 3]
        if len(digits) != 2 or any(d not in string.hexdigits for d in digits):
            raise ValueError("IR-URL enthält eine ungültige Prozentkodierung")
        decoded = chr(int(digits, 16))
        out.append(decoded if decoded in _UNRESERVED else "%" + digits.upper())
        index += 3
    return "".join(out)


def _remove_dot_segments(path: str) -> str:
    """RFC 3986 5.2.4 for an absolute path (input starts with "/")."""
    output: list[str] = []
    buffer = path
    while buffer:
        if buffer.startswith("../"):
            buffer = buffer[3:]
        elif buffer.startswith("./"):
            buffer = buffer[2:]
        elif buffer.startswith("/./"):
            buffer = buffer[2:]
        elif buffer == "/.":
            buffer = "/"
        elif buffer.startswith("/../"):
            buffer = buffer[3:]
            if output:
                output.pop()
        elif buffer == "/..":
            buffer = "/"
            if output:
                output.pop()
        elif buffer in (".", ".."):
            buffer = ""
        else:
            end = buffer.find("/", 1)
            end = len(buffer) if end == -1 else end
            output.append(buffer[:end])
            buffer = buffer[end:]
    return "".join(output)


def normalize_ir_path(path: str) -> str:
    """Canonical path: percent normalisation first (so %2e is a dot), then dot segments."""
    if "\\" in path:  # WHATWG treats "\" as "/" for https: ambiguous, so never stored
        raise ValueError("IR-URL enthält einen umgekehrten Schrägstrich")
    if not path:
        return "/"
    return _remove_dot_segments(_normalize_percent(path)) or "/"


def _ipv4_number(part: str) -> int | None:
    """WHATWG URL "IPv4 number parser": decimal, 0x hex (may be empty), leading-0 octal."""
    radix = 10
    if part[:2] in ("0x", "0X"):
        part, radix = part[2:], 16
    elif len(part) > 1 and part[0] == "0":
        part, radix = part[1:], 8
    if not part:
        return 0
    allowed = {10: string.digits, 16: string.hexdigits, 8: string.octdigits}[radix]
    if any(char not in allowed for char in part):
        return None
    return int(part, radix)


def is_ipv4_literal(host: str) -> bool:
    """True if a WHATWG URL parser reads host as an IPv4 address (all spellings)."""
    labels = host.split(".")
    if len(labels) > 1 and labels[-1] == "":
        labels.pop()  # one trailing dot
    if not labels or len(labels) > 4 or any(label == "" for label in labels):
        return False
    numbers = [_ipv4_number(label) for label in labels]
    if any(number is None for number in numbers):
        return False
    values = [number for number in numbers if number is not None]
    if any(value > 255 for value in values[:-1]):
        return False
    return values[-1] < 1 << (8 * (5 - len(values)))


def _ends_in_number(host: str) -> bool:
    """WHATWG "ends in a number": last label all digits or a 0x hex number."""
    last = host.split(".")[-1].lower()
    return last.isdigit() or (
        last.startswith("0x") and all(c in string.hexdigits for c in last[2:])
    )


def _check_host(netloc: str, hostname: str | None) -> str:
    """Reject IP literals, numeric last labels, non-ASCII and over-long names; return host."""
    if "[" in netloc or "]" in netloc:
        raise ValueError("IR-URL darf kein IP-Literal als Host verwenden")
    if not hostname:
        raise ValueError("IR-URL benötigt einen gültigen Host")
    host = hostname[:-1] if hostname.endswith(".") else hostname  # only one root dot
    if is_ipv4_literal(host):
        raise ValueError("IR-URL darf kein IP-Literal als Host verwenden")
    if not _HOST.match(host):
        raise ValueError("IR-URL benötigt einen gültigen Host")
    if len(host) > MAX_HOST_LENGTH or any(
        len(label) > MAX_LABEL_LENGTH for label in host.split(".")
    ):
        raise ValueError("IR-URL-Host überschreitet die zulässige Länge")
    if _ends_in_number(host):
        raise ValueError("IR-URL-Host: letztes Label darf nicht numerisch sein")
    if any(host == name or host.endswith("." + name) for name in SPECIAL_USE_SUFFIXES):
        raise ValueError("IR-URL-Host ist reserviert oder nicht öffentlich")
    if "." not in host:
        raise ValueError("IR-URL-Host braucht mindestens einen Punkt (kein einlabeliger Name)")
    return host


def normalize_ir_url(value: str) -> str:
    """https only, no credentials or confidential URL parts; canonical form."""
    # E95: only outer U+0020 spaces are trimmed (documented, tested); everything else is
    # checked on the raw text, before urlsplit drops C0 or str.lower() folds the Kelvin sign.
    raw = value.strip(" ")
    if not raw.isascii():
        raise ValueError("IR-URL muss ASCII sein (prozentkodiert, IDN als Punycode xn--)")
    if not raw or any(ord(ch) <= 0x20 or ord(ch) == 0x7F for ch in raw):
        raise ValueError("IR-URL ist leer oder enthält Leer- oder Steuerzeichen")
    parsed = _split_url(raw)
    if parsed is None:  # raised outside the except block: no cause/context with the input
        raise ValueError("IR-URL ist syntaktisch ungültig (Host oder Port)")
    parts, hostname, port = parsed
    if parts.scheme.lower() != "https":
        raise ValueError("IR-URL muss https verwenden")
    if "@" in parts.netloc:
        raise ValueError("IR-URL darf keine Zugangsdaten enthalten")
    host = _check_host(parts.netloc, hostname)
    if port == 0:
        raise ValueError("IR-URL: Port 0 ist ungültig")
    netloc = host if port in (None, 443) else f"{host}:{port}"
    _check_url_parts(parts.path, parts.query, parts.fragment)
    return urlunsplit(("https", netloc, normalize_ir_path(parts.path), parts.query, ""))


IrUrl = Annotated[str, AfterValidator(normalize_ir_url)]


class IrModel(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        validate_default=True,
        hide_input_in_errors=True,
        json_schema_extra={"x-ir-registry-version": IR_REGISTRY_VERSION},
    )

    @classmethod
    def from_input(cls, data: Mapping[str, object]) -> Self:
        """Safe entry point for external input (UI/API, M2.8).

        Pydantic keeps the input in ValidationError.errors()/json() even with
        hide_input_in_errors; this path raises IrInputError with field names only,
        created outside the except block so __cause__ and __context__ stay None.
        """
        fields: list[str] = []
        try:
            return cls.model_validate(data)
        except ValidationError as error:
            details = error.errors(include_url=False, include_context=False, include_input=False)
            fields = sorted({_field_label(cls, detail["loc"]) for detail in details})
        raise IrInputError("ungültige IR-Eingabe; betroffene Felder: " + ", ".join(fields))


class IrInputError(ValueError):
    """Invalid IR input; the message names fields only, never values."""


def _field_label(model: type[BaseModel], loc: tuple[int | str, ...]) -> str:
    if not loc:
        return "Modellregel"
    first = loc[0]
    return first if isinstance(first, str) and first in model.model_fields else "unbekanntes Feld"


class IrSource(IrModel):
    """One state of an IR source; each status change is a new immutable record.

    Validity is the half-open interval [valid_from, valid_to). "verified" means
    manually confirmed by a person (time and note mandatory), never fetched.
    """

    version: Literal["1.3"] = IR_REGISTRY_VERSION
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
        if self.verified_at is not None and self.verified_at > self.recorded_at:
            # E76: verified_at is the real check time; it cannot lie after recording.
            raise ValueError("Prüfzeitpunkt liegt nach dem Erfassungszeitpunkt")
        return self

    def valid_on(self, day: date) -> bool:
        return self.valid_from <= day and (self.valid_to is None or day < self.valid_to)


class IrQueryMode(StrEnum):
    """Point-in-time query modes (M2.18b, E76); see README.

    AS_KNOWN_AT: only events recorded up to the end of the day (UTC) - reproduces
    earlier analyses; default for automatic runs. AS_VALID_ON: business validity from
    the most recent knowledge; sources recorded later are flagged ``retroactive``.
    """

    AS_KNOWN_AT = "as_known_at"
    AS_VALID_ON = "as_valid_on"


class IrSourceOnDay(IrSource):
    """Derived (never stored) view: the state of one source on a query day."""

    mode: IrQueryMode
    retroactive: bool = False


class IrCoverageStatus(StrEnum):
    NONE = "none"
    UNVERIFIED_ONLY = "unverified_only"
    VERIFIED = "verified"
    BROKEN = "broken"


class IrCoverage(IrModel):
    """Per-company overview for the later API (M2.8); missing sources stay visible."""

    version: Literal["1.3"] = IR_REGISTRY_VERSION
    company_id: Text
    day: date
    status: IrCoverageStatus
    source_count: int
    mode: IrQueryMode = IrQueryMode.AS_KNOWN_AT
    retroactive_count: int = 0
    # F17: sources as_known_at would deliver but as_valid_on drops (later knowledge only).
    retroactively_removed_count: int = 0
