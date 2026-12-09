"""M2.15a: economic share count in base shares (hand expectations, complete coverage only)."""

from datetime import date
from decimal import Decimal

import pytest

from research.shares import (
    SHARES_VERSION,
    EconomicShareCount,
    ShareClassEquivalence,
    ShareClassMapping,
    ShareCountExtraction,
    ShareEvidence,
    economic_share_count,
    parse_share_class_counts,
)

from .helpers import ACCESSION, AXIS, CIK, class_context, context, document, fact, fixture_text

A = "us-gaap:CommonClassAMember"
B = "us-gaap:CommonClassBMember"
BRK_CIK = "0001067983"
BRK_ACCESSION = "0001193125-26-452412"
DAY = date(2026, 11, 10)
ECONOMIC = (
    "Each share of Class B common stock possesses economic rights equal to "
    "one-fifteen-hundredth (1/1,500) of the economic rights of a share of Class A common stock."
)


def _manual(note: str = "Test") -> ShareEvidence:
    return ShareEvidence.manual(note)


def _mapping(
    member: str | None, security: str, cik: str = BRK_CIK, **kw: date | None
) -> ShareClassMapping:
    return ShareClassMapping(
        cik=cik,
        class_member=member,
        security_id=security,
        valid_from=kw.get("valid_from") or date(2000, 1, 1),
        valid_to=kw.get("valid_to"),
        evidence=_manual(f"Mapping {member}"),
    )


def _eq(
    security: str,
    base: str,
    ratio: str,
    valid_from: date = date(2000, 1, 1),
    valid_to: date | None = None,
    evidence: ShareEvidence | None = None,
) -> ShareClassEquivalence:
    return ShareClassEquivalence(
        security_id=security,
        base_security_id=base,
        ratio=Decimal(ratio),
        valid_from=valid_from,
        valid_to=valid_to,
        evidence=evidence or _manual(f"Verhältnis {security}"),
    )


def _brk() -> ShareCountExtraction:
    return parse_share_class_counts(
        fixture_text("brk_class_ab.htm"), accession=BRK_ACCESSION, cik=BRK_CIK
    )


BRK_MAPPINGS = (_mapping(A, "brk-a"), _mapping(B, "brk-b"))


def test_brk_in_b_equivalents() -> None:
    evidence = ShareEvidence.from_filing(
        fixture_text("brk_class_ab.htm"), accession=BRK_ACCESSION, excerpt=ECONOMIC
    )
    result = economic_share_count(
        _brk(),
        BRK_MAPPINGS,
        (_eq("brk-a", "brk-b", "1500", evidence=evidence),),
        day=DAY,
        base_security_id="brk-b",
    )
    assert result.status == "ok"
    assert result.reason_code is None and result.reason is None
    assert result.value == Decimal("2124519594")
    assert result.version == SHARES_VERSION
    assert result.base_security_id == "brk-b"
    assert result.day == DAY and result.instant == date(2026, 10, 28)
    assert [
        (i.class_member, i.security_id, i.count, i.ratio, i.product) for i in result.inputs
    ] == [
        (A, "brk-a", Decimal("480476"), Decimal("1500"), Decimal("720714000")),
        (B, "brk-b", Decimal("1403805594"), Decimal("1"), Decimal("1403805594")),
    ]
    assert [i.fact_id for i in result.inputs] == ["F_A", "F_B"]
    assert "480476 × 1500" in result.formula and "2124519594" in result.formula
    assert any(ECONOMIC in text and BRK_ACCESSION in text for text in result.evidence)


def test_googl_scale_six_all_classes_equal() -> None:
    extraction = parse_share_class_counts(
        fixture_text("googl_scale6.htm"), accession="0001652044-26-000084", cik="1652044"
    )
    c_member = "goog:CapitalClassCMember"
    mappings = [
        _mapping(A, "googl", cik="1652044"),
        _mapping(B, "goog-b", cik="1652044"),
        _mapping(c_member, "goog", cik="1652044"),
    ]
    equivalences = [_eq("googl", "goog", "1"), _eq("goog-b", "goog", "1")]
    result = economic_share_count(
        extraction, mappings, equivalences, day=DAY, base_security_id="goog"
    )
    assert result.status == "ok"
    assert result.value == Decimal("12294000000")


