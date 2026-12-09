"""Frozen contracts for share counts per class and economic equivalence (M2.15a)."""

import hashlib
from datetime import date
from typing import Annotated, Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from research.domain.models import Accession, Cik, ExactDecimal, Sha256, Text

from .text import MIN_EXCERPT_CHARS, check_excerpt, decode_document

SHARES_VERSION: Final = "1.2.0"
SharesVersion = Literal["1.0.0", "1.1.0", "1.2.0"]
DEFAULT_CONCEPTS: tuple[str, ...] = ("dei:EntityCommonStockSharesOutstanding",)
CLASS_AXIS = "us-gaap:StatementClassOfStockAxis"

PositiveDecimal = Annotated[ExactDecimal, Field(gt=0)]
SkipReason = Literal[
    "unknown_format",
    "invalid_value",
    "invalid_scale",
    "invalid_sign",
    "extra_dimension",
    "not_instant",
    "unit_not_shares",
    "unknown_unit",
    "unknown_context",
    "entity_mismatch",
    "nil",
    "negative_count",
    "unresolved_prefix",
]
ClassStatus = Literal["class", "class_like", "no_class", "unknown", "other_entity"]
# Skipped facts with these statuses block a sum (same or unknown instant): no partial sums.
BLOCKING_CLASS_STATUSES: frozenset[ClassStatus] = frozenset({"class", "class_like", "unknown"})
NotAssessableReason = Literal[
    "no_count",
    "conflict",
    "missing_class",
    "mixed_instants",
    "instant_after_day",
    "unknown_member",
    "missing_ratio",
    "ambiguous",
    "skipped_class_fact",
    "mapping_mismatch",
    "inexact",
]


class SharesModel(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        validate_default=True,
        json_schema_extra={"x-shares-version": SHARES_VERSION},
    )


class ShareClassCount(SharesModel):
    """One iXBRL fact: shares outstanding of one class (``class_member`` None = no dimension)."""

    concept: Text
    class_member: Text | None
    class_member_namespace: str | None = None
    instant: date
    value: ExactDecimal
    unit: Literal["shares"] = "shares"
    fact_id: Text
    context_id: Text
    hidden: Annotated[bool, Field(strict=True)]
    raw_text: str
    format: Text | None
    scale: Annotated[int, Field(strict=True)]
    decimals: Text | None


class SkippedFact(SharesModel):
    """Unused fact. ``class_status``: context carries the class axis (``class``), an axis with
    the class axis' local name in another namespace (``class_like``), no class axis
    (``no_class``), is missing or has an unbound prefix (``unknown``) or belongs to another
    entity without class axis (``other_entity``; with class axis it keeps ``class``,
    ``class_like`` or ``unknown`` and reason ``entity_mismatch``, F22); ``instant`` is None
    without an instant period."""

    fact_id: Text | None
    concept: Text
    context_id: Text | None
    reason_code: SkipReason
    reason: Text
    class_status: ClassStatus
    class_member: Text | None = None
    instant: date | None = None


class ShareCountConflict(SharesModel):
    """Same concept, class and instant reported with different values; nothing is chosen."""

    concept: Text
    class_member: Text | None
    instant: date
    fact_ids: tuple[Text, ...]
    values: tuple[ExactDecimal, ...]


class ShareCountExtraction(SharesModel):
    """Result of one document. ``class_members``: classes with a usable context (document order),
    including those whose value was skipped or conflicting."""

    version: SharesVersion = SHARES_VERSION
    accession: Accession
    cik: Cik
    counts: tuple[ShareClassCount, ...]
    skipped: tuple[SkippedFact, ...]
    conflicts: tuple[ShareCountConflict, ...]
    class_members: tuple[Text | None, ...]


