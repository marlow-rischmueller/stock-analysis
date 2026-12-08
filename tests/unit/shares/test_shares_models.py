"""M2.15a: contracts ShareEvidence, ShareClassMapping, ShareClassEquivalence (E80 evidence rule)."""

import hashlib
from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from research.shares import ShareClassEquivalence, ShareClassMapping, ShareEvidence

from .helpers import fixture_text

BRK_ACCESSION = "0001193125-26-452412"
ECONOMIC = (
    "Each share of Class B common stock possesses economic rights equal to "
    "one-fifteen-hundredth (1/1,500) of the economic rights of a share of Class A common stock."
)


def _official() -> ShareEvidence:
    return ShareEvidence.from_filing(
        fixture_text("brk_class_ab.htm"), accession=BRK_ACCESSION, excerpt=ECONOMIC
    )


def test_official_evidence_requires_excerpt_in_visible_text_whitespace_normalized() -> None:
    doc = fixture_text("brk_class_ab.htm")
    # excerpt spans <b> markup, &#160; and a line break in the source
    evidence = ShareEvidence.from_filing(doc, accession=BRK_ACCESSION, excerpt=f"  {ECONOMIC}\n")
    assert evidence.origin == "official_filing"
    assert evidence.accession == BRK_ACCESSION
    assert evidence.excerpt == ECONOMIC
    assert evidence.document_sha256 == hashlib.sha256(doc.encode("utf-8")).hexdigest()
    assert evidence.note is None
    as_bytes = ShareEvidence.from_filing(
        doc.encode("ascii"), accession=BRK_ACCESSION, excerpt=ECONOMIC
    )
    assert as_bytes == evidence


@pytest.mark.parametrize(
    "excerpt",
    [
        "Each share of Class B common stock possesses voting rights equal to one-tenth",
        "Each Class A share carries hidden economic rights text",  # only in ix:hidden
        "brka-20260930 (Fixture)",  # only in <title>
        "Each share of Class B <b>common</b> stock possesses economic rights",
        "Class A",  # too short
    ],
)
def test_excerpt_not_in_visible_document_gives_no_official_filing(excerpt: str) -> None:
    with pytest.raises(ValueError):
        ShareEvidence.from_filing(
            fixture_text("brk_class_ab.htm"), accession=BRK_ACCESSION, excerpt=excerpt
        )


def test_official_evidence_requires_valid_accession() -> None:
    with pytest.raises((ValueError, ValidationError)):
        ShareEvidence.from_filing(fixture_text("brk_class_ab.htm"), accession="x", excerpt=ECONOMIC)


def test_manual_evidence_requires_note() -> None:
    evidence = ShareEvidence.manual("  Investor-Relations-Bestätigung vom 2026-11-02  ")
    assert evidence.origin == "manual_confirmed"
    assert evidence.note == "Investor-Relations-Bestätigung vom 2026-11-02"
    assert evidence.accession is None and evidence.excerpt is None
    for note in ("", "   "):
        with pytest.raises((ValueError, ValidationError)):
            ShareEvidence.manual(note)


def test_direct_construction_rules() -> None:
    with pytest.raises(ValidationError):
        ShareEvidence(origin="official_filing", note="x")
    with pytest.raises(ValidationError):
        ShareEvidence(origin="official_filing", accession=BRK_ACCESSION, excerpt=ECONOMIC)
    with pytest.raises(ValidationError):
        ShareEvidence(origin="manual_confirmed")
    with pytest.raises(ValidationError):
        ShareEvidence(origin="manual_confirmed", note="n", accession=BRK_ACCESSION)
    with pytest.raises(ValidationError):
        ShareEvidence(origin="other", note="n")  # type: ignore[arg-type]


def test_equivalence_ratio_rules() -> None:
    ok = ShareClassEquivalence(
        security_id="brk-a",
        base_security_id="brk-b",
        ratio=Decimal("1500"),
        valid_from=date(2010, 1, 21),
        evidence=_official(),
    )
    assert ok.ratio == Decimal("1500") and ok.valid_to is None
    assert ShareClassEquivalence.model_validate_json(ok.model_dump_json()) == ok
    base: dict[str, object] = {
        "security_id": "brk-a",
        "base_security_id": "brk-b",
        "valid_from": date(2010, 1, 21),
        "evidence": ShareEvidence.manual("n"),
    }
    for bad in (Decimal("0"), Decimal("-1"), Decimal("NaN"), Decimal("Infinity"), 1500.0, True):
        with pytest.raises(ValidationError):
            ShareClassEquivalence.model_validate({**base, "ratio": bad})
    with pytest.raises(ValidationError):
        ShareClassEquivalence.model_validate(
            {**base, "ratio": Decimal("2"), "valid_to": date(2010, 1, 21)}
        )
    with pytest.raises(ValidationError):
        ShareClassEquivalence.model_validate(
            {**base, "base_security_id": "brk-a", "ratio": Decimal("1")}
        )
    with pytest.raises(ValidationError):
        ShareClassEquivalence.model_validate({**base, "ratio": Decimal("2"), "extra": "x"})
    with pytest.raises(ValidationError):
        ok.ratio = Decimal("2")


def test_mapping_contract() -> None:
    mapping = ShareClassMapping.model_validate(
        {
            "cik": 1067983,
            "class_member": "us-gaap:CommonClassBMember",
            "security_id": "brk-b",
            "valid_from": date(1996, 5, 6),
            "evidence": ShareEvidence.manual("Deckblatt 10-Q: Class B = BRK.B"),
        }
    )
    assert mapping.cik == "0001067983"
    with pytest.raises(ValidationError):
        ShareClassMapping(
            cik="0001067983",
            class_member=" ",
            security_id="brk-b",
            valid_from=date(1996, 5, 6),
            evidence=ShareEvidence.manual("n"),
        )
    with pytest.raises(ValidationError):
        ShareClassMapping(
            cik="0001067983",
            class_member="us-gaap:CommonClassBMember",
            security_id="brk-b",
            valid_from=date(2000, 1, 1),
            valid_to=date(1999, 1, 1),
            evidence=ShareEvidence.manual("n"),
        )