def test_missing_ratio_for_one_class_is_not_assessable() -> None:
    result = economic_share_count(_brk(), BRK_MAPPINGS, (), day=DAY, base_security_id="brk-b")
    assert result.status == "not_assessable"
    assert result.value is None
    assert result.reason_code == "missing_ratio"
    assert result.reason and "brk-a" in result.reason


@pytest.mark.parametrize(
    "equivalence",
    [
        _eq("brk-a", "brk-b", "1500", valid_to=date(2026, 11, 10)),  # expired on day (half-open)
        _eq("brk-a", "brk-b", "1500", valid_from=date(2026, 11, 1)),  # does not cover the instant
        _eq("brk-a", "brk-x", "1500"),  # other base
        _eq("brk-x", "brk-b", "1500"),  # other security
    ],
)
def test_expired_or_unrelated_ratio_is_not_assessable(equivalence: ShareClassEquivalence) -> None:
    result = economic_share_count(
        _brk(), BRK_MAPPINGS, (equivalence,), day=DAY, base_security_id="brk-b"
    )
    assert (result.status, result.reason_code) == ("not_assessable", "missing_ratio")


def test_dated_ratio_change_uses_ratio_valid_for_instant_and_day() -> None:
    doc = document(
        [
            class_context("ca", A, instant="2026-10-29"),
            class_context("cb", B, instant="2026-10-29"),
        ],
        [fact("f1", "ca", "100"), fact("f2", "cb", "10")],
    )
    extraction = parse_share_class_counts(doc, accession=ACCESSION, cik=CIK)
    mappings = [_mapping(A, "v-a", cik=CIK), _mapping(B, "v-b1", cik=CIK)]
    equivalences = [
        _eq("v-b1", "v-a", "1.6", valid_from=date(2024, 1, 1), valid_to=date(2026, 6, 1)),
        _eq("v-b1", "v-a", "1.5", valid_from=date(2026, 6, 1)),
    ]
    result = economic_share_count(
        extraction, mappings, equivalences, day=DAY, base_security_id="v-a"
    )
    assert result.status == "ok"
    assert result.value == Decimal("115")
    # ratio changing between instant and day: no single dated ratio covers both
    changing = [
        _eq("v-b1", "v-a", "1.6", valid_from=date(2024, 1, 1), valid_to=date(2026, 11, 1)),
        _eq("v-b1", "v-a", "1.5", valid_from=date(2026, 11, 1)),
    ]
    result = economic_share_count(extraction, mappings, changing, day=DAY, base_security_id="v-a")
    assert (result.status, result.reason_code) == ("not_assessable", "missing_ratio")


def test_overlapping_different_ratios_are_ambiguous() -> None:
    equivalences = (_eq("brk-a", "brk-b", "1500"), _eq("brk-a", "brk-b", "1501"))
    result = economic_share_count(
        _brk(), BRK_MAPPINGS, equivalences, day=DAY, base_security_id="brk-b"
    )
    assert (result.status, result.reason_code) == ("not_assessable", "ambiguous")


def test_unknown_member_is_not_assessable() -> None:
    result = economic_share_count(
        _brk(),
        (_mapping(B, "brk-b"),),
        (_eq("brk-a", "brk-b", "1500"),),
        day=DAY,
        base_security_id="brk-b",
    )
    assert (result.status, result.reason_code) == ("not_assessable", "unknown_member")
    assert result.reason and A in result.reason


def test_mapping_of_other_cik_or_expired_is_unknown_member() -> None:
    for mappings in (
        (_mapping(A, "brk-a", cik="1"), _mapping(B, "brk-b")),
        (_mapping(A, "brk-a", valid_to=date(2026, 11, 1)), _mapping(B, "brk-b")),
    ):
        result = economic_share_count(
            _brk(), mappings, (_eq("brk-a", "brk-b", "1500"),), day=DAY, base_security_id="brk-b"
        )
        assert (result.status, result.reason_code) == ("not_assessable", "unknown_member")


