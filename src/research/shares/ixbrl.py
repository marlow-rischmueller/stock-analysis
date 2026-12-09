"""Inline XBRL parser: share counts per class (standard library ``html.parser`` only).

Element names and QName values (concepts, dimensions, members, units, formats) are resolved
with scoped namespace declarations (XML Namespaces 1.0) and compared by namespace URI and
local name, never by the literal prefix."""

import html
import re
from collections.abc import Collection, Mapping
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

IX_NS = "http://www.xbrl.org/2013/inlineXBRL"
XBRLI_NS = "http://www.xbrl.org/2003/instance"
XBRLDI_NS = "http://xbrl.org/2006/xbrldi"
# Inline XBRL Transformation Registries 4 and 5: the interpreted formats (num-dot-decimal,
# num-comma-decimal, fixed-zero, zerodash) have the same meaning in both; others are unknown.
IXT_NAMESPACES = frozenset(
    {
        "http://www.xbrl.org/inlineXBRL/transformation/2020-02-12",
        "http://www.xbrl.org/inlineXBRL/transformation/2022-02-16",
    }
)
# Configured prefixes → URI pattern (yearly taxonomy versions of SEC dei and FASB us-gaap).
NAMESPACE_PATTERNS: Mapping[str, str] = {
    "dei": r"http://xbrl\.sec\.gov/dei/[0-9]{4}(?:-[0-9]{2}-[0-9]{2})?",
    "us-gaap": r"http://fasb\.org/us-gaap/[0-9]{4}(?:-[0-9]{2}-[0-9]{2})?",
}
_CIK_SCHEME = "http://www.sec.gov/CIK"
_DOT_DECIMAL = re.compile(r"(?:[0-9]{1,3}(?:[,  ][0-9]{3})+|[0-9]+)(?:\.[0-9]+)?")
_COMMA_DECIMAL = re.compile(r"(?:[0-9]{1,3}(?:[.  ][0-9]{3})+|[0-9]+)(?:,[0-9]+)?")
_PLAIN_DECIMAL = re.compile(r"[0-9]+(?:\.[0-9]*)?|\.[0-9]+")
_DASHES = frozenset("-‐‑‒–—―−﹘﹣－")
_SCALE = re.compile(r"-?[0-9]{1,3}")
# Plausible scale for share counts (units up to trillions, fractions down to 10^-12);
# larger magnitudes are treated as invalid instead of risking Decimal overflow.
MAX_ABS_SCALE = 12
_TAG_NAME = re.compile(r"<\s*([^\s/>]+)")
_XMLNS = re.compile(r"""\s(xmlns(?::[^\s=/>]+)?)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
_VOID_TAGS = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param"}
    | {"source", "track", "wbr"}
)

Scope = dict[str, str]
Name = tuple[str, str]  # (namespace URI, local name); URI "" = no namespace


def _split(qname: str) -> tuple[str, str]:
    prefix, _, local = qname.strip().rpartition(":")
    return prefix, local


def _resolve(qname: str, scope: Scope) -> Name | None:
    """QName → (URI, local) in ``scope``; None for an unbound prefix or an empty local name.
    Unprefixed names use the default namespace (also for QName values, as in XBRL)."""
    prefix, local = _split(qname)
    if not local:
        return None
    if prefix:
        uri = scope.get(prefix)
        return (uri, local) if uri else None
    return scope.get("", ""), local


def _local(qname: str) -> str:
    return _split(qname)[1]


@dataclass(frozen=True)
class _Pattern:
    """Configured QName: namespace URI pattern and local name."""

    uri: re.Pattern[str]
    local: str

    def matches(self, name: Name | None) -> bool:
        return name is not None and name[1] == self.local and bool(self.uri.fullmatch(name[0]))


def _pattern(qname: str, namespaces: Mapping[str, str]) -> _Pattern:
    prefix, local = _split(qname)
    if prefix not in namespaces or not local:
        raise ValueError(f"Kein Namensraum-Muster für {qname!r} konfiguriert")
    return _Pattern(re.compile(namespaces[prefix]), local)


@dataclass
class _Dimension:
    raw: str
    name: Name | None
    member_raw: str | None = None  # None for typed members
    member: Name | None = None


@dataclass
class _Context:
    identifier: str = ""
    scheme: str = ""
    instant: str | None = None
    start: str | None = None
    end: str | None = None
    explicit: list[_Dimension] = field(default_factory=list)
    typed: list[_Dimension] = field(default_factory=list)


@dataclass
class _Unit:
    measures: list[Name | None] = field(default_factory=list)
    divide: bool = False


@dataclass
class _Fact:
    attrs: dict[str, str]
    scope: Scope
    hidden: bool
    tag_resolved: bool
    parts: list[str] = field(default_factory=list)


class _Collector(HTMLParser):
    """Collects contexts, units and ix:nonFraction facts in document order."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.contexts: dict[str, _Context] = {}
        self.units: dict[str, _Unit] = {}
        self.facts: list[_Fact] = []
        # (lower-case tag as reported by HTMLParser, scope, kind)
        self._stack: list[tuple[str, Scope, str]] = []
        self._depth = {"header": 0, "hidden": 0, "exclude": 0}
        self._open: list[_Fact] = []
        self._context: _Context | None = None
        self._unit: _Unit | None = None
        self._capture: tuple[str, Scope, dict[str, str]] | None = None
        self._buffer: list[str] = []

    def _scope(self) -> Scope:
        return self._stack[-1][1] if self._stack else {}

    def _enter(self) -> tuple[str, Scope]:
        raw = self.get_starttag_text() or ""
        match = _TAG_NAME.match(raw)
        scope = dict(self._scope())
        for declaration in _XMLNS.finditer(raw):
            key = declaration.group(1)
            value = html.unescape(declaration.group(2) or declaration.group(3) or "").strip()
            prefix = key[len("xmlns:") :] if key.startswith("xmlns:") else ""
            if value:
                scope[prefix] = value
            else:
                scope.pop(prefix, None)  # empty value: no (default) namespace in this scope
        return (match.group(1) if match else ""), scope

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        raw_name, scope = self._enter()
        kind = self._open_element(raw_name, scope, {k: v or "" for k, v in attrs})
        if tag not in _VOID_TAGS:
            self._stack.append((tag, scope, kind))
        else:
            self._close_element(kind)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        raw_name, scope = self._enter()
        self._close_element(self._open_element(raw_name, scope, {k: v or "" for k, v in attrs}))

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self._stack) - 1, -1, -1):
            if self._stack[index][0] == tag:
                closing = self._stack[index:]
                del self._stack[index:]
                for _, _, kind in reversed(closing):
                    self._close_element(kind)
                return

    def _open_element(self, raw_name: str, scope: Scope, values: dict[str, str]) -> str:
        name = _resolve(raw_name, scope)
        if name is not None and name[0] == IX_NS and name[1] in self._depth:
            self._depth[name[1]] += 1
            return name[1]
        if (name is None or name[0] == IX_NS) and _local(raw_name) == "nonFraction":
            # an unbound prefix is kept as an unusable fact (skipped later, blocking)
            item = _Fact(values, scope, self._depth["hidden"] > 0, tag_resolved=name is not None)
            self.facts.append(item)
            self._open.append(item)
            return "fact"
        if self._depth["header"] and name is not None and name[0] in (XBRLI_NS, XBRLDI_NS):
            return self._xbrl_start(name[1], scope, values)
        return ""

    def _xbrl_start(self, local: str, scope: Scope, values: dict[str, str]) -> str:
        if local == "context":
            self._context = _Context()
            self.contexts[values.get("id", "")] = self._context
            return local
        if local == "unit":
            self._unit = _Unit()
            self.units[values.get("id", "")] = self._unit
            return local
        if local == "divide" and self._unit is not None:
            self._unit.divide = True
        elif local == "typedMember" and self._context is not None:
            dimension = values.get("dimension", "")
            self._context.typed.append(_Dimension(dimension, _resolve(dimension, scope)))
        elif local in {
            "identifier",
            "instant",
            "startDate",
            "endDate",
            "explicitMember",
            "measure",
        }:
            if local == "identifier" and self._context is not None:
                self._context.scheme = values.get("scheme", "")
            self._capture, self._buffer = (local, scope, values), []
            return "capture"
        return ""

    def _close_element(self, kind: str) -> None:
        if kind in self._depth:
            self._depth[kind] -= 1
        elif kind == "fact":
            if self._open:
                self._open.pop()
        elif kind == "context":
            self._context = None
        elif kind == "unit":
            self._unit = None
        elif kind == "capture" and self._capture is not None:
            self._store("".join(self._buffer).strip(), *self._capture)
            self._capture = None

    def _store(self, text: str, local: str, scope: Scope, values: dict[str, str]) -> None:
        context, unit = self._context, self._unit
        if local == "measure":
            if unit is not None:
                unit.measures.append(_resolve(text, scope))
        elif context is not None:
            if local == "identifier":
                context.identifier = text
            elif local == "instant":
                context.instant = text
            elif local == "startDate":
                context.start = text
            elif local == "endDate":
                context.end = text
            else:
                dimension = values.get("dimension", "")
                context.explicit.append(
                    _Dimension(dimension, _resolve(dimension, scope), text, _resolve(text, scope))
                )

    def handle_data(self, data: str) -> None:
        if not self._depth["exclude"]:
            for item in self._open:
                item.parts.append(data)
        if self._capture is not None:
            self._buffer.append(data)


