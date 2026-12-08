"""Inline XBRL parser: share counts per class (standard library ``html.parser`` only)."""

import re
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, DecimalException
from html.parser import HTMLParser

from .models import (
    CLASS_AXIS,
    DEFAULT_CONCEPTS,
    ClassStatus,
    ShareClassCount,
    ShareCountConflict,
    ShareCountExtraction,
    SkippedFact,
    SkipReason,
)
from .text import decode_document

_CIK_SCHEME = "http://www.sec.gov/CIK"
_DOT_DECIMAL = re.compile(r"(?:[0-9]{1,3}(?:[,  ][0-9]{3})+|[0-9]+)(?:\.[0-9]+)?")
_COMMA_DECIMAL = re.compile(r"(?:[0-9]{1,3}(?:[.  ][0-9]{3})+|[0-9]+)(?:,[0-9]+)?")
_PLAIN_DECIMAL = re.compile(r"[0-9]+(?:\.[0-9]*)?|\.[0-9]+")
_DASHES = frozenset("-‐‑‒–—―−﹘﹣－")
_SCALE = re.compile(r"-?[0-9]{1,3}")
# Plausible scale for share counts (units up to trillions, fractions down to 10^-12);
# larger magnitudes are treated as invalid instead of risking Decimal overflow.
MAX_ABS_SCALE = 12


@dataclass
class _Context:
    identifier: str = ""
    scheme: str = ""
    instant: str | None = None
    start: str | None = None
    end: str | None = None
    explicit: list[tuple[str, str]] = field(default_factory=list)
    typed: list[str] = field(default_factory=list)


@dataclass
class _Unit:
    measures: list[str] = field(default_factory=list)
    divide: bool = False


@dataclass
class _Fact:
    attrs: dict[str, str]
    hidden: bool
    parts: list[str] = field(default_factory=list)


