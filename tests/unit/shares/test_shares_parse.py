"""M2.15a: share counts per share class from iXBRL (hand-written fixtures, hand expectations)."""

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from research.shares import (
    DEFAULT_CONCEPTS,
    SHARES_VERSION,
    ShareCountExtraction,
    parse_share_class_counts,
)

from .helpers import (
    ACCESSION,
    AXIS,
    CIK,
    CONCEPT,
    DEI,
    IX,
    US_GAAP,
    class_context,
    context,
    document,
    fact,
    fixture_text,
)

A = "us-gaap:CommonClassAMember"
B = "us-gaap:CommonClassBMember"
C = "us-gaap:CommonClassCMember"


def _parse(doc: str | bytes, concepts: tuple[str, ...] = DEFAULT_CONCEPTS) -> ShareCountExtraction:
    return parse_share_class_counts(doc, accession=ACCESSION, cik=CIK, concepts=concepts)


def _values(result: ShareCountExtraction) -> dict[str | None, Decimal]:
    return {count.class_member: count.value for count in result.counts}


def _skip_codes(result: ShareCountExtraction) -> dict[str | None, str]:
    return {skip.fact_id: skip.reason_code for skip in result.skipped}


def test_brk_fixture_two_classes() -> None:
    result = parse_share_class_counts(
        fixture_text("brk_class_ab.htm"), accession="0001193125-26-452412", cik="1067983"
    )
    assert result.version == SHARES_VERSION
    assert result.cik == "0001067983"
    assert result.accession == "0001193125-26-452412"
    assert [(c.class_member, c.value, c.fact_id) for c in result.counts] == [
        (A, Decimal("480476"), "F_A"),
        (B, Decimal("1403805594"), "F_B"),
    ]
    first = result.counts[0]
    assert first.instant == date(2026, 10, 28)
    assert first.unit == "shares"
    assert first.concept == "dei:EntityCommonStockSharesOutstanding"
    assert first.context_id == "C_classA"
    assert first.raw_text == "480,476"
    assert first.hidden is False
    assert result.class_members == (A, B)
    assert result.skipped == () and result.conflicts == ()


def test_googl_fixture_scale_six_and_missing_format() -> None:
    result = parse_share_class_counts(
        fixture_text("googl_scale6.htm").encode("ascii"),
        accession="0001652044-26-000084",
        cik="0001652044",
    )
    assert _values(result) == {
        A: Decimal("5888000000"),
        B: Decimal("827000000"),
        "goog:CapitalClassCMember": Decimal("5579000000"),
    }
    assert [c.scale for c in result.counts] == [6, 6, 6]
    assert [c.format for c in result.counts] == ["ixt:num-dot-decimal", None, "ixt:num-dot-decimal"]
    assert result.counts[0].decimals == "-6"


@pytest.mark.parametrize(
    ("text", "fmt", "scale", "sign", "expected"),
    [
        ("  12 345 678.5 ", "ixt:num-dot-decimal", None, None, Decimal("12345678.5")),
        ("1.234.567,5", "ixt:num-comma-decimal", None, None, Decimal("1234567.5")),
        ("1.234", "ixt:num-comma-decimal", "3", None, Decimal("1234000")),
        ("12,5", "ixt:num-comma-decimal", None, None, Decimal("12.5")),
        ("none", "ixt:fixed-zero", None, None, Decimal("0")),
        ("—", "ixt:zerodash", None, None, Decimal("0")),
        ("-", "ixt:zerodash", "6", None, Decimal("0")),
        ("42", None, None, None, Decimal("42")),
        ("7", None, "-1", None, Decimal("0.7")),
    ],
)
def test_formats_scale_and_sign(
    text: str, fmt: str | None, scale: str | None, sign: str | None, expected: Decimal
) -> None:
    doc = document(
        [class_context("ca", A)], [fact("f1", "ca", text, fmt=fmt, scale=scale, sign=sign)]
    )
    result = _parse(doc)
    assert result.skipped == ()
    assert _values(result) == {A: expected}