class _Skip(Exception):
    def __init__(self, code: SkipReason, reason: str) -> None:
        super().__init__(reason)
        self.code: SkipReason = code
        self.reason = reason


def _number(text: str, fmt: str | None, scope: Scope) -> Decimal:
    """Transformation per Inline XBRL TR 4 (subset); unknown formats are never guessed."""
    raw = text.strip()
    kind: str | None = None
    if fmt is not None:
        name = _resolve(fmt, scope)
        if name is None:
            raise _Skip("unresolved_prefix", f"Präfix des Formats {fmt!r} nicht gebunden")
        if name[0] not in IXT_NAMESPACES:
            raise _Skip("unknown_format", f"Unbekanntes Format {fmt!r}; nicht interpretiert")
        kind = name[1]
    if kind == "fixed-zero":
        return Decimal(0)
    if kind == "zerodash":
        if len(raw) == 1 and raw in _DASHES:
            return Decimal(0)
        raise _Skip("invalid_value", f"zerodash erwartet einen Strich, nicht {raw!r}")
    if kind is None:
        pattern, group, point = _PLAIN_DECIMAL, "", "."
    elif kind == "num-dot-decimal":
        pattern, group, point = _DOT_DECIMAL, ", \u00a0", "."
    elif kind == "num-comma-decimal":
        pattern, group, point = _COMMA_DECIMAL, ". \u00a0", ","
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
    namespaces: Mapping[str, str] = NAMESPACE_PATTERNS,
) -> ShareCountExtraction:
    """Share counts of the configured concepts per class member of ``class_axis``.

    Concepts and axis are configured as QNames whose prefix names a URI pattern in
    ``namespaces``. Facts with other dimensions, non-instant periods, other entities,
    non-share units, unbound prefixes, unknown formats or invalid values are skipped with a
    reason. Different values for the same concept, class and instant become a conflict."""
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
    wanted = [(concept, _pattern(concept, namespaces)) for concept in concepts]
    axis = _pattern(class_axis, namespaces)
    collector = _Collector()
    collector.feed(decode_document(document))
    collector.close()

    counts: list[ShareClassCount] = []
    skipped: list[SkippedFact] = []
    members: list[str | None] = []
    position = 0
    for item in collector.facts:
        raw_name = item.attrs.get("name", "")
        name = _resolve(raw_name, item.scope)
        concept = next((c for c, pattern in wanted if pattern.matches(name)), None)
        unresolved = name is None or not item.tag_resolved
        if concept is None and unresolved:
            # unbound prefix: conservatively treated as the concept with the same local name
            concept = next((c for c, p in wanted if p.local == _local(raw_name)), None)
        if concept is None:
            continue
        position += 1
        fact_id = item.attrs.get("id") or f"@{position}"
        context_id = item.attrs.get("contextref") or None
        info = _context_info(collector, context_id, probe.cik, axis)
        if unresolved:
            info = _ContextInfo(
                info.context, "unknown", info.member, info.member_ns, info.instant, info.foreign
            )
        # Classes are recorded before any usability check (no partial sums later).
        if info.status == "class" and not info.foreign and info.member not in members:
            members.append(info.member)
        try:
            if unresolved:
                raise _Skip("unresolved_prefix", f"Präfix von Element oder Name {raw_name!r}")
            instant = _check_context(info)
            if info.member is None and None not in members:
                members.append(None)
            counts.append(_count(collector, item, concept, fact_id, info, instant))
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
    member_ns: str | None
    instant: date | None
    foreign: bool = False