class _Collector(HTMLParser):
    """Collects contexts, units and ix:nonFraction facts in document order."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.contexts: dict[str, _Context] = {}
        self.units: dict[str, _Unit] = {}
        self.facts: list[_Fact] = []
        self.namespaces: dict[str, str] = {}
        self._header = 0
        self._hidden = 0
        self._open: list[_Fact] = []
        self._context: _Context | None = None
        self._unit: _Unit | None = None
        self._capture: str | None = None
        self._dimension = ""
        self._buffer: list[str] = []

    def _declare(self, values: dict[str, str]) -> None:
        # Prefix → namespace URI; the first declaration of a prefix wins (document scope).
        for key, value in values.items():
            if key.startswith("xmlns:"):
                self.namespaces.setdefault(key[len("xmlns:") :], value.strip())

    def resolve(self, qname: str) -> tuple[str, str]:
        """(namespace URI, local name); undeclared prefixes stay as literal ``?prefix``."""
        prefix, _, local = qname.strip().rpartition(":")
        if not prefix:
            return "", local
        uri = self.namespaces.get(prefix)
        return (uri, local) if uri else (f"?{prefix}", local)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key: value or "" for key, value in attrs}
        self._declare(values)
        if tag == "ix:header":
            self._header += 1
        elif tag == "ix:hidden":
            self._hidden += 1
        elif tag == "ix:nonfraction":
            item = _Fact(values, hidden=self._hidden > 0)
            self.facts.append(item)
            self._open.append(item)
        elif self._header:
            self._xbrl_start(tag.rsplit(":", 1)[-1], values)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key: value or "" for key, value in attrs}
        self._declare(values)
        if tag == "ix:nonfraction":
            self.facts.append(_Fact(values, hidden=self._hidden > 0))

    def _xbrl_start(self, local: str, values: dict[str, str]) -> None:
        if local == "context":
            self._context = _Context()
            self.contexts[values.get("id", "")] = self._context
        elif local == "unit":
            self._unit = _Unit()
            self.units[values.get("id", "")] = self._unit
        elif local == "divide" and self._unit is not None:
            self._unit.divide = True
        elif local == "typedmember" and self._context is not None:
            self._context.typed.append(values.get("dimension", ""))
        elif local in {
            "identifier",
            "instant",
            "startdate",
            "enddate",
            "explicitmember",
            "measure",
        }:
            if local == "identifier" and self._context is not None:
                self._context.scheme = values.get("scheme", "")
            self._capture, self._dimension, self._buffer = local, values.get("dimension", ""), []

    def handle_endtag(self, tag: str) -> None:
        if tag == "ix:header":
            self._header -= 1
        elif tag == "ix:hidden":
            self._hidden -= 1
        elif tag == "ix:nonfraction":
            if self._open:
                self._open.pop()
        elif self._header:
            self._xbrl_end(tag.rsplit(":", 1)[-1])

    def _xbrl_end(self, local: str) -> None:
        if local == "context":
            self._context = None
        elif local == "unit":
            self._unit = None
        elif local == self._capture:
            text = "".join(self._buffer).strip()
            self._capture = None
            context, unit = self._context, self._unit
            if local == "measure" and unit is not None:
                unit.measures.append(text)
            elif context is not None:
                if local == "identifier":
                    context.identifier = text
                elif local == "instant":
                    context.instant = text
                elif local == "startdate":
                    context.start = text
                elif local == "enddate":
                    context.end = text
                elif local == "explicitmember":
                    context.explicit.append((self._dimension, text))

    def handle_data(self, data: str) -> None:
        for item in self._open:
            item.parts.append(data)
        if self._capture is not None:
            self._buffer.append(data)


class _Skip(Exception):
    def __init__(self, code: SkipReason, reason: str) -> None:
        super().__init__(reason)
        self.code: SkipReason = code
        self.reason = reason


def _number(text: str, fmt: str | None) -> Decimal:
    """Transformation per Inline XBRL TR 4 (subset); unknown formats are never guessed."""
    raw = text.strip()
    if fmt == "ixt:fixed-zero":
        return Decimal(0)
    if fmt == "ixt:zerodash":
        if len(raw) == 1 and raw in _DASHES:
            return Decimal(0)
        raise _Skip("invalid_value", f"zerodash erwartet einen Strich, nicht {raw!r}")
    if fmt is None:
        pattern, group, point = _PLAIN_DECIMAL, "", "."
    elif fmt == "ixt:num-dot-decimal":
        pattern, group, point = _DOT_DECIMAL, ",  ", "."
    elif fmt == "ixt:num-comma-decimal":
        pattern, group, point = _COMMA_DECIMAL, ".  ", ","
    else:
        raise _Skip("unknown_format", f"Unbekanntes Format {fmt!r}; nicht interpretiert")
    if not pattern.fullmatch(raw):
        raise _Skip("invalid_value", f"Wert {raw!r} passt nicht zu Format {fmt or 'ohne'}")
    digits = "".join(char for char in raw if char not in group).replace(point, ".")
    return Decimal(digits)


def _scaled(value: Decimal, scale: int) -> Decimal:
    result = value.scaleb(scale)
    if result == 0:
        return Decimal(0)
    if result == result.to_integral_value():
        return result.quantize(Decimal(1))
    return result.normalize()


def _date(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def parse_share_class_counts(
    document: bytes | str,
    *,
    accession: str,
    cik: str | int,
    concepts: Collection[str] = DEFAULT_CONCEPTS,
    class_axis: str = CLASS_AXIS,
) -> ShareCountExtraction:
    """Share counts of the configured concepts per class member of ``class_axis``.

    Facts with other dimensions, non-instant periods, other entities, non-share units,
    unknown formats or invalid values are skipped with a reason. Different values for the
    same concept, class and instant become a conflict (no value chosen)."""
    probe = ShareCountExtraction.model_validate(
        {
            "accession": accession,
            "cik": cik,
            "counts": (),
            "skipped": (),
            "conflicts": (),
            "class_members": (),
        }
    )
    collector = _Collector()
    collector.feed(decode_document(document))
    collector.close()

    wanted = {collector.resolve(concept): concept for concept in concepts}
    axis = collector.resolve(class_axis)
    counts: list[ShareClassCount] = []
    skipped: list[SkippedFact] = []
    members: list[str | None] = []
    position = 0
    for item in collector.facts:
        concept = wanted.get(collector.resolve(item.attrs.get("name", "")))
        if concept is None:
            continue
        position += 1
        fact_id = item.attrs.get("id") or f"@{position}"
        context_id = item.attrs.get("contextref") or None
        info = _context_info(collector, context_id, probe.cik, axis)
        # Classes are recorded before any usability check (no partial sums later).
        if info.status == "class" and info.member not in members:
            members.append(info.member)
        try:
            instant = _check_context(collector, info, axis)
            if info.member is None and None not in members:
                members.append(None)
            counts.append(_count(collector, item, concept, fact_id, info.member, instant))
        except _Skip as skip:
            skipped.append(
                SkippedFact(
                    fact_id=fact_id,
                    concept=concept,
                    context_id=context_id,
                    reason_code=skip.code,
                    reason=skip.reason,
                    class_status=info.status,
                    class_member=info.member,
                    instant=info.instant,
                )
            )
    kept, conflicts = _resolve_duplicates(counts)
    return ShareCountExtraction(
        accession=probe.accession,
        cik=probe.cik,
        counts=tuple(kept),
        skipped=tuple(skipped),
        conflicts=tuple(conflicts),
        class_members=tuple(members),
    )


@dataclass(frozen=True)
class _ContextInfo:
    context: _Context | None
    status: ClassStatus
    member: str | None
    instant: date | None


def _context_info(
    collector: _Collector, context_id: str | None, cik: str, axis: tuple[str, str]
) -> _ContextInfo:
    context = collector.contexts.get(context_id or "")
    if context is None:
        return _ContextInfo(None, "unknown", None, None)
    instant = None if context.start or context.end else _date(context.instant)
    if context.scheme != _CIK_SCHEME or context.identifier.zfill(10) != cik:
        return _ContextInfo(context, "other_entity", None, instant)
    on_axis = [member for dim, member in context.explicit if collector.resolve(dim) == axis]
    if on_axis:
        return _ContextInfo(context, "class", on_axis[0] or None, instant)
    return _ContextInfo(context, "no_class", None, instant)


def _check_context(collector: _Collector, info: _ContextInfo, axis: tuple[str, str]) -> date:
    context = info.context
    if context is None:
        raise _Skip("unknown_context", "Kontext nicht gefunden")
    if info.status == "other_entity":
        raise _Skip("entity_mismatch", "Kontext gehört nicht zur angegebenen CIK")
    if info.instant is None:
        raise _Skip("not_instant", "Kein Stichtag (instant) im Kontext")
    others = [dim for dim, _ in context.explicit if collector.resolve(dim) != axis]
    if others or context.typed or len(context.explicit) > 1:
        raise _Skip(
            "extra_dimension", "Weitere Dimensionen außer der Klassenachse: nicht verwendet"
        )
    if info.status == "class" and info.member is None:
        raise _Skip("extra_dimension", "Leeres Klassen-Member")
    return info.instant


def _count(
    collector: _Collector,
    item: _Fact,
    concept: str,
    fact_id: str,
    member: str | None,
    instant: date,
) -> ShareClassCount:
    unit_id = item.attrs.get("unitref", "")
    unit = collector.units.get(unit_id)
    if unit is None:
        raise _Skip("unknown_unit", f"Einheit {unit_id!r} nicht gefunden")
    if unit.divide or [m.rsplit(":", 1)[-1] for m in unit.measures] != ["shares"]:
        raise _Skip("unit_not_shares", f"Einheit {unit_id!r} ist nicht shares")
    if item.attrs.get("xsi:nil", "").strip() == "true":
        raise _Skip("nil", "Fakt ist xsi:nil (kein Wert berichtet)")
    scale_text = item.attrs.get("scale", "0").strip()
    if not _SCALE.fullmatch(scale_text) or abs(int(scale_text)) > MAX_ABS_SCALE:
        raise _Skip("invalid_scale", f"Ungültiges scale {scale_text!r}")
    sign = item.attrs.get("sign")
    if sign not in (None, "-"):
        raise _Skip("invalid_sign", f"Ungültiges sign {sign!r}")
    if sign == "-":
        raise _Skip("negative_count", 'Negative Aktienzahl (sign="-") nicht verwendet')
    fmt = item.attrs.get("format")
    raw = "".join(item.parts)
    number = _number(raw, fmt)  # patterns admit only digits and separators
    try:
        value = _scaled(number, int(scale_text))
    except DecimalException as error:
        raise _Skip("invalid_scale", f"scale {scale_text!r} nicht darstellbar") from error
    return ShareClassCount(
        concept=concept,
        class_member=member,
        instant=instant,
        value=value,
        fact_id=fact_id,
        context_id=item.attrs["contextref"],
        hidden=item.hidden,
        raw_text=raw.strip(),
        format=fmt,
        scale=int(scale_text),
        decimals=item.attrs.get("decimals"),
    )


def _resolve_duplicates(
    counts: list[ShareClassCount],
) -> tuple[list[ShareClassCount], list[ShareCountConflict]]:
    groups: dict[tuple[str, str | None, date], list[ShareClassCount]] = {}
    for count in counts:
        groups.setdefault((count.concept, count.class_member, count.instant), []).append(count)
    kept: list[ShareClassCount] = []
    conflicts: list[ShareCountConflict] = []
    for (concept, member, instant), group in groups.items():
        if len({count.value for count in group}) == 1:
            kept.append(group[0])
        else:
            conflicts.append(
                ShareCountConflict(
                    concept=concept,
                    class_member=member,
                    instant=instant,
                    fact_ids=tuple(count.fact_id for count in group),
                    values=tuple(count.value for count in group),
                )
            )
    return kept, conflicts
