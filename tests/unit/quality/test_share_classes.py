"""M2.15b2: share count lock (F4) lifted only with an evidenced economic class value.

Hand expectations as in tests/unit/normalization/test_share_classes.py (BRK 2,124,519,594
B equivalents on 2026-10-28; V without evidenced conversion rates stays blocked)."""

from datetime import date
from decimal import Decimal

from research.normalization import normalize
from research.quality import QUALITY_VERSION, QualityConfig, evaluate
from research.shares import ShareClassCount, ShareCountExtraction
from tests.unit.normalization.test_share_classes import (
    AS_OF,
    X_ACCESSION,
    _base_facts,
    _shares_fact,
    brk,
    classes,
    visa,
)


def _share_reasons(quality) -> list[str]:  # type: ignore[no-untyped-def]
    return [r for r in quality.blocking_reasons if "shares_outstanding" in r]


def _rules(quality, rule: str):  # type: ignore[no-untyped-def]
    return [f for f in quality.findings if f.rule_id == rule]


def test_version_is_1_5_0() -> None:
    assert QUALITY_VERSION == "1.5.0"
    assert QualityConfig().version == "1.5.0"


def test_without_class_value_brk_stays_blocked() -> None:
    old = _shares_fact("1103764", date(2010, 2, 18))
    quality = evaluate(normalize([*_base_facts(), old], AS_OF))
    assert any("not_reported" in r for r in _share_reasons(quality))
    assert _rules(quality, "shares_from_classes") == []


def test_brk_evidenced_class_value_lifts_lock_with_info_finding() -> None:
    old = _shares_fact("1103764", date(2010, 2, 18))
    quality = evaluate(normalize([*_base_facts(), old], AS_OF, share_counts=(brk(),)))
    assert _share_reasons(quality) == []
    [info] = _rules(quality, "shares_from_classes")
    assert info.severity == "info"
    assert info.status == "passed"
    assert info.metric == "shares_outstanding"
    assert info.period.end == date(2026, 10, 28)
    measured = dict(info.measured)
    assert measured["value"] == Decimal("2124519594")
    assert measured["accession"] == "0001193125-26-452412"
    assert measured["class_0.member"] == "us-gaap:CommonClassAMember"
    assert measured["class_0.ratio"] == Decimal("1500")
    assert measured["class_0.count"] == Decimal("480476")
    assert measured["class_1.ratio"] == Decimal("1")
    assert "Verhältnis brk-a" in info.reason
    [valuation] = [
        f for f in _rules(quality, "valuation_input") if f.metric == "shares_outstanding"
    ]
    assert dict(valuation.measured)["value"] == Decimal("2124519594")
    sources = next(c for c in quality.components if c.name == "sources")
    # Counts from the SEC filing; mappings/ratio confirmed manually in this fixture (E80).
    assert dict(sources.inputs)["shares_outstanding.providers"] == "manual,sec"


def test_visa_lock_remains_with_status_code() -> None:
    quality = evaluate(normalize(_base_facts(), AS_OF, share_counts=(visa(),)))
    reasons = _share_reasons(quality)
    assert any("missing_ratio" in r for r in reasons)
    [finding] = _rules(quality, "shares_from_classes")
    assert finding.status == "not_assessable"
    assert finding.severity == "warning"
    assert dict(finding.measured)["reason_code"] == "missing_ratio"


def test_single_class_company_unchanged_without_lock() -> None:
    facts = [*_base_facts(), _shares_fact("1000000", date(2026, 2, 10))]
    plain = evaluate(normalize(facts, AS_OF))
    checked = evaluate(normalize(facts, AS_OF, share_counts=(classes({None: "1000000"}),)))
    assert _share_reasons(plain) == _share_reasons(checked) == []
    assert checked.valuation_blocked == plain.valuation_blocked
    [passed] = _rules(checked, "shares_class_mismatch")
    assert passed.status == "passed" and passed.severity == "info"
    assert _rules(checked, "shares_from_classes") == []


def test_mismatch_not_single_class_blocks_with_warning() -> None:
    facts = [*_base_facts(), _shares_fact("1005001", date(2026, 2, 10))]
    quality = evaluate(
        normalize(facts, AS_OF, share_counts=(classes({"a:A": "600000", "a:B": "400000"}),))
    )
    reasons = _share_reasons(quality)
    assert any("shares_class_mismatch" in r for r in reasons)
    [warning] = _rules(quality, "shares_class_mismatch")
    assert warning.severity == "warning" and warning.status == "failed"
    assert warning.tolerance == Decimal("0.005")
    measured = dict(warning.measured)
    assert measured["reported"] == Decimal("1005001")
    assert measured["economic"] == Decimal("1000000")
    assert measured["deviation"] == Decimal("0.005001")