def _context_info(
    collector: _Collector, context_id: str | None, cik: str, axis: _Pattern
) -> _ContextInfo:
    context = collector.contexts.get(context_id or "")
    if context is None:
        return _ContextInfo(None, "unknown", None, None, None)
    instant = None if context.start or context.end else _date(context.instant)
    # xs:anyURI and xs:token: whitespace is collapsed before comparison (XML Schema Part 2).
    scheme, identifier = " ".join(context.scheme.split()), " ".join(context.identifier.split())
    foreign = scheme != _CIK_SCHEME or identifier.zfill(10) != cik
    info = _class_info(context, axis, instant)
    if foreign:
        # Another entity (EFM 6.5.1: one identifier per instance). On the class axis (or
        # unknown) the fact keeps its class status, so it blocks the sum (F22); its class is
        # not one of this issuer's classes.
        if info.status == "no_class":
            return _ContextInfo(context, "other_entity", None, None, instant, foreign=True)
        return _ContextInfo(
            context, info.status, info.member, info.member_ns, instant, foreign=True
        )
    return info


def _class_info(context: _Context, axis: _Pattern, instant: date | None) -> _ContextInfo:
    dimensions = [*context.explicit, *context.typed]
    on_axis = [d for d in context.explicit if axis.matches(d.name)]
    if any(d.name is None for d in dimensions) or any(d.member is None for d in on_axis):
        member = on_axis[0].member_raw if on_axis else None
        return _ContextInfo(context, "unknown", member or None, None, instant)
    if on_axis:
        first = on_axis[0]
        assert first.member is not None
        return _ContextInfo(context, "class", first.member_raw, first.member[0], instant)
    if any(_local(d.raw) == axis.local for d in dimensions):
        return _ContextInfo(context, "class_like", None, None, instant)
    return _ContextInfo(context, "no_class", None, None, instant)