def test_conflict_is_not_assessable() -> None:
    doc = document(
        [class_context("ca", A), class_context("cb", B)],
        [fact("f1", "ca", "1"), fact("f2", "ca", "2"), fact("f3", "cb", "3")],
    )
    extraction = parse_share_class_counts(doc, accession=ACCESSION, cik=CIK)
    mappings = [_mapping(A, "x-a", cik=CIK), _mapping(B, "x-b", cik=CIK)]
    result = economic_share_count(
        extraction, mappings, [_eq("x-a", "x-b", "2")], day=DAY, base_security_id="x-b"
    )
    assert (result.status, result.reason_code) == ("not_assessable", "conflict")


def test_classes_with_different_instants_are_not_assessable() -> None:
    doc = document(
        [
            class_context("ca", A, instant="2026-10-28"),
            class_context("cb", B, instant="2026-10-29"),
        ],
        [fact("f1", "ca", "1"), fact("f2", "cb", "3")],
    )
    extraction = parse_share_class_counts(doc, accession=ACCESSION, cik=CIK)
    mappings = [_mapping(A, "x-a", cik=CIK), _mapping(B, "x-b", cik=CIK)]
    result = economic_share_count(
        extraction, mappings, [_eq("x-a", "x-b", "2")], day=DAY, base_security_id="x-b"
    )
    assert (result.status, result.reason_code) == ("not_assessable", "mixed_instants")


def test_class_in_document_without_valid_count_blocks_partial_sum() -> None:
    doc = document(
        [class_context("ca", A), class_context("cb", B)],
        [fact("f1", "ca", "one", fmt="ixt-sec:numwordsen"), fact("f2", "cb", "3")],
    )
    extraction = parse_share_class_counts(doc, accession=ACCESSION, cik=CIK)
    mappings = [_mapping(A, "x-a", cik=CIK), _mapping(B, "x-b", cik=CIK)]
    result = economic_share_count(
        extraction, mappings, [_eq("x-a", "x-b", "2")], day=DAY, base_security_id="x-b"
    )
    assert (result.status, result.reason_code) == ("not_assessable", "missing_class")
    assert result.reason and A in result.reason


def test_single_class_issuer_keeps_value_with_implicit_ratio_one() -> None:
    doc = document([context("c0")], [fact("f1", "c0", "3,916,743,591")])
    extraction = parse_share_class_counts(doc, accession=ACCESSION, cik=CIK)
    # M2.15a2: single class only with exactly one valid mapping (here without member)
    single = (_mapping(None, "f", cik=CIK),)
    result = economic_share_count(extraction, single, (), day=DAY, base_security_id="f")
    assert result.status == "ok"
    assert result.value == Decimal("3916743591")
    assert [(i.class_member, i.ratio, i.security_id) for i in result.inputs] == [
        (None, Decimal("1"), "f")
    ]
    assert "implizit" in result.formula


def test_no_count_and_count_after_day_are_not_assessable() -> None:
    empty = parse_share_class_counts(document([], []), accession=ACCESSION, cik=CIK)
    result = economic_share_count(empty, (), (), day=DAY, base_security_id="f")
    assert (result.status, result.reason_code) == ("not_assessable", "no_count")
    later = parse_share_class_counts(
        document([context("c0", instant="2026-12-01")], [fact("f1", "c0", "5")]),
        accession=ACCESSION,
        cik=CIK,
    )
    result = economic_share_count(later, (), (), day=DAY, base_security_id="f")
    assert (result.status, result.reason_code) == ("not_assessable", "instant_after_day")