class ShareEvidence(SharesModel):
    """Evidence rule E80: ``official_filing`` only with accession and a verbatim excerpt found in
    the visible document text (use :meth:`from_filing`); otherwise ``manual_confirmed`` with note.

    Direct construction of ``official_filing`` checks only the form (it is meant for reloading
    evidence already verified by :meth:`from_filing`, see README)."""

    origin: Literal["official_filing", "manual_confirmed"]
    accession: Accession | None = None
    excerpt: Text | None = None
    document_sha256: Sha256 | None = None
    note: Text | None = None

    @model_validator(mode="after")
    def validate_origin(self) -> Self:
        official = (self.accession, self.excerpt, self.document_sha256)
        if self.origin == "official_filing":
            if any(value is None for value in official) or self.note is not None:
                raise ValueError("official_filing benötigt Accession, Auszug und Dokument-Hash")
            assert self.excerpt is not None
            if len(self.excerpt.replace(" ", "")) < MIN_EXCERPT_CHARS:
                raise ValueError(f"Auszug zu kurz (mindestens {MIN_EXCERPT_CHARS} Zeichen)")
        elif self.note is None or any(value is not None for value in official):
            raise ValueError("manual_confirmed benötigt eine Notiz und keinen Dokumentbeleg")
        return self

    @classmethod
    def from_filing(cls, document: bytes | str, *, accession: str, excerpt: str) -> Self:
        text = decode_document(document)
        needle = check_excerpt(text, excerpt)
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        return cls(
            origin="official_filing", accession=accession, excerpt=needle, document_sha256=digest
        )

    @classmethod
    def manual(cls, note: str) -> Self:
        if not note.strip():
            raise ValueError("manual_confirmed benötigt eine Notiz")
        return cls(origin="manual_confirmed", note=note.strip())


class _Interval(SharesModel):
    valid_from: date
    valid_to: date | None = None

    @model_validator(mode="after")
    def validate_interval(self) -> Self:
        if self.valid_to is not None and self.valid_to <= self.valid_from:
            raise ValueError("Zeitraum [valid_from, valid_to) muss eine positive Länge haben")
        return self

    def covers(self, day: date) -> bool:
        return self.valid_from <= day and (self.valid_to is None or day < self.valid_to)


class ShareClassMapping(_Interval):
    """Class member of an issuer (CIK) → security, half-open period, evidence.

    ``class_member`` None: single-class issuer reporting without class dimension."""

    cik: Cik
    class_member: Text | None
    security_id: Text
    evidence: ShareEvidence


class ShareClassEquivalence(_Interval):
    """Economic claims per share of ``security_id`` relative to one base share (ratio > 0).

    A conversion right is not economic equivalence (README)."""

    security_id: Text
    base_security_id: Text
    ratio: PositiveDecimal
    evidence: ShareEvidence

    @model_validator(mode="after")
    def validate_pair(self) -> Self:
        if self.security_id == self.base_security_id:
            raise ValueError("Basis ist implizit 1; keine Gleichwertigkeit mit sich selbst")
        return self


class EconomicInput(SharesModel):
    class_member: Text | None
    security_id: Text
    fact_id: Text
    count: ExactDecimal
    ratio: ExactDecimal
    product: ExactDecimal


class EconomicWarning(SharesModel):
    """Notice that does not change the result (e.g. reported total ≠ sum of class counts)."""

    code: Literal["total_mismatch"]
    message: Text


class EconomicShareCount(SharesModel):
    """Economic share count in base shares. Structured provenance (M2.15b2, 1.2.0):
    ``accession`` of the counted document, ``concept`` of the counts and ``sources`` = the
    evidence objects of the mappings and ratios used (deduplicated, in input order)."""

    version: SharesVersion = SHARES_VERSION
    status: Literal["ok", "not_assessable"]
    value: ExactDecimal | None
    base_security_id: Text
    day: date
    instant: date | None
    formula: str
    inputs: tuple[EconomicInput, ...]
    evidence: tuple[Text, ...]
    reason_code: NotAssessableReason | None = None
    reason: Text | None = None
    warnings: tuple[EconomicWarning, ...] = ()
    accession: Accession | None = None
    concept: Text | None = None
    sources: tuple[ShareEvidence, ...] = ()
    # M2.15b2 fix-1: class members of the counted document (empty = no class dimension) and
    # its latest reported date; also for not_assessable results (explains a class lock).
    class_members: tuple[Text, ...] = ()
    document_instant: date | None = None
    # M2.15b2b fix-1: fact IDs ("?" without ID) of skipped class-like facts of the document
    # (class, class_like, unknown; any instant) - such a document is never single-class.
    class_like_skipped: tuple[Text, ...] = ()

    @model_validator(mode="after")
    def validate_status(self) -> Self:
        ok = self.status == "ok"
        if ok != (self.value is not None) or ok == (self.reason_code is not None):
            raise ValueError("ok braucht einen Wert, not_assessable einen Grund")
        if not ok and self.sources:
            raise ValueError("not_assessable verwendet keine Belege")
        if (self.reason_code is None) != (self.reason is None):
            raise ValueError("Grundcode und Grund gehören zusammen")
        return self
