"""M2.15b2: economic share count per class applied as ``shares_outstanding`` (hand expectations).

companyfacts loses the class dimension (E59/F4): BRK, V and F have no current classless
``dei:EntityCommonStockSharesOutstanding``. The caller passes ``economic_share_count`` results;
normalization stays pure (no I/O) and never adds a class value to a classless total.

Hand calculations:
- BRK 2026-10-28: A 480,476 × 1500 + B 1,403,805,594 × 1 = 720,714,000 + 1,403,805,594
  = 2,124,519,594 (B equivalents, economic rights 1/1500).
- F 2026-10-26: Common 3,922,365,390 × 1 + Class B 70,852,076 × 1 = 3,993,217,466.
- Tolerance 0.5 % of the class value 1,000,000 = 5,000 (inclusive).
"""

from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from research.domain import FinancialFact, Provenance
from research.normalization import NORMALIZATION_VERSION, NormalizationConfig, normalize
from research.shares import (
    EconomicShareCount,
    ShareClassCount,
    ShareClassEquivalence,
    ShareClassMapping,
    ShareCountExtraction,
    ShareEvidence,
    economic_share_count,
    parse_share_class_counts,
)

SHARE_FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "shares"
A = "us-gaap:CommonClassAMember"
B = "us-gaap:CommonClassBMember"
CONCEPT = "dei:EntityCommonStockSharesOutstanding"
BRK_CIK = "0001067983"
BRK_ACCESSION = "0001193125-26-452412"
F_CIK = "0000037996"
F_ACCESSION = "0000037996-26-000050"
V_CIK = "0001403161"
V_ACCESSION = "0001403161-26-000077"
X_CIK = "0000123456"
X_ACCESSION = "0000123456-26-000001"
DAY = date(2026, 11, 10)
AS_OF = date(2026, 11, 10)


def fixture_text(name: str) -> str:
    return (SHARE_FIXTURES / name).read_text(encoding="ascii")


def _fact(
    concept: str,
    value: str,
    end: date,
    *,
    start: date | None = None,
    taxonomy: str = "us-gaap",
    unit: str = "USD",
    filed: date = date(2026, 2, 20),
    fiscal_year: int = 2025,
    accession: str = "0000000001-26-000001",
) -> FinancialFact:
    filed_at = datetime(filed.year, filed.month, filed.day, tzinfo=UTC)
    return FinancialFact(
        company_id="company",
        taxonomy=taxonomy,
        concept=concept,
        value=Decimal(value),
        unit=unit,
        currency="USD" if unit == "USD" else None,
        period_start=start,
        period_end=end,
        fiscal_year=fiscal_year,
        fiscal_period="FY",
        form="10-K",
        accession=accession,
        filed_at=filed_at,
        provenance=Provenance(
            snapshot_id="fixture", provider="sec", original_field=concept, retrieved_at=filed_at
        ),
    )


def _base_facts() -> list[FinancialFact]:
    return [
        _fact("Revenues", "100", date(2025, 12, 31), start=date(2025, 1, 1)),
        _fact("Assets", "500", date(2025, 12, 31)),
    ]


def _shares_fact(value: str, end: date, accession: str = "0000000001-26-000001") -> FinancialFact:
    return _fact(
        "EntityCommonStockSharesOutstanding",
        value,
        end,
        taxonomy="dei",
        unit="shares",
        filed=max(end, date(2026, 2, 20)),
        accession=accession,
    )


def _mapping(cik: str, member: str | None, security: str) -> ShareClassMapping:
    return ShareClassMapping(
        cik=cik,
        class_member=member,
        security_id=security,
        valid_from=date(2000, 1, 1),
        evidence=ShareEvidence.manual(f"Mapping {member}"),
    )


def _ratio(security: str, base: str, ratio: str) -> ShareClassEquivalence:
    return ShareClassEquivalence(
        security_id=security,
        base_security_id=base,
        ratio=Decimal(ratio),
        valid_from=date(2000, 1, 1),
        evidence=ShareEvidence.manual(f"Verhältnis {security}"),
    )


def brk() -> EconomicShareCount:
    return economic_share_count(
        parse_share_class_counts(
            fixture_text("brk_class_ab.htm"), accession=BRK_ACCESSION, cik=BRK_CIK
        ),
        (_mapping(BRK_CIK, A, "brk-a"), _mapping(BRK_CIK, B, "brk-b")),
        (_ratio("brk-a", "brk-b", "1500"),),
        day=DAY,
        base_security_id="brk-b",
    )


