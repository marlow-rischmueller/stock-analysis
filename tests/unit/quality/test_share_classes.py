"""M2.15b2: share count lock (F4) lifted only with an evidenced economic class value.

Hand expectations as in tests/unit/normalization/test_share_classes.py (BRK 2,124,519,594
B equivalents on 2026-10-28; V without evidenced conversion rates stays blocked)."""

from datetime import date
from decimal import Decimal

import pytest

from research.normalization import normalize
from research.quality import QUALITY_VERSION, QualityConfig, evaluate
from research.shares import (
    EconomicShareCount,
    ShareClassCount,
    ShareClassMapping,
    ShareCountExtraction,
    ShareEvidence,
)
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


# --- M2.15b2b (E116): positive rule for multi-class companies -----------------------------
# A classless value of a multi-class company is valued only if (a) the selected value is an
# applied ok class value or (b) an ok class result confirms it within the tolerance at the
# same instant. Everything else blocks and names both instants.


def _ambiguous(**fields) -> EconomicShareCount:  # type: ignore[no-untyped-def]
    return EconomicShareCount(
        status="not_assessable",
        value=None,
        base_security_id="v-0",
        day=date(2026, 11, 10),
        instant=None,
        formula="",
        inputs=(),
        evidence=(),
        reason_code="ambiguous",
        reason="Mehrere Filings zum Stichtag mit abweichendem Ergebnis",
        **fields,
    )


def test_old_blocked_mismatch_blocks_newer_classless_value() -> None:
    """Counterexample (i): blocked_mismatch on 2026-02-10 (480,000 vs. 1,000,000, no single
    class) and a newer classless value 479,000 on 2026-04-28 must not be valued."""
    facts = [
        *_base_facts(),
        _shares_fact("480000", date(2026, 2, 10)),
        _shares_fact("479000", date(2026, 4, 28)),
    ]
    quality = evaluate(
        normalize(facts, AS_OF, share_counts=(classes({"a:A": "600000", "a:B": "400000"}),))
    )
    reasons = [r for r in _share_reasons(quality) if "share_classes" in r]
    assert any("2026-02-10" in r and "2026-04-28" in r for r in reasons)
    assert quality.valuation_blocked


def test_brk_ok_older_class_value_blocks_newer_classless_class_a_count() -> None:
    """Counterexample (ii): BRK ok on 2026-10-28 (2,124,519,594 B equivalents); a classless dei
    value 480,476 on 2026-11-05 is the Class A count only (factor ≈ 4400) → blocked."""
    facts = [*_base_facts(), _shares_fact("480476", date(2026, 11, 5))]
    quality = evaluate(normalize(facts, AS_OF, share_counts=(brk(),)))
    reasons = [r for r in _share_reasons(quality) if "share_classes" in r]
    assert any("2026-10-28" in r and "2026-11-05" in r for r in reasons)
    assert quality.valuation_blocked
    [blocking] = [
        f
        for f in _rules(quality, "shares_from_classes")
        if f.status == "failed" and f.period.end == date(2026, 11, 5)
    ]
    measured = dict(blocking.measured)
    assert measured["class_document_instant"] == "2026-10-28"
    assert measured["reported_instant"] == "2026-11-05"


def test_brk_ok_without_class_members_field_still_counts_as_multi_class() -> None:
    """Multi-class is also recognised from the class inputs (A and B)."""
    facts = [*_base_facts(), _shares_fact("480476", date(2026, 11, 5))]
    legacy = brk().model_copy(update={"class_members": ()})
    quality = evaluate(normalize(facts, AS_OF, share_counts=(legacy,)))
    assert any("share_classes" in r for r in _share_reasons(quality))


@pytest.mark.parametrize(
    "fields",
    [
        {},  # no class information at all (unknown) → treated as multi-class
        {
            "class_members": ("us-gaap:CommonClassAMember", "v:CommonClassB1Member"),
            "document_instant": date(2026, 10, 29),
        },
    ],
)
def test_ambiguous_result_blocks_classless_value(fields) -> None:  # type: ignore[no-untyped-def]
    """Counterexample (iii): ambiguous (several filings) plus a classless 1,733,000,000."""
    facts = [*_base_facts(), _shares_fact("1733000000", date(2026, 10, 20))]
    quality = evaluate(normalize(facts, AS_OF, share_counts=(_ambiguous(**fields),)))
    reasons = [r for r in _share_reasons(quality) if "share_classes ambiguous" in r]
    assert reasons and any("2026-10-20" in r for r in reasons)
    assert quality.valuation_blocked


