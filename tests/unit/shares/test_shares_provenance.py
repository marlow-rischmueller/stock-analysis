"""M2.15b2: structured provenance of the economic share count (accession, concept, evidence).

Hand expectations: BRK fixture A 480,476 and B 1,403,805,594 shares on 2026-10-28; Class B has
1/1500 of the economic rights of Class A, so in B equivalents 480476 × 1500 + 1403805594 =
720714000 + 1403805594 = 2124519594."""

import hashlib
from datetime import date
from decimal import Decimal

from research.shares import (
    SHARES_VERSION,
    ShareClassCount,
    ShareClassEquivalence,
    ShareClassMapping,
    ShareCountExtraction,
    ShareEvidence,
    SkippedFact,
    economic_share_count,
    parse_share_class_counts,
)

from .helpers import fixture_text

A = "us-gaap:CommonClassAMember"
B = "us-gaap:CommonClassBMember"
BRK_CIK = "0001067983"
BRK_ACCESSION = "0001193125-26-452412"
DAY = date(2026, 11, 10)
ECONOMIC = (
    "Each share of Class B common stock possesses economic rights equal to "
    "one-fifteen-hundredth (1/1,500) of the economic rights of a share of Class A common stock."
)


def _mapping(member: str, security: str) -> ShareClassMapping:
    return ShareClassMapping(
        cik=BRK_CIK,
        class_member=member,
        security_id=security,
        valid_from=date(2000, 1, 1),
        evidence=ShareEvidence.manual(f"Mapping {member}"),
    )


def test_version_is_1_2_0_with_structured_provenance() -> None:
    assert SHARES_VERSION == "1.2.0"


def test_ok_result_carries_accession_concept_and_evidence_objects() -> None:
    text = fixture_text("brk_class_ab.htm")
    ratio_evidence = ShareEvidence.from_filing(text, accession=BRK_ACCESSION, excerpt=ECONOMIC)
    result = economic_share_count(
        parse_share_class_counts(text, accession=BRK_ACCESSION, cik=BRK_CIK),
        (_mapping(A, "brk-a"), _mapping(B, "brk-b")),
        (
            ShareClassEquivalence(
                security_id="brk-a",
                base_security_id="brk-b",
                ratio=Decimal("1500"),
                valid_from=date(2000, 1, 1),
                evidence=ratio_evidence,
            ),
        ),
        day=DAY,
        base_security_id="brk-b",
    )
    assert result.status == "ok"
    assert result.value == Decimal("2124519594")
    assert result.version == "1.2.0"
    assert result.accession == BRK_ACCESSION
    assert result.concept == "dei:EntityCommonStockSharesOutstanding"
    # Mapping A, ratio A, mapping B (B is the base: implicit 1, no evidence object), deduplicated.
    assert [s.note for s in result.sources if s.origin == "manual_confirmed"] == [
        f"Mapping {A}",
        f"Mapping {B}",
    ]
    official = [s for s in result.sources if s.origin == "official_filing"]
    assert len(official) == 1
    assert official[0].accession == BRK_ACCESSION
    assert official[0].document_sha256 == hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_not_assessable_result_keeps_accession_without_sources() -> None:
    result = economic_share_count(
        parse_share_class_counts(
            fixture_text("brk_class_ab.htm"), accession=BRK_ACCESSION, cik=BRK_CIK
        ),
        (_mapping(A, "brk-a"), _mapping(B, "brk-b")),
        (),
        day=DAY,
        base_security_id="brk-b",
    )
    assert result.status == "not_assessable"
    assert result.reason_code == "missing_ratio"
    assert result.accession == BRK_ACCESSION
    assert result.sources == ()


# --- M2.15b2b: B2 test gaps -----------------------------------------------------------------


def _count(member: str, value: str) -> ShareClassCount:
    return ShareClassCount(
        concept="dei:EntityCommonStockSharesOutstanding",
        class_member=member,
        instant=date(2026, 10, 28),
        value=Decimal(value),
        fact_id=f"F_{member}",
        context_id=f"C_{member}",
        hidden=False,
        raw_text=value,
        format=None,
        scale=0,
        decimals="INF",
    )


def _skipped(status: str, instant: date) -> SkippedFact:
    return SkippedFact(
        fact_id=f"S_{status}",
        concept="dei:EntityCommonStockSharesOutstanding",
        context_id=f"CS_{status}",
        reason_code="unknown_format",
        reason="Format unbekannt",
        class_status=status,  # type: ignore[arg-type]
        instant=instant,
    )


def test_document_instant_includes_later_blocking_skipped_class_fact_only() -> None:
    """Counts on 2026-10-28; a skipped class fact dated 2026-11-05 dates the document (same
    definition as storage: counts, conflicts, blocking skipped facts); a later skipped fact
    without class axis (2026-11-07) does not."""
    extraction = ShareCountExtraction(
        accession=BRK_ACCESSION,
        cik=BRK_CIK,
        counts=(_count(A, "2"), _count(B, "3")),
        skipped=(_skipped("class", date(2026, 11, 5)), _skipped("no_class", date(2026, 11, 7))),
        conflicts=(),
        class_members=(A, B),
    )
    result = economic_share_count(
        extraction,
        (_mapping(A, "brk-a"), _mapping(B, "brk-b")),
        (
            ShareClassEquivalence(
                security_id="brk-a",
                base_security_id="brk-b",
                ratio=Decimal("1500"),
                valid_from=date(2000, 1, 1),
                evidence=ShareEvidence.manual("Verhältnis"),
            ),
        ),
        day=DAY,
        base_security_id="brk-b",
    )
    assert result.status == "ok"
    assert result.value == Decimal("3003")  # 2 × 1500 + 3
    assert result.document_instant == date(2026, 11, 5)
    assert result.class_members == (A, B)


def test_identical_evidence_objects_are_listed_once() -> None:
    shared = ShareEvidence.manual("Gemeinsamer Beleg für beide Klassen")
    mappings = tuple(
        ShareClassMapping(
            cik=BRK_CIK,
            class_member=member,
            security_id=security,
            valid_from=date(2000, 1, 1),
            evidence=shared,
        )
        for member, security in ((A, "brk-a"), (B, "brk-b"))
    )
    ratio = ShareEvidence.manual("Verhältnis")
    result = economic_share_count(
        parse_share_class_counts(
            fixture_text("brk_class_ab.htm"), accession=BRK_ACCESSION, cik=BRK_CIK
        ),
        mappings,
        (
            ShareClassEquivalence(
                security_id="brk-a",
                base_security_id="brk-b",
                ratio=Decimal("1500"),
                valid_from=date(2000, 1, 1),
                evidence=ratio,
            ),
        ),
        day=DAY,
        base_security_id="brk-b",
    )
    assert result.sources == (shared, ratio)