@pytest.mark.parametrize(
    ("text", "fmt", "code"),
    [
        ("one thousand", "ixt-sec:numwordsen", "unknown_format"),
        ("1,234", "ixt:numdotdecimal", "unknown_format"),
        ("1,234", "ixt:num-unit-decimal", "unknown_format"),
        ("5", "ixt:zerodash", "invalid_value"),
        ("1,234", None, "invalid_value"),
        ("1.234,5", "ixt:num-dot-decimal", "invalid_value"),
        ("1,23,4", "ixt:num-dot-decimal", "invalid_value"),
        ("", "ixt:num-dot-decimal", "invalid_value"),
        ("-12", "ixt:num-dot-decimal", "invalid_value"),
    ],
)
def test_unknown_or_invalid_format_is_skipped_never_guessed(
    text: str, fmt: str | None, code: str
) -> None:
    doc = document(
        [class_context("ca", A), class_context("cb", B)],
        [fact("f1", "ca", text, fmt=fmt), fact("f2", "cb", "10")],
    )
    result = _parse(doc)
    assert _values(result) == {B: Decimal("10")}
    assert _skip_codes(result) == {"f1": code}
    assert all(skip.reason for skip in result.skipped)
    # the class still occurs in the document (needed for complete coverage later)
    assert result.class_members == (A, B)


def test_invalid_scale_and_sign_are_skipped() -> None:
    doc = document(
        [class_context("ca", A), class_context("cb", B)],
        [fact("f1", "ca", "1", scale="x"), fact("f2", "cb", "1", sign="+")],
    )
    result = _parse(doc)
    assert result.counts == ()
    assert _skip_codes(result) == {"f1": "invalid_scale", "f2": "invalid_sign"}


def test_extra_dimension_is_not_used() -> None:
    doc = document(
        [
            context("cx", members=((AXIS, A), ("srt:ConsolidatedEntitiesAxis", "x:SubMember"))),
            context("ct", members=((AXIS, B),), typed=("x:SeriesAxis",)),
            context("co", members=(("dei:LegalEntityAxis", "x:SubMember"),)),
            class_context("cc", C),
        ],
        [
            fact("f1", "cx", "10"),
            fact("f2", "ct", "20"),
            fact("f3", "co", "30"),
            fact("f4", "cc", "5"),
        ],
    )
    result = _parse(doc)
    assert _values(result) == {C: Decimal("5")}
    assert _skip_codes(result) == {
        "f1": "extra_dimension",
        "f2": "extra_dimension",
        "f3": "extra_dimension",
    }
    # M2.15a fix-1 (B1): class members are recorded even when the fact is not usable
    assert result.class_members == (A, B, C)
    assert {s.fact_id: (s.class_member, s.class_status) for s in result.skipped} == {
        "f1": (A, "class"),
        "f2": (B, "class"),
        "f3": (None, "no_class"),
    }


def test_context_unit_entity_and_period_checks() -> None:
    doc = document(
        [
            context("cd", members=((AXIS, A),), duration=("2026-01-01", "2026-09-30")),
            class_context("cb", B),
            class_context("cm", C, cik="0000999999"),
        ],
        [
            fact("f1", "cd", "10"),
            fact("f2", "cb", "20", unit="usd"),
            fact("f3", "cb", "20", unit="nope"),
            fact("f4", "missing", "20"),
            fact("f5", "cm", "20"),
        ],
    )
    result = _parse(doc)
    assert result.counts == ()
    assert _skip_codes(result) == {
        "f1": "not_instant",
        "f2": "unit_not_shares",
        "f3": "unknown_unit",
        "f4": "unknown_context",
        "f5": "entity_mismatch",
    }


def test_nil_fact_is_skipped() -> None:
    nil = (
        '<ix:nonFraction id="f1" contextRef="ca" name="dei:EntityCommonStockSharesOutstanding" '
        'unitRef="shares" xsi:nil="true" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"/>'
    )
    result = _parse(document([class_context("ca", A)], [nil]))
    assert result.counts == ()
    assert _skip_codes(result) == {"f1": "nil"}