def test_no_count_without_document_leaves_classless_value_unchanged() -> None:
    """Gegenprobe: no captured class document (stored no_count) = no class result."""
    facts = [*_base_facts(), _shares_fact("1000000", date(2026, 2, 10))]
    no_count = _ambiguous().model_copy(update={"reason_code": "no_count", "reason": "keine"})
    plain = evaluate(normalize(facts, AS_OF))
    checked = evaluate(normalize(facts, AS_OF, share_counts=(no_count,)))
    assert _share_reasons(plain) == _share_reasons(checked) == []


def test_one_class_member_is_not_multi_class() -> None:
    """Gegenprobe: a document with exactly one class member is single-class."""
    facts = [*_base_facts(), _shares_fact("1000000", date(2026, 4, 28))]
    single = classes({"a:A": "1000000"})
    assert single.status == "ok" and single.class_members == ("a:A",)
    quality = evaluate(normalize(facts, AS_OF, share_counts=(single,)))
    assert _share_reasons(quality) == []


def test_reported_within_tolerance_same_instant_is_valued() -> None:
    facts = [*_base_facts(), _shares_fact("1004999", date(2026, 2, 10))]
    quality = evaluate(
        normalize(facts, AS_OF, share_counts=(classes({"a:A": "600000", "a:B": "400000"}),))
    )
    assert _share_reasons(quality) == []
    [valuation] = [
        f for f in _rules(quality, "valuation_input") if f.metric == "shares_outstanding"
    ]
    assert dict(valuation.measured)["value"] == Decimal("1004999")


def test_reported_within_tolerance_other_instant_blocks() -> None:
    """Confirmed on 2026-02-10 only; the newer classless value on 2026-04-28 is unconfirmed."""
    facts = [
        *_base_facts(),
        _shares_fact("1000000", date(2026, 2, 10)),
        _shares_fact("1000000", date(2026, 4, 28)),
    ]
    quality = evaluate(
        normalize(facts, AS_OF, share_counts=(classes({"a:A": "600000", "a:B": "400000"}),))
    )
    reasons = [r for r in _share_reasons(quality) if "share_classes" in r]
    assert any("2026-02-10" in r and "2026-04-28" in r for r in reasons)


def test_latest_class_result_single_class_unlocks_after_unification() -> None:
    """Only the latest class result decides: an older two-class document does not lock a
    value confirmed by a newer single-class document."""
    facts = [*_base_facts(), _shares_fact("1000000", date(2026, 4, 28))]
    quality = evaluate(
        normalize(
            facts,
            AS_OF,
            share_counts=(
                classes({"a:A": "600000", "a:B": "400000"}, instant=date(2026, 2, 10)),
                classes({None: "1000000"}, instant=date(2026, 4, 28)),
            ),
        )
    )
    assert _share_reasons(quality) == []


def test_conflict_at_balance_instant_without_value_names_conflict() -> None:
    """B2: conflict exactly at the instant of the missing selected slot explains the lock."""
    quality = evaluate(
        normalize(
            _base_facts(),
            AS_OF,
            share_counts=(
                classes({None: "1000000"}, instant=date(2025, 12, 31)),
                classes({None: "1000001"}, instant=date(2025, 12, 31)),
            ),
        )
    )
    reasons = _share_reasons(quality)
    assert any("share_classes conflict" in r for r in reasons)


