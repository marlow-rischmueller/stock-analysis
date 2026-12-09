"""M2.15b1: F22 (entity identifier normalization, foreign class facts block) and exact Decimal.

Hand expectations: EFM 6.5.1 requires one entity identifier per instance; xs:anyURI and the
identifier (xs:token) are whitespace-collapsed before comparison (XML Schema 1.1 Part 2)."""

from datetime import date
from decimal import Decimal

from research.shares import (
    SHARES_VERSION,
    ShareClassCount,
    ShareClassEquivalence,
    ShareClassMapping,
    ShareCountExtraction,
    ShareEvidence,
    economic_share_count,
    parse_share_class_counts,
)

from .helpers import ACCESSION, AXIS, CIK, class_context, document, fact

A = "us-gaap:CommonClassAMember"
B = "us-gaap:CommonClassBMember"
C = "us-gaap:CommonClassCMember"
DAY = date(2026, 11, 10)
MAPPINGS = (
    ShareClassMapping(
        cik=CIK,
        class_member=A,
        security_id="x-a",
        valid_from=date(2000, 1, 1),
        evidence=ShareEvidence.manual("A"),
    ),
    ShareClassMapping(
        cik=CIK,
        class_member=B,
        security_id="x-b",
        valid_from=date(2000, 1, 1),
        evidence=ShareEvidence.manual("B"),
    ),
)


def _eq(ratio: str) -> ShareClassEquivalence:
    return ShareClassEquivalence(
        security_id="x-a",
        base_security_id="x-b",
        ratio=Decimal(ratio),
        valid_from=date(2000, 1, 1),
        evidence=ShareEvidence.manual("Verhältnis"),
    )


def _raw_context(context_id: str, member: str, *, scheme: str, identifier: str) -> str:
    return (
        f'<xbrli:context id="{context_id}"><xbrli:entity>'
        f'<xbrli:identifier scheme="{scheme}">{identifier}</xbrli:identifier>'
        f'<xbrli:segment><xbrldi:explicitMember dimension="{AXIS}">{member}'
        "</xbrldi:explicitMember></xbrli:segment></xbrli:entity>"
        "<xbrli:period><xbrli:instant>2026-10-28</xbrli:instant></xbrli:period></xbrli:context>"
    )


def _parse(contexts: list[str], facts: list[str]) -> ShareCountExtraction:
    return parse_share_class_counts(document(contexts, facts), accession=ACCESSION, cik=CIK)


def test_version_is_1_1_0_after_rule_change() -> None:
    assert SHARES_VERSION == "1.2.0"  # 1.1.0 (F22) superseded by M2.15b2 provenance


def test_scheme_and_identifier_are_whitespace_collapsed_before_comparison() -> None:
    contexts = [
        _raw_context("ca", A, scheme="  http://www.sec.gov/CIK \n", identifier=f"\n {CIK}  "),
        class_context("cb", B),
    ]
    result = _parse(contexts, [fact("f1", "ca", "100"), fact("f2", "cb", "3")])
    assert {c.class_member: c.value for c in result.counts} == {
        A: Decimal("100"),
        B: Decimal("3"),
    }
    assert result.skipped == ()
    assert result.class_members == (A, B)


def test_foreign_scheme_spelling_with_class_axis_blocks_sum() -> None:
    # "http://www.sec.gov/CIK/" is a different anyURI: another entity, but on the class axis.
    contexts = [
        class_context("ca", A),
        class_context("cb", B),
        _raw_context("cx", C, scheme="http://www.sec.gov/CIK/", identifier=CIK),
    ]
    extraction = _parse(
        contexts, [fact("f1", "ca", "100"), fact("f2", "cb", "3"), fact("f3", "cx", "40")]
    )
    skipped = {s.fact_id: (s.reason_code, s.class_status) for s in extraction.skipped}
    assert skipped == {"f3": ("entity_mismatch", "class")}
    # classes of another entity are not classes of this issuer (C is not recorded)
    assert extraction.class_members == (A, B)
    result = economic_share_count(
        extraction, MAPPINGS, (_eq("2"),), day=DAY, base_security_id="x-b"
    )
    assert (result.status, result.reason_code, result.value) == (
        "not_assessable",
        "skipped_class_fact",
        None,
    )
    assert result.reason is not None and "f3" in result.reason