def test_conflicting_duplicate_is_conflict_consistent_duplicate_is_deduplicated() -> None:
    doc = document(
        [class_context("ca", A), class_context("ca2", A), class_context("cb", B)],
        [
            fact("f1", "ca", "100"),
            fact("f2", "ca2", "101"),
            fact("f3", "cb", "7"),
            fact("f4", "cb", "7"),
        ],
    )
    result = _parse(doc)
    assert [(c.class_member, c.fact_id) for c in result.counts] == [(B, "f3")]
    assert len(result.conflicts) == 1
    conflict = result.conflicts[0]
    assert conflict.class_member == A
    assert conflict.fact_ids == ("f1", "f2")
    assert conflict.values == (Decimal("100"), Decimal("101"))
    assert conflict.instant == date(2026, 10, 28)
    assert result.class_members == (A, B)


def test_conflict_in_same_context() -> None:
    doc = document([class_context("ca", A)], [fact("f1", "ca", "1"), fact("f2", "ca", "2")])
    result = _parse(doc)
    assert result.counts == ()
    assert result.conflicts[0].fact_ids == ("f1", "f2")


def test_hidden_fact_is_extracted_and_marked() -> None:
    doc = document(
        [class_context("ca", A), class_context("cb", B)],
        [fact("f2", "cb", "20")],
        hidden=[fact("f1", "ca", "10")],
    )
    result = _parse(doc)
    by_id = {c.fact_id: c for c in result.counts}
    assert by_id["f1"].hidden is True and by_id["f1"].value == Decimal("10")
    assert by_id["f2"].hidden is False


def test_single_class_issuer_without_dimension() -> None:
    doc = document([context("c0")], [fact("f1", "c0", "3,916,743,591")])
    result = _parse(doc)
    assert _values(result) == {None: Decimal("3916743591")}
    assert result.class_members == (None,)


def test_other_concepts_ignored_unless_configured() -> None:
    other = "us-gaap:CommonStockSharesOutstanding"
    doc = document(
        [class_context("ca", A)],
        [fact("f1", "ca", "10"), fact("f2", "ca", "99", concept=other)],
    )
    assert [c.fact_id for c in _parse(doc).counts] == ["f1"]
    configured = _parse(doc, concepts=(other,))
    assert [(c.fact_id, c.concept, c.value) for c in configured.counts] == [
        ("f2", other, Decimal("99"))
    ]


def test_nested_markup_inside_fact_text() -> None:
    doc = document([class_context("ca", A)], [fact("f1", "ca", "<span>1,2</span>34")])
    assert _values(_parse(doc)) == {A: Decimal("1234")}


def test_input_validation() -> None:
    doc = document([class_context("ca", A)], [fact("f1", "ca", "1")])
    with pytest.raises((ValueError, ValidationError)):
        parse_share_class_counts(doc, accession="123", cik=CIK)
    with pytest.raises((ValueError, ValidationError)):
        parse_share_class_counts(doc, accession=ACCESSION, cik="abc")
    with pytest.raises(ValueError):
        parse_share_class_counts(b"\xff\xfe<html>", accession=ACCESSION, cik=CIK)


def test_result_is_frozen_and_deterministic() -> None:
    doc = fixture_text("brk_class_ab.htm")
    first = parse_share_class_counts(doc, accession="0001193125-26-452412", cik="1067983")
    second = parse_share_class_counts(
        doc.encode("ascii"), accession="0001193125-26-452412", cik="0001067983"
    )
    assert first == second
    assert first.model_dump_json() == second.model_dump_json()
    with pytest.raises(ValidationError):
        first.counts[0].value = Decimal("1")


# --- M2.15a fix-1 regressions -------------------------------------------------------------


def test_class_recorded_for_period_and_unknown_context() -> None:
    doc = document(
        [
            context("cd", members=((AXIS, C),), duration=("2026-01-01", "2026-09-30")),
            class_context("ca", A),
        ],
        [fact("f1", "cd", "10"), fact("f2", "missing", "20"), fact("f3", "ca", "5")],
    )
    result = _parse(doc)
    assert result.class_members == (C, A)
    by_id = {s.fact_id: s for s in result.skipped}
    assert (by_id["f1"].class_member, by_id["f1"].class_status) == (C, "class")
    assert by_id["f1"].instant is None
    assert (by_id["f2"].class_member, by_id["f2"].class_status) == (None, "unknown")
    assert by_id["f2"].instant is None