def test_latest_single_class_not_assessable_result_overrides_older_multi_class() -> None:
    """Latest class document (2026-04-28) has no class dimension (not assessable: no mapping);
    the older two-class document (2026-02-10) no longer decides → unchanged, no lock."""
    from research.shares import economic_share_count

    latest = economic_share_count(
        ShareCountExtraction(
            accession=X_ACCESSION,
            cik="0000123456",
            counts=(
                ShareClassCount(
                    concept="dei:EntityCommonStockSharesOutstanding",
                    class_member=None,
                    instant=date(2026, 4, 28),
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
    assert (latest.status, latest.reason_code) == ("not_assessable", "mapping_mismatch")
    facts = [*_base_facts(), _shares_fact("1000000", date(2026, 4, 28))]
    quality = evaluate(
        normalize(
            facts,
            AS_OF,
            share_counts=(classes({"a:A": "600000", "a:B": "400000"}), latest),
        )
    )
    assert _share_reasons(quality) == []


# --- M2.15b2b fix-1: closed single-class definition, lock codes, newest over all results ----

BRK_A = "us-gaap:CommonClassAMember"


def _brk_like(
    *, counted: bool, skip_instant: date, status: str, mapped: bool = True
) -> EconomicShareCount:
    """A counted with dimension (480,476) or nothing counted; the B fact is skipped as
    class-like/unknown (e.g. unbound prefix) and is NOT in class_members."""
    from research.shares import SkippedFact, economic_share_count

    counts = (
        (
            ShareClassCount(
                concept="dei:EntityCommonStockSharesOutstanding",
                class_member=BRK_A,
                instant=date(2026, 10, 28),
                value=Decimal("480476"),
                fact_id="F_A",
                context_id="C_A",
                hidden=False,
                raw_text="480,476",
                format=None,
                scale=0,
                decimals="INF",
            ),
        )
        if counted
        else ()
    )
    return economic_share_count(
        ShareCountExtraction(
            accession=X_ACCESSION,
            cik="0000123456",
            counts=counts,
            skipped=(
                SkippedFact(
                    fact_id="F_B",
                    concept="dei:EntityCommonStockSharesOutstanding",
                    context_id="C_B",
                    reason_code="unresolved_prefix",
                    reason="Präfix nicht gebunden",
                    class_status=status,  # type: ignore[arg-type]
                    instant=skip_instant,
                ),
            ),
            conflicts=(),
            class_members=(BRK_A,) if counted else (),
        ),
        (
            (
                ShareClassMapping(
                    cik="0000123456",
                    class_member=BRK_A,
                    security_id="x-0",
                    valid_from=date(2000, 1, 1),
                    evidence=ShareEvidence.manual("Mapping A"),
                ),
            )
            if mapped
            else ()
        ),
        (),
        day=date(2026, 11, 10),
        base_security_id="x-0",
    )


@pytest.mark.parametrize("status", ["unknown", "class_like"])
@pytest.mark.parametrize(
    ("skip_instant", "expected"),
    [
        (date(2026, 10, 28), ("not_assessable", "skipped_class_fact")),  # counterexample (1)
        (date(2026, 9, 30), ("ok", None)),  # skipped class-like fact on another date
    ],
)
def test_skipped_class_like_fact_counts_as_multi_class(  # type: ignore[no-untyped-def]
    status, skip_instant, expected
) -> None:
    economic = _brk_like(counted=True, skip_instant=skip_instant, status=status)
    assert (economic.status, economic.reason_code) == expected
    facts = [*_base_facts(), _shares_fact("480476", date(2026, 11, 5))]
    quality = evaluate(normalize(facts, AS_OF, share_counts=(economic,)))
    reasons = [r for r in _share_reasons(quality) if "share_classes" in r]
    assert any("2026-11-05" in r for r in reasons)
    assert quality.valuation_blocked


@pytest.mark.parametrize("status", ["unknown", "class_like"])
def test_all_class_facts_skipped_no_count_with_document_blocks(status) -> None:  # type: ignore[no-untyped-def]
    """Counterexample (2): no usable count, the class facts are skipped → no_count WITH
    document (accession, document_instant) is a class result, not \"no class result\"."""
    economic = _brk_like(counted=False, skip_instant=date(2026, 10, 28), status=status)
    assert (economic.status, economic.reason_code) == ("not_assessable", "no_count")
    assert economic.accession == X_ACCESSION
    assert economic.document_instant == date(2026, 10, 28)
    facts = [*_base_facts(), _shares_fact("480476", date(2026, 11, 5))]
    quality = evaluate(normalize(facts, AS_OF, share_counts=(economic,)))
    reasons = _share_reasons(quality)
    assert any("share_classes no_count" in r and "2026-11-05" in r for r in reasons)


@pytest.mark.parametrize("members", [(), ("us-gaap:CommonClassAMember",)])
def test_ambiguous_with_at_most_one_united_member_blocks(members) -> None:  # type: ignore[no-untyped-def]
    facts = [*_base_facts(), _shares_fact("1733000000", date(2026, 10, 20))]
    economic = _ambiguous(class_members=members, document_instant=date(2026, 10, 29))
    quality = evaluate(normalize(facts, AS_OF, share_counts=(economic,)))
    assert any("share_classes ambiguous" in r for r in _share_reasons(quality))


def test_lock_codes_name_the_cause() -> None:
    """B2: older ok → multi_class_unconfirmed; older mismatch → shares_class_mismatch;
    older conflict → conflict (each with both instants)."""
    newer = _shares_fact("479000", date(2026, 4, 28))
    brk_case = evaluate(
        normalize(
            [*_base_facts(), _shares_fact("480476", date(2026, 11, 5))],
            AS_OF,
            share_counts=(brk(),),
        )
    )
    assert any(
        "share_classes multi_class_unconfirmed" in r and "2026-10-28" in r
        for r in _share_reasons(brk_case)
    )
    mismatch = evaluate(
        normalize(
            [*_base_facts(), _shares_fact("480000", date(2026, 2, 10)), newer],
            AS_OF,
            share_counts=(classes({"a:A": "600000", "a:B": "400000"}),),
        )
    )
    assert any(
        "share_classes shares_class_mismatch" in r and "2026-04-28" in r
        for r in _share_reasons(mismatch)
    )
    conflict = evaluate(
        normalize(
            [*_base_facts(), newer],
            AS_OF,
            share_counts=(
                classes({"a:A": "600000", "a:B": "400000"}),
                classes({"a:A": "600000", "a:B": "400001"}),
            ),
        )
    )
    assert any(
        "share_classes conflict" in r and "2026-02-10" in r and "2026-04-28" in r
        for r in _share_reasons(conflict)
    )


def test_newest_result_is_taken_over_all_results_including_duplicates() -> None:
    """B3: identical two-class ok results (day 2026-11-01 and 2026-11-10) and a single-class
    result (day 2026-11-05). The newest result is the two-class one of 2026-11-10, so the
    unconfirmed classless value of 2026-05-15 is locked."""
    two = classes({"a:A": "600000", "a:B": "400000"})
    older = two.model_copy(update={"day": date(2026, 11, 1)})
    single = classes({None: "1000000"}, instant=date(2026, 4, 28)).model_copy(
        update={"day": date(2026, 11, 5)}
    )
    facts = [*_base_facts(), _shares_fact("990000", date(2026, 5, 15))]
    quality = evaluate(normalize(facts, AS_OF, share_counts=(older, single, two)))
    assert any("share_classes" in r and "2026-05-15" in r for r in _share_reasons(quality))


def _locked(economic: EconomicShareCount) -> bool:
    facts = [*_base_facts(), _shares_fact("480476", date(2026, 11, 5))]
    quality = evaluate(normalize(facts, AS_OF, share_counts=(economic,)))
    return any("share_classes" in r and "2026-11-05" in r for r in _share_reasons(quality))


def test_unmapped_class_with_skipped_class_like_fact_on_other_date_blocks() -> None:
    economic = _brk_like(
        counted=True, skip_instant=date(2026, 9, 30), status="unknown", mapped=False
    )
    assert (economic.status, economic.reason_code) == ("not_assessable", "unknown_member")
    assert economic.class_members == (BRK_A,)
    assert _locked(economic)


def test_no_count_with_accession_but_without_date_is_a_class_result() -> None:
    """Only a skipped fact without class axis: no_count, accession set, no document date →
    still a class result (not \"no class result\"), not explicitly single-class → locked."""
    economic = _brk_like(counted=False, skip_instant=date(2026, 10, 28), status="no_class")
    assert (economic.status, economic.reason_code) == ("not_assessable", "no_count")
    assert economic.accession == X_ACCESSION and economic.document_instant is None
    assert _locked(economic)


def test_ambiguous_document_without_member_is_multi_class() -> None:
    """Two concepts in one document → ambiguous (accession set, no member) → not explicitly
    single-class → locked."""
    from research.shares import economic_share_count

    counts = tuple(
        ShareClassCount(
            concept=concept,
            class_member=None,
            instant=date(2026, 10, 28),
            value=Decimal("480476"),
            fact_id=f"F{i}",
            context_id=f"C{i}",
            hidden=False,
            raw_text="480,476",
            format=None,
            scale=0,
            decimals="INF",
        )
        for i, concept in enumerate(
            ("dei:EntityCommonStockSharesOutstanding", "x:OtherSharesOutstanding")
        )
    )
    economic = economic_share_count(
        ShareCountExtraction(
            accession=X_ACCESSION,
            cik="0000123456",
            counts=counts,
            skipped=(),
            conflicts=(),
            class_members=(),
        ),
        (),
        (),
        day=date(2026, 11, 10),
        base_security_id="x-0",
    )
    assert (economic.status, economic.reason_code) == ("not_assessable", "ambiguous")
    assert economic.accession == X_ACCESSION and economic.class_members == ()
    assert _locked(economic)


def test_legacy_not_assessable_without_document_information_is_multi_class() -> None:
    legacy = _ambiguous().model_copy(update={"reason_code": "missing_ratio", "reason": "alt"})
    assert legacy.accession is None and legacy.class_members == ()
    assert _locked(legacy)


# --- M2.15b2c: class information survives every duplicate/selection step ----------------------


@pytest.mark.parametrize("skipped_first", [True, False])
def test_tied_duplicate_with_class_like_skip_wins_and_locks(skipped_first) -> None:  # type: ignore[no-untyped-def]
    """B2 (review-2 M2.15b2b, seed 7 case 2004): ok {A: 1,000,000} twice on 2026-02-10 with
    day 2026-11-05, one with a skipped class-like fact. Same (day, document date): the result
    with more class information is kept, so the classless 1,004,000 on 2026-04-28 (another
    instant, only within tolerance) is locked in either order."""
    single = classes({"a:A": "1000000"}).model_copy(update={"day": date(2026, 11, 5)})
    skipped = single.model_copy(update={"class_like_skipped": ("F_X",)})
    facts = [*_base_facts(), _shares_fact("1004000", date(2026, 4, 28))]
    pair = (skipped, single) if skipped_first else (single, skipped)
    quality = evaluate(normalize(facts, AS_OF, share_counts=pair))
    assert any("share_classes" in r and "2026-04-28" in r for r in _share_reasons(quality))
    assert quality.valuation_blocked
    gegenprobe = evaluate(normalize(facts, AS_OF, share_counts=(single, single)))
    assert _share_reasons(gegenprobe) == []


def test_tied_duplicates_unite_class_members() -> None:
    """fix-1 backlog (review-1 M2.15b2c): two ok results 1,000,000 on 2026-02-10 with the same
    day, one counting only a:A, the other only a:B. Together they name two classes, so the
    classless 1,004,000 on 2026-04-28 (another instant) is locked."""
    only_a = classes({"a:A": "1000000"})
    only_b = classes({"a:B": "1000000"})
    facts = [*_base_facts(), _shares_fact("1004000", date(2026, 4, 28))]
    quality = evaluate(normalize(facts, AS_OF, share_counts=(only_a, only_b)))
    assert any("share_classes" in r and "2026-04-28" in r for r in _share_reasons(quality))
    assert quality.valuation_blocked


def test_no_count_without_document_does_not_decide_the_newest_result() -> None:
    """B3 (review-2 M2.15b2b): BRK ok (day 2026-11-06) and a no_count without document (day
    2026-11-10, no class result). The newest class result is BRK, so the classless 480,476 on
    2026-11-05 (Class A only, factor ≈ 4400) stays locked."""
    newer_brk = brk().model_copy(update={"day": date(2026, 11, 6)})
    no_count = _ambiguous().model_copy(update={"reason_code": "no_count", "reason": "keine"})
    assert no_count.accession is None and no_count.document_instant is None
    facts = [*_base_facts(), _shares_fact("480476", date(2026, 11, 5))]
    quality = evaluate(normalize(facts, AS_OF, share_counts=(newer_brk, no_count)))
    assert any(
        "share_classes" in r and "2026-10-28" in r and "2026-11-05" in r
        for r in _share_reasons(quality)
    )
    assert quality.valuation_blocked