def _check_context(info: _ContextInfo) -> date:
    context = info.context
    if context is None:
        raise _Skip("unknown_context", "Kontext nicht gefunden")
    if info.foreign:
        raise _Skip("entity_mismatch", "Kontext gehört nicht zur angegebenen CIK")
    if info.status == "unknown":
        raise _Skip("unresolved_prefix", "Präfix einer Dimension oder eines Members nicht gebunden")
    if info.instant is None:
        raise _Skip("not_instant", "Kein Stichtag (instant) im Kontext")
    extra = context.typed or len(context.explicit) > 1
    if extra or (info.status != "class" and context.explicit):
        raise _Skip(
            "extra_dimension", "Weitere Dimensionen außer der Klassenachse: nicht verwendet"
        )
    return info.instant


def _count(
    collector: _Collector,
    item: _Fact,
    concept: str,
    fact_id: str,
    info: _ContextInfo,
    instant: date,
) -> ShareClassCount:
    unit_id = item.attrs.get("unitref", "")
    unit = collector.units.get(unit_id)
    if unit is None:
        raise _Skip("unknown_unit", f"Einheit {unit_id!r} nicht gefunden")
    if unit.divide or unit.measures != [(XBRLI_NS, "shares")]:
        raise _Skip("unit_not_shares", f"Einheit {unit_id!r} ist nicht xbrli:shares")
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
    number = _number(raw, fmt, item.scope)  # patterns admit only digits and separators
    try:
        value = _scaled(number, int(scale_text))
    except DecimalException as error:
        raise _Skip("invalid_scale", f"scale {scale_text!r} nicht darstellbar") from error
    return ShareClassCount(
        concept=concept,
        class_member=info.member,
        class_member_namespace=info.member_ns,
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
    groups: dict[tuple[str, str | None, str | None, date], list[ShareClassCount]] = {}
    for count in counts:
        key = (count.concept, count.class_member_namespace, count.class_member, count.instant)
        groups.setdefault(key, []).append(count)
    kept: list[ShareClassCount] = []
    conflicts: list[ShareCountConflict] = []
    for (concept, _, member, instant), group in groups.items():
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