def ford() -> EconomicShareCount:
    return economic_share_count(
        parse_share_class_counts(
            fixture_text("f_common_class_b.htm"), accession=F_ACCESSION, cik=F_CIK
        ),
        (
            _mapping(F_CIK, "us-gaap:CommonStockMember", "f"),
            _mapping(F_CIK, B, "f-b"),
        ),
        (_ratio("f-b", "f", "1"),),
        day=DAY,
        base_security_id="f",
    )


def visa() -> EconomicShareCount:
    """Conversion rates of B-1/B-2/B-3/C appear only as text, no evidenced ratio → blocked."""
    members = (
        A,
        "v:CommonClassB1Member",
        "v:CommonClassB2Member",
        "v:CommonClassB3Member",
        "us-gaap:CommonClassCMember",
    )
    return economic_share_count(
        parse_share_class_counts(
            fixture_text("v_five_classes.htm"), accession=V_ACCESSION, cik=V_CIK
        ),
        tuple(_mapping(V_CIK, m, f"v-{i}") for i, m in enumerate(members)),
        (),
        day=DAY,
        base_security_id="v-0",
    )


def classes(values: dict[str | None, str], instant: date = date(2026, 2, 10)) -> EconomicShareCount:
    """Hand-built extraction; all classes economically equal (ratio 1, evidenced manually)."""
    counts = tuple(
        ShareClassCount(
            concept=CONCEPT,
            class_member=member,
            instant=instant,
            value=Decimal(value),
            fact_id=f"F{i}",
            context_id=f"C{i}",
            hidden=False,
            raw_text=value,
            format=None,
            scale=0,
            decimals="INF",
        )
        for i, (member, value) in enumerate(values.items())
    )
    members = tuple(values)
    extraction = ShareCountExtraction(
        accession=X_ACCESSION,
        cik=X_CIK,
        counts=counts,
        skipped=(),
        conflicts=(),
        class_members=tuple(m for m in members if m is not None),
    )
    securities = {m: f"x-{i}" for i, m in enumerate(members)}
    return economic_share_count(
        extraction,
        tuple(_mapping(X_CIK, m, s) for m, s in securities.items()),
        tuple(_ratio(s, "x-0", "1") for s in list(securities.values())[1:]),
        day=DAY,
        base_security_id="x-0",
    )


def shares(result):  # type: ignore[no-untyped-def]
    return next(m for m in result.metrics if m.metric == "shares_outstanding")


def at(result, day: date):  # type: ignore[no-untyped-def]
    found = [v for v in shares(result).values if v.period.end == day and v.period.kind == "instant"]
    assert len(found) == 1
    return found[0]


def test_version_is_1_1_0() -> None:
    assert NORMALIZATION_VERSION == "1.1.0"
    assert normalize((), AS_OF).normalization_version == "1.1.0"


def test_tolerance_default_half_percent_and_configurable() -> None:
    assert NormalizationConfig().share_class_tolerance == Decimal("0.005")
    assert NormalizationConfig(share_class_tolerance=Decimal("0.01")).share_class_tolerance == (
        Decimal("0.01")
    )
    with pytest.raises(ValueError):
        NormalizationConfig(share_class_tolerance=Decimal("-0.1"))


def test_brk_class_value_applied_with_method_and_provenance() -> None:
    old = _shares_fact("1103764", date(2010, 2, 18))
    result = normalize([*_base_facts(), old], AS_OF, share_counts=(brk(),))
    value = at(result, date(2026, 10, 28))
    assert value.value == Decimal("2124519594")
    assert isinstance(value.value, Decimal)
    assert value.status == "derived"
    assert value.method == "economic_share_classes"
    assert value.unit == "shares"
    assert value.inputs == ()
    assert value.selected_tags == (CONCEPT,)
    assert value.formula is not None and "480476 × 1500" in value.formula
    assert value.share_classes is not None
    assert value.share_classes.accession == BRK_ACCESSION
    assert [i.fact_id for i in value.share_classes.inputs] == ["F_A", "F_B"]
    assert value.share_classes.version == "1.2.0"
    assert shares(result).ttm.value == Decimal("2124519594")
    # The old one-class companyfacts value stays visible and untouched.
    assert at(result, date(2010, 2, 18)).value == Decimal("1103764")
    [check] = result.share_class_checks
    assert check.outcome == "applied"
    assert check.reported is None


def test_ford_class_b_summed_with_evidenced_ratio_one() -> None:
    result = normalize(_base_facts(), AS_OF, share_counts=(ford(),))
    assert at(result, date(2026, 10, 26)).value == Decimal("3993217466")
    assert result.share_class_checks[0].outcome == "applied"


def test_visa_without_evidenced_rates_changes_nothing_and_explains() -> None:
    plain = normalize(_base_facts(), AS_OF)
    result = normalize(_base_facts(), AS_OF, share_counts=(visa(),))
    assert shares(result) == shares(plain)
    [check] = result.share_class_checks
    assert check.outcome == "not_assessable"
    assert "missing_ratio" in check.reason
    assert check.economic.reason_code == "missing_ratio"