def test_reported_single_class_replaced_without_lock_but_warned() -> None:
    facts = [*_base_facts(), _shares_fact("600000", date(2026, 2, 10), X_ACCESSION)]
    quality = evaluate(
        normalize(facts, AS_OF, share_counts=(classes({"a:A": "600000", "a:B": "400000"}),))
    )
    assert _share_reasons(quality) == []
    [warning] = _rules(quality, "shares_class_mismatch")
    assert warning.severity == "warning" and warning.status == "failed"
    [info] = _rules(quality, "shares_from_classes")
    assert dict(info.measured)["value"] == Decimal("1000000")


def test_old_mismatch_does_not_block_current_class_value() -> None:
    facts = [*_base_facts(), _shares_fact("700", date(2026, 1, 15))]
    quality = evaluate(
        normalize(
            facts,
            AS_OF,
            share_counts=(
                classes({"a:A": "600", "a:B": "400"}, instant=date(2026, 1, 15)),
                classes({"a:A": "600000", "a:B": "400000"}, instant=date(2026, 2, 10)),
            ),
        )
    )
    assert _share_reasons(quality) == []
    assert any(f.status == "failed" for f in _rules(quality, "shares_class_mismatch"))


def test_conflicting_class_values_block_current_input() -> None:
    quality = evaluate(
        normalize(
            _base_facts(),
            AS_OF,
            share_counts=(
                classes({"a:A": "600000", "a:B": "400000"}),
                classes({"a:A": "600000", "a:B": "400001"}),
            ),
        )
    )
    reasons = _share_reasons(quality)
    assert reasons and any("conflict" in r for r in reasons)


def test_visa_not_assessable_blocks_present_classless_dei_value() -> None:
    """B1 (fix-1, review counterexample): V has several classes without evidenced rates; a
    classless dei value 1,733,000,000 on 2026-10-20 (one class only) must not be valued."""
    facts = [*_base_facts(), _shares_fact("1733000000", date(2026, 10, 20))]
    quality = evaluate(normalize(facts, AS_OF, share_counts=(visa(),)))
    reasons = _share_reasons(quality)
    assert any("share_classes missing_ratio" in r for r in reasons)
    assert not any("not_reported" in r for r in reasons)
    blocking = [
        f
        for f in _rules(quality, "shares_from_classes")
        if f.status == "failed" and f.period.end == date(2026, 10, 20)
    ]
    assert len(blocking) == 1
    measured = dict(blocking[0].measured)
    # Class document (2026-10-29) is newer than the dei value (2026-10-20); both are named.
    assert measured["class_document_instant"] == "2026-10-29"
    assert measured["reported_instant"] == "2026-10-20"


def test_older_class_document_still_blocks_newer_classless_value() -> None:
    facts = [*_base_facts(), _shares_fact("1733000000", date(2026, 11, 5))]
    quality = evaluate(normalize(facts, AS_OF, share_counts=(visa(),)))
    reasons = _share_reasons(quality)
    assert any("share_classes missing_ratio" in r and "2026-10-29" in r for r in reasons)
    assert any("2026-11-05" in r for r in reasons)


def test_single_class_not_assessable_keeps_present_value_unlocked() -> None:
    """Gegenprobe: without class dimension a not assessable result does not lock a value."""
    single = classes({None: "1000000"})
    assert single.status == "ok"
    from research.shares import economic_share_count

    not_assessable = economic_share_count(
        ShareCountExtraction(
            accession=X_ACCESSION,
            cik="0000123456",
            counts=(
                ShareClassCount(
                    concept="dei:EntityCommonStockSharesOutstanding",
                    class_member=None,
                    instant=date(2026, 2, 10),
                    value=Decimal("1000000"),
                    fact_id="F0",
                    context_id="C0",
                    hidden=False,
                    raw_text="1000000",
                    format=None,
                    scale=0,
                    decimals="INF",
                ),
            ),
            skipped=(),
            conflicts=(),
            class_members=(),
        ),
        (),
        (),
        day=date(2026, 11, 10),
        base_security_id="x-0",
    )
    assert not_assessable.status == "not_assessable"
    facts = [*_base_facts(), _shares_fact("1000000", date(2026, 2, 10))]
    plain = evaluate(normalize(facts, AS_OF))
    checked = evaluate(normalize(facts, AS_OF, share_counts=(not_assessable,)))
    assert _share_reasons(plain) == _share_reasons(checked) == []


def test_conflict_at_instant_of_present_value_blocks() -> None:
    """B2 (fix-1): single-class conflict (no class dimension) at the dei instant blocks."""
    facts = [*_base_facts(), _shares_fact("1000000", date(2026, 2, 10))]
    quality = evaluate(
        normalize(
            facts,
            AS_OF,
            share_counts=(classes({None: "1000000"}), classes({None: "1000001"})),
        )
    )
    reasons = _share_reasons(quality)
    assert any("share_classes conflict" in r for r in reasons)
    # B4: identical reasons are deduplicated.
    assert len(reasons) == len(set(reasons)) == 1