def test_foreign_cik_with_class_axis_blocks_sum() -> None:
    contexts = [
        class_context("ca", A),
        class_context("cb", B),
        class_context("cx", B, cik="0000999999"),
    ]
    extraction = _parse(
        contexts, [fact("f1", "ca", "100"), fact("f2", "cb", "3"), fact("f3", "cx", "40")]
    )
    result = economic_share_count(
        extraction, MAPPINGS, (_eq("2"),), day=DAY, base_security_id="x-b"
    )
    assert (result.status, result.reason_code) == ("not_assessable", "skipped_class_fact")


def test_foreign_entity_without_class_axis_stays_non_blocking() -> None:
    contexts = [
        class_context("ca", A),
        class_context("cb", B),
        _raw_context("cx", A, scheme="http://www.sec.gov/CIK", identifier="0000999999").replace(
            f'<xbrli:segment><xbrldi:explicitMember dimension="{AXIS}">{A}'
            "</xbrldi:explicitMember></xbrli:segment>",
            "",
        ),
    ]
    extraction = _parse(
        contexts, [fact("f1", "ca", "100"), fact("f2", "cb", "3"), fact("f3", "cx", "40")]
    )
    assert [(s.fact_id, s.class_status) for s in extraction.skipped] == [("f3", "other_entity")]
    result = economic_share_count(
        extraction, MAPPINGS, (_eq("2"),), day=DAY, base_security_id="x-b"
    )
    assert result.status == "ok"
    assert result.value == Decimal("203")  # 100 × 2 + 3 × 1


# --- exact Decimal arithmetic -----------------------------------------------------------------


def _count(member: str, fact_id: str, value: str) -> ShareClassCount:
    return ShareClassCount(
        concept="dei:EntityCommonStockSharesOutstanding",
        class_member=member,
        class_member_namespace="http://fasb.org/us-gaap/2026",
        instant=date(2026, 10, 28),
        value=Decimal(value),
        fact_id=fact_id,
        context_id="c-" + fact_id,
        hidden=False,
        raw_text=value,
        format=None,
        scale=0,
        decimals="INF",
    )


def _extraction(a_value: str, b_value: str) -> ShareCountExtraction:
    return ShareCountExtraction(
        accession=ACCESSION,
        cik=CIK,
        counts=(_count(A, "fa", a_value), _count(B, "fb", b_value)),
        skipped=(),
        conflicts=(),
        class_members=(A, B),
    )


def test_product_beyond_default_context_precision_is_exact() -> None:
    # 1403805594 × (1 + 10^-28): 38 significant digits, more than the default context (28).
    result = economic_share_count(
        _extraction("1403805594", "1"),
        MAPPINGS,
        (_eq("1.0000000000000000000000000001"),),
        day=DAY,
        base_security_id="x-b",
    )
    assert result.status == "ok"
    assert result.inputs[0].product == Decimal("1403805594.0000000000000000001403805594")
    assert result.value == Decimal("1403805595.0000000000000000001403805594")


def test_sum_beyond_default_context_precision_is_exact() -> None:
    # each product exact, the sum has 31 significant digits
    result = economic_share_count(
        _extraction("1", "1000000000000000000000000000000"),
        MAPPINGS,
        (_eq("1"),),
        day=DAY,
        base_security_id="x-b",
    )
    assert result.status == "ok"
    assert result.value == Decimal("1000000000000000000000000000001")


def test_inexact_product_is_not_assessable_never_rounded() -> None:
    # 25 × 28 significant digits, last digits 7 × 3: at least 52 digits, beyond precision 50
    result = economic_share_count(
        _extraction("1234567890123456789012347", "1"),
        MAPPINGS,
        (_eq("1.234567890123456789012345673"),),
        day=DAY,
        base_security_id="x-b",
    )
    assert (result.status, result.reason_code, result.value) == ("not_assessable", "inexact", None)