def test_single_class_company_unchanged() -> None:
    facts = [*_base_facts(), _shares_fact("1000000", date(2026, 2, 10))]
    plain = normalize(facts, AS_OF)
    assert plain.share_class_checks == ()
    result = normalize(facts, AS_OF, share_counts=(classes({None: "1000000"}),))
    assert shares(result) == shares(plain)
    [check] = result.share_class_checks
    assert check.outcome == "reported_within_tolerance"
    assert check.deviation == Decimal(0)
    value = at(result, date(2026, 2, 10))
    assert value.status == "reported" and value.value == Decimal("1000000")


@pytest.mark.parametrize("reported", ["1005000", "995000", "1004999"])
def test_within_tolerance_keeps_reported_total_and_never_adds(reported: str) -> None:
    facts = [*_base_facts(), _shares_fact(reported, date(2026, 2, 10))]
    economic = classes({A: "600000", B: "400000"})
    result = normalize(facts, AS_OF, share_counts=(economic,))
    value = at(result, date(2026, 2, 10))
    assert value.value == Decimal(reported)
    assert value.status == "reported"
    check = result.share_class_checks[0]
    assert check.outcome == "reported_within_tolerance"
    assert check.tolerance == Decimal("0.005")


def test_beyond_tolerance_not_single_class_blocks_and_keeps_reported() -> None:
    facts = [*_base_facts(), _shares_fact("1005001", date(2026, 2, 10))]
    result = normalize(facts, AS_OF, share_counts=(classes({A: "600000", B: "400000"}),))
    assert at(result, date(2026, 2, 10)).value == Decimal("1005001")
    check = result.share_class_checks[0]
    assert check.outcome == "blocked_mismatch"
    assert check.reported is not None and check.reported.value == Decimal("1005001")
    # |1005001 − 1000000| / 1000000 = 0.005001
    assert check.deviation == Decimal("0.005001")


def test_configured_tolerance_accepts_larger_difference() -> None:
    facts = [*_base_facts(), _shares_fact("1005001", date(2026, 2, 10))]
    result = normalize(
        facts,
        AS_OF,
        config=NormalizationConfig(share_class_tolerance=Decimal("0.01")),
        share_counts=(classes({A: "600000", B: "400000"}),),
    )
    assert result.share_class_checks[0].outcome == "reported_within_tolerance"


def test_reported_value_equal_to_one_class_is_replaced_by_class_value() -> None:
    facts = [*_base_facts(), _shares_fact("600000", date(2026, 2, 10), X_ACCESSION)]
    result = normalize(facts, AS_OF, share_counts=(classes({A: "600000", B: "400000"}),))
    value = at(result, date(2026, 2, 10))
    assert value.value == Decimal("1000000")
    assert value.method == "economic_share_classes"
    check = result.share_class_checks[0]
    assert check.outcome == "applied_single_class_reported"
    assert check.reported is not None and check.reported.value == Decimal("600000")
    # |600000 − 1000000| / 1000000 = 0.4
    assert check.deviation == Decimal("0.4")


def test_reported_value_equal_to_two_equal_classes_is_not_identifiable() -> None:
    # Same filing (B2, M2.15b2b): only the ambiguity of the class match may block.
    facts = [*_base_facts(), _shares_fact("500000", date(2026, 2, 10), X_ACCESSION)]
    result = normalize(facts, AS_OF, share_counts=(classes({A: "500000", B: "500000"}),))
    assert at(result, date(2026, 2, 10)).value == Decimal("500000")
    assert result.share_class_checks[0].outcome == "blocked_mismatch"


def test_conflicting_class_values_for_same_instant_are_not_applied() -> None:
    result = normalize(
        _base_facts(),
        AS_OF,
        share_counts=(classes({A: "600000", B: "400000"}), classes({A: "600000", B: "400001"})),
    )
    assert all(v.value is None for v in shares(result).values if v.period.end == date(2026, 2, 10))
    assert [c.outcome for c in result.share_class_checks] == ["conflict", "conflict"]


def test_identical_class_values_are_applied_once() -> None:
    economic = classes({A: "600000", B: "400000"})
    result = normalize(_base_facts(), AS_OF, share_counts=(economic, economic))
    assert at(result, date(2026, 2, 10)).value == Decimal("1000000")


def test_class_value_after_as_of_is_rejected() -> None:
    with pytest.raises(ValueError, match="as-of"):
        normalize(_base_facts(), date(2026, 10, 1), share_counts=(brk(),))