def test_deterministic_regardless_of_input_order() -> None:
    equivalences = [
        _eq("brk-a", "brk-b", "1500", valid_to=date(2020, 1, 1)),
        _eq("brk-a", "brk-b", "1500", valid_from=date(2020, 1, 1)),
    ]
    first = economic_share_count(
        _brk(), BRK_MAPPINGS, equivalences, day=DAY, base_security_id="brk-b"
    )
    second = economic_share_count(
        _brk(),
        tuple(reversed(BRK_MAPPINGS)),
        list(reversed(equivalences)),
        day=DAY,
        base_security_id="brk-b",
    )
    assert first.status == "ok" and first.value == Decimal("2124519594")
    assert first == second
    assert first.model_dump_json() == second.model_dump_json()


# --- M2.15a fix-1 regressions -------------------------------------------------------------

C = "us-gaap:CommonClassCMember"
# M2.15a2: mappings must equal the classes of the document exactly (documents use A and B)
XY_MAPPINGS = (_mapping(A, "x-a", cik=CIK), _mapping(B, "x-b", cik=CIK))
XY_EQUIVALENCES = (_eq("x-a", "x-b", "2"), _eq("x-c", "x-b", "1"))


def _economic(contexts: list[str], facts: list[str]) -> EconomicShareCount:
    extraction = parse_share_class_counts(document(contexts, facts), accession=ACCESSION, cik=CIK)
    return economic_share_count(
        extraction, XY_MAPPINGS, XY_EQUIVALENCES, day=DAY, base_security_id="x-b"
    )


@pytest.mark.parametrize(
    ("unusable_context", "unusable_ref", "code"),
    [
        # class A only with an additional LegalEntityAxis (review-1 example)
        (
            context("cx", members=((AXIS, A), ("dei:LegalEntityAxis", "x:SubMember"))),
            "cx",
            "missing_class",
        ),
        (context("cx", members=((AXIS, A),), typed=("x:SeriesAxis",)), "cx", "missing_class"),
        (
            context("cx", members=((AXIS, A),), duration=("2026-01-01", "2026-09-30")),
            "cx",
            "missing_class",
        ),
        ("", "missing-context", "skipped_class_fact"),
    ],
)
def test_unusable_class_fact_never_gives_partial_sum(
    unusable_context: str, unusable_ref: str, code: str
) -> None:
    result = _economic(
        [class_context("cb", B), *([unusable_context] if unusable_context else [])],
        [fact("f1", unusable_ref, "100"), fact("f2", "cb", "3")],
    )
    assert (result.status, result.reason_code, result.value) == ("not_assessable", code, None)


def test_additional_unusable_fact_of_counted_class_blocks() -> None:
    result = _economic(
        [
            class_context("ca", A),
            class_context("cb", B),
            context("cx", members=((AXIS, A), ("dei:LegalEntityAxis", "x:SubMember"))),
        ],
        [fact("f1", "ca", "100"), fact("f2", "cb", "3"), fact("f3", "cx", "40")],
    )
    assert (result.status, result.reason_code) == ("not_assessable", "skipped_class_fact")


def test_skipped_class_fact_of_other_instant_does_not_block() -> None:
    result = _economic(
        [
            class_context("ca", A),
            class_context("cb", B),
            context(
                "cx",
                members=((AXIS, A), ("dei:LegalEntityAxis", "x:SubMember")),
                instant="2025-10-28",
            ),
        ],
        [fact("f1", "ca", "100"), fact("f2", "cb", "3"), fact("f3", "cx", "40")],
    )
    assert result.status == "ok"
    assert result.value == Decimal("203")  # 100 × 2 + 3 × 1


def test_reported_total_mismatch_is_flagged_not_added() -> None:
    contexts = [class_context("ca", A), class_context("cb", B), context("c0")]
    mismatch = _economic(
        contexts, [fact("f1", "ca", "100"), fact("f2", "cb", "3"), fact("t", "c0", "104")]
    )
    assert mismatch.status == "ok"
    assert mismatch.value == Decimal("203")
    assert [w.code for w in mismatch.warnings] == ["total_mismatch"]
    assert "104" in mismatch.warnings[0].message and "103" in mismatch.warnings[0].message
    match = _economic(
        contexts, [fact("f1", "ca", "100"), fact("f2", "cb", "3"), fact("t", "c0", "103")]
    )
    assert match.status == "ok" and match.value == Decimal("203")
    assert match.warnings == ()