def test_skipped_fact_keeps_instant_of_its_context() -> None:
    doc = document(
        [context("cx", members=((AXIS, A), ("dei:LegalEntityAxis", "x:SubMember")))],
        [fact("f1", "cx", "10")],
    )
    skipped = _parse(doc).skipped[0]
    assert skipped.instant == date(2026, 10, 28)
    assert skipped.reason_code == "extra_dimension"


def test_other_prefix_of_same_namespace_is_resolved() -> None:
    namespaces = (
        f' xmlns:us-gaap="{US_GAAP}" xmlns:usg="{US_GAAP}"'
        f' xmlns:dei="{DEI}" xmlns:d="{DEI}" xmlns:other="http://example.com/other"'
    )
    doc = document(
        [
            context("ca", members=(("usg:StatementClassOfStockAxis", A),)),
            context("cb", members=(("other:StatementClassOfStockAxis", B),)),
        ],
        [
            fact("f1", "ca", "10", concept="d:EntityCommonStockSharesOutstanding"),
            fact("f2", "cb", "20"),
            fact("f3", "ca", "30", concept="other:EntityCommonStockSharesOutstanding"),
        ],
        namespaces=namespaces,
    )
    result = _parse(doc)
    assert [(c.fact_id, c.class_member, c.value) for c in result.counts] == [
        ("f1", A, Decimal("10"))
    ]
    # same local name in another namespace is a different (extra) dimension
    assert _skip_codes(result) == {"f2": "extra_dimension"}
    assert result.class_members == (A,)


@pytest.mark.parametrize("scale", ["30", "999", "-999", "28"])
def test_extreme_scale_is_skipped_never_raises(scale: str) -> None:
    doc = document(
        [class_context("ca", A), class_context("cb", B)],
        [fact("f1", "ca", "123,456,789", scale=scale), fact("f2", "cb", "1")],
    )
    result = _parse(doc)
    assert _values(result) == {B: Decimal("1")}
    assert _skip_codes(result) == {"f1": "invalid_scale"}


def test_negative_share_count_is_skipped() -> None:
    doc = document(
        [class_context("ca", A), class_context("cb", B)],
        [fact("f1", "ca", "1,234", sign="-"), fact("f2", "cb", "0", sign="-")],
    )
    result = _parse(doc)
    assert result.counts == ()
    assert _skip_codes(result) == {"f1": "negative_count", "f2": "negative_count"}
    assert result.class_members == (A, B)


def test_value_beyond_decimal_precision_is_skipped_never_raises() -> None:
    doc = document(
        [class_context("ca", A)], [fact("f1", "ca", "1" + "0" * 30, fmt=None, scale="3")]
    )
    result = _parse(doc)
    assert result.counts == ()
    assert _skip_codes(result) == {"f1": "invalid_scale"}


# --- M2.15a2 regressions (review 2): scoped namespaces, URI comparison --------------------

FAKE = "http://example.com/fake"
QAXIS = "q:StatementClassOfStockAxis"


def _status(result: ShareCountExtraction) -> dict[str | None, tuple[str, str]]:
    return {s.fact_id: (s.reason_code, s.class_status) for s in result.skipped}


def test_locally_rebound_prefix_resolves_within_its_scope() -> None:
    # <body> binds q to a fake URI; the context element rebinds q to us-gaap locally
    doc = document(
        [
            context("ca", members=((QAXIS, A),), xmlns=f' xmlns:q="{US_GAAP}"'),
            context("cb", members=((QAXIS, B),)),
        ],
        [fact("f1", "ca", "10"), fact("f2", "cb", "20")],
        namespaces=f' xmlns:q="{FAKE}"',
    )
    result = _parse(doc)
    assert [(c.fact_id, c.class_member) for c in result.counts] == [("f1", A)]
    # q:StatementClassOfStockAxis under the fake URI is not the class axis, but class-like
    assert _status(result) == {"f2": ("extra_dimension", "class_like")}


