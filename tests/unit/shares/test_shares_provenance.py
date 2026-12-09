"""M2.15b2: structured provenance of the economic share count (accession, concept, evidence).

Hand expectations: BRK fixture A 480,476 and B 1,403,805,594 shares on 2026-10-28; Class B has
1/1500 of the economic rights of Class A, so in B equivalents 480476 × 1500 + 1403805594 =
720714000 + 1403805594 = 2124519594."""

import hashlib
from datetime import date
from decimal import Decimal

from research.shares import (
    SHARES_VERSION,
    ShareClassEquivalence,
    ShareClassMapping,
    ShareEvidence,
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