# --- M2.15a2 regressions: classes of the document == valid mappings ------------------------

ABC_MAPPINGS = (*XY_MAPPINGS, _mapping(C, "x-c", cik=CIK))
ABC_DOC_CONTEXTS = [class_context("ca", A), class_context("cb", B), class_context("cc", C)]


def _run(
    contexts: list[str], facts: list[str], mappings: tuple[ShareClassMapping, ...]
) -> EconomicShareCount:
    extraction = parse_share_class_counts(document(contexts, facts), accession=ACCESSION, cik=CIK)
    return economic_share_count(
        extraction, mappings, XY_EQUIVALENCES, day=DAY, base_security_id="x-b"
    )


def test_all_mapped_classes_present_is_ok() -> None:
    result = _run(
        ABC_DOC_CONTEXTS,
        [fact("f1", "ca", "100"), fact("f2", "cb", "3"), fact("f3", "cc", "7")],
        ABC_MAPPINGS,
    )
    assert result.status == "ok"
    assert result.value == Decimal("210")  # 100 × 2 + 3 × 1 + 7 × 1


def test_mapped_class_missing_in_document_is_not_assessable() -> None:
    result = _run(
        ABC_DOC_CONTEXTS[:2], [fact("f1", "ca", "100"), fact("f2", "cb", "3")], ABC_MAPPINGS
    )
    assert (result.status, result.reason_code) == ("not_assessable", "mapping_mismatch")
    assert result.reason and C in result.reason


def test_extra_class_in_document_without_mapping_is_not_assessable() -> None:
    result = _run(
        ABC_DOC_CONTEXTS,
        [fact("f1", "ca", "100"), fact("f2", "cb", "3"), fact("f3", "cc", "7")],
        XY_MAPPINGS,
    )
    assert (result.status, result.reason_code) == ("not_assessable", "unknown_member")
    assert result.reason and C in result.reason


def test_only_total_with_several_valid_mappings_is_not_assessable() -> None:
    result = _run([context("c0")], [fact("t", "c0", "110")], ABC_MAPPINGS)
    assert (result.status, result.reason_code) == ("not_assessable", "mapping_mismatch")


def test_single_class_requires_exactly_one_valid_mapping() -> None:
    doc = document([context("c0")], [fact("f1", "c0", "5")])
    extraction = parse_share_class_counts(doc, accession=ACCESSION, cik=CIK)
    for mappings in (
        (),
        (_mapping(None, "f", cik=CIK), _mapping(A, "f-a", cik=CIK)),
        (_mapping(None, "f", cik=CIK, valid_to=date(2026, 1, 1)),),
    ):
        result = economic_share_count(extraction, mappings, (), day=DAY, base_security_id="f")
        assert (result.status, result.reason_code) == ("not_assessable", "mapping_mismatch")
    # the one valid mapping may name the class member of the single class
    result = economic_share_count(
        extraction, (_mapping(A, "f", cik=CIK),), (), day=DAY, base_security_id="f"
    )
    assert result.status == "ok" and result.value == Decimal("5")


def test_class_like_or_unresolved_skipped_fact_blocks() -> None:
    base_contexts = [class_context("ca", A), class_context("cb", B)]
    base_facts = [fact("f1", "ca", "100"), fact("f2", "cb", "3")]
    class_like = context("cx", members=(("x:StatementClassOfStockAxis", "x:FooMember"),))
    unresolved = class_context("cz", "zz:CommonClassZMember")
    for extra_context, extra_fact in (
        (class_like, fact("f3", "cx", "9")),
        (unresolved, fact("f3", "cz", "9")),
        (
            class_context("cc", C),
            fact("f3", "cc", "9", concept="zz:EntityCommonStockSharesOutstanding"),
        ),
    ):
        result = _run([*base_contexts, extra_context], [*base_facts, extra_fact], XY_MAPPINGS)
        assert (result.status, result.reason_code) == ("not_assessable", "skipped_class_fact")