def test_prefix_binding_ends_with_its_element() -> None:
    doc = document(
        [
            context("ca", members=((QAXIS, A),), xmlns=f' xmlns:q="{US_GAAP}"'),
            context("cb", members=((QAXIS, B),)),  # q no longer bound here
        ],
        [fact("f1", "ca", "10"), fact("f2", "cb", "20")],
    )
    result = _parse(doc)
    assert [c.fact_id for c in result.counts] == ["f1"]
    assert _status(result) == {"f2": ("unresolved_prefix", "unknown")}


def test_other_ix_prefix_and_default_namespace_are_facts() -> None:
    other = (
        f'<inl:nonFraction xmlns:inl="{IX}" id="f1" contextRef="ca" name="{CONCEPT}" '
        'unitRef="shares" decimals="INF">10</inl:nonFraction>'
    )
    default = (
        f'<nonFraction xmlns="{IX}" id="f2" contextRef="cb" name="{CONCEPT}" '
        'unitRef="shares" decimals="INF">20</nonFraction>'
    )
    result = _parse(document([class_context("ca", A), class_context("cb", B)], [other, default]))
    assert _values(result) == {A: Decimal("10"), B: Decimal("20")}


def test_ix_prefix_bound_to_other_uri_is_not_a_fact() -> None:
    fake_ix = (
        f'<ix:nonFraction xmlns:ix="{FAKE}" id="f1" contextRef="ca" name="{CONCEPT}" '
        'unitRef="shares" decimals="INF">10</ix:nonFraction>'
    )
    result = _parse(document([class_context("ca", A)], [fake_ix]))
    assert result.counts == () and result.skipped == ()


def test_unresolvable_prefixes_are_skipped_and_marked_blocking() -> None:
    doc = document(
        [class_context("ca", A), class_context("cz", "zz:CommonClassZMember")],
        [
            fact("f1", "ca", "10", concept="zz:EntityCommonStockSharesOutstanding"),
            fact("f2", "cz", "20"),
            fact("f3", "ca", "30"),
        ],
    )
    result = _parse(doc)
    assert [c.fact_id for c in result.counts] == ["f3"]
    assert _status(result) == {
        "f1": ("unresolved_prefix", "unknown"),
        "f2": ("unresolved_prefix", "unknown"),
    }


def test_class_axis_local_name_under_any_uri_is_class_like() -> None:
    doc = document(
        [context("cx", members=(("x:StatementClassOfStockAxis", "x:FooMember"),))],
        [fact("f1", "cx", "10")],
    )
    assert _status(_parse(doc)) == {"f1": ("extra_dimension", "class_like")}


def test_format_namespace_tr5_is_accepted_other_uri_is_unknown() -> None:
    # BRK 10-Q 2026 binds ixt to Transformation Registry 5 (2022-02-16)
    tr5 = ' xmlns:t5="http://www.xbrl.org/inlineXBRL/transformation/2022-02-16"'
    old = ' xmlns:t1="http://www.xbrl.org/inlineXBRL/transformation/2010-04-20"'
    doc = document(
        [class_context("ca", A), class_context("cb", B)],
        [
            fact("f1", "ca", "1,403,805,594", fmt="t5:num-dot-decimal"),
            fact("f2", "cb", "1,234", fmt="t1:num-dot-decimal"),
        ],
        namespaces=tr5 + old,
    )
    result = _parse(doc)
    assert _values(result) == {A: Decimal("1403805594")}
    assert _skip_codes(result) == {"f2": "unknown_format"}


def test_empty_default_namespace_declaration_removes_ix_default() -> None:
    inner = (
        f'<nonFraction id="f1" contextRef="ca" name="{CONCEPT}" '
        'unitRef="shares" decimals="INF">10</nonFraction>'
    )
    other = inner.replace("f1", "f2").replace(">10<", ">20<")
    doc = document(
        [class_context("ca", A)],
        [f'<span xmlns="{IX}">{inner}<span xmlns="">{other}</span></span>'],
    )
    result = _parse(doc)
    assert [c.fact_id for c in result.counts] == ["f1"]
    assert result.skipped == () and result.conflicts == ()