def test_class_based_value_contract_requires_ok_economic_count() -> None:
    from research.normalization import NormalizedValue, Period

    ok = brk()
    base = dict(
        metric="shares_outstanding",
        period=Period(kind="instant", end=date(2026, 10, 28)),
        unit="shares",
        status="derived",
        method="economic_share_classes",
        value=Decimal("2124519594"),
        formula=ok.formula,
        selected_tags=(CONCEPT,),
    )
    assert NormalizedValue(**base, share_classes=ok).value == Decimal("2124519594")
    with pytest.raises(ValueError):
        NormalizedValue(**base)  # method without economic count
    with pytest.raises(ValueError):
        NormalizedValue(**{**base, "value": None}, share_classes=visa())
    with pytest.raises(ValueError):
        NormalizedValue(**{**base, "value": Decimal("1")}, share_classes=ok)


def test_single_class_replacement_requires_same_filing() -> None:
    """B3 (fix-1): equal to one class count but from another filing → not identifiable."""
    facts = [*_base_facts(), _shares_fact("600000", date(2026, 2, 10))]
    result = normalize(facts, AS_OF, share_counts=(classes({A: "600000", B: "400000"}),))
    assert at(result, date(2026, 2, 10)).value == Decimal("600000")
    assert result.share_class_checks[0].outcome == "blocked_mismatch"


def test_brk_reported_class_a_count_replaced_by_b_equivalents() -> None:
    """B2 (fix-1): companyfacts holds only the A count 480,476 (ratio 1500, not the product
    720,714,000) from the same filing → replaced by 2,124,519,594."""
    facts = [*_base_facts(), _shares_fact("480476", date(2026, 10, 28), BRK_ACCESSION)]
    result = normalize(facts, AS_OF, share_counts=(brk(),))
    assert at(result, date(2026, 10, 28)).value == Decimal("2124519594")
    assert result.share_class_checks[0].outcome == "applied_single_class_reported"


def test_empty_slot_at_class_instant_is_not_a_reported_value() -> None:
    """B2 (fix-1): another metric creates the instant period; the empty shares slot is no
    classless value and the class value is applied."""
    facts = [*_base_facts(), _fact("Assets", "510", date(2026, 2, 10))]
    result = normalize(facts, AS_OF, share_counts=(classes({A: "600000", B: "400000"}),))
    assert at(result, date(2026, 2, 10)).value == Decimal("1000000")
    [check] = result.share_class_checks
    assert check.outcome == "applied" and check.reported is None


# --- M2.15b2b: B2 test gaps -----------------------------------------------------------------


def test_single_class_with_ratio_is_never_a_single_class_replacement() -> None:
    """One class (no dimension) x-a = 10 x-b: economic 1000 × 10 = 10,000. The classless
    1000 of the same filing equals the only input count, but replacement needs several
    classes → blocked_mismatch, value kept."""
    extraction = ShareCountExtraction(
        accession=X_ACCESSION,
        cik=X_CIK,
        counts=(
            ShareClassCount(
                concept=CONCEPT,
                class_member=None,
                instant=date(2026, 2, 10),
                value=Decimal("1000"),
                fact_id="F0",
                context_id="C0",
                hidden=False,
                raw_text="1000",
                format=None,
                scale=0,
                decimals="INF",
            ),
        ),
        skipped=(),
        conflicts=(),
        class_members=(),
    )
    economic = economic_share_count(
        extraction,
        (_mapping(X_CIK, None, "x-a"),),
        (_ratio("x-a", "x-b", "10"),),
        day=DAY,
        base_security_id="x-b",
    )
    assert economic.value == Decimal("10000")
    facts = [*_base_facts(), _shares_fact("1000", date(2026, 2, 10), X_ACCESSION)]
    result = normalize(facts, AS_OF, share_counts=(economic,))
    assert at(result, date(2026, 2, 10)).value == Decimal("1000")
    assert result.share_class_checks[0].outcome == "blocked_mismatch"


def test_class_based_value_contract_requires_accession_and_instant() -> None:
    from research.normalization import NormalizedValue, Period

    ok = brk()
    base = dict(
        metric="shares_outstanding",
        period=Period(kind="instant", end=date(2026, 10, 28)),
        unit="shares",
        status="derived",
        method="economic_share_classes",
        value=Decimal("2124519594"),
        formula=ok.formula,
        selected_tags=(CONCEPT,),
    )
    with pytest.raises(ValueError):
        NormalizedValue(**base, share_classes=ok.model_copy(update={"accession": None}))
    with pytest.raises(ValueError):
        NormalizedValue(
            **{**base, "period": Period(kind="instant", end=date(2026, 10, 27))},
            share_classes=ok,
        )
