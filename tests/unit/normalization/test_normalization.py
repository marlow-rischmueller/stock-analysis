"""Independent arithmetic: YTD 10/25/45/70 -> quarters 10/15/20/25."""

from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal, localcontext

import pytest
from pydantic import ValidationError

from research.normalization import (
    NORMALIZATION_VERSION,
    NormalizationConfig,
    PeriodWindows,
    classify_period,
    load_mapping,
    normalize,
)

AS_OF = datetime(2025, 12, 31, tzinfo=UTC)


def metric(result, name):
    return next(item for item in result.metrics if item.metric == name)


def annual(result, name, year=2024):
    return next(
        v
        for v in metric(result, name).values
        if v.period.kind == "FY" and v.period.fiscal_year == year
    )


def quarters(result, name, year=2024):
    return sorted(
        (
            v
            for v in metric(result, name).values
            if v.period.kind == "Q" and v.period.fiscal_year == year
        ),
        key=lambda v: v.period.quarter,
    )


def test_mapping_catalog_and_frozen_models(load_facts):
    mapping = load_mapping()
    required = {
        "revenue",
        "cost_of_revenue",
        "gross_profit",
        "operating_income",
        "pretax_income",
        "income_tax",
        "net_income",
        "eps_basic",
        "eps_diluted",
        "weighted_shares_diluted",
        "shares_outstanding",
        "assets",
        "current_assets",
        "liabilities",
        "current_liabilities",
        "equity",
        "equity_including_noncontrolling",
        "cash",
        "long_term_debt",
        "cfo",
        "capex",
        "depreciation_amortization",
        "sbc",
        "dividends_paid",
        "buybacks",
        "interest_expense",
        "research_development",
        "goodwill",
    }
    assert required <= {m.metric for m in mapping.metrics}
    assert mapping.version == "1.1.0"
    assert NORMALIZATION_VERSION == "1.1.1"
    result = normalize(load_facts(), AS_OF)
    assert result.as_of == AS_OF
    assert result.normalization_version == NORMALIZATION_VERSION
    assert result.model_validate_json(result.model_dump_json()) == result
    with pytest.raises(ValidationError):
        result.as_of = AS_OF
    with pytest.raises(ValidationError):
        PeriodWindows(unknown=1)
    with pytest.raises(ValidationError):
        PeriodWindows(q_max=170)
    with pytest.raises(ValidationError):
        NormalizationConfig(unknown=True)


def test_period_tag_selection_and_as_of_restatement(load_facts):
    facts = load_facts()
    old = normalize(facts, AS_OF)
    assert annual(old, "revenue", 2023).value == Decimal(90)
    assert annual(old, "revenue", 2023).selected_tags == ("us-gaap:SalesRevenueNet",)
    original = annual(old, "revenue")
    assert original.value == Decimal(100)
    assert original.inputs[0].filed_at.year == 2025
    revised = annual(normalize(facts, date(2026, 2, 1)), "revenue")
    assert revised.value == Decimal(110)
    assert revised.inputs[0].accession == "0000000001-26-000001"
    assert normalize(facts, AS_OF) == old
    assert facts == load_facts()


def test_normalize_selects_revenue_correction_at_its_retrieval_boundary(load_facts):
    (original,) = [
        fact
        for fact in load_facts()
        if fact.concept == "RevenueFromContractWithCustomerExcludingAssessedTax"
        and fact.period_end == date(2024, 12, 31)
        and fact.value == 100
    ]
    observed = AS_OF + timedelta(microseconds=19)
    correction = original.model_copy(
        update={
            "value": Decimal(110),
            "provenance": original.provenance.model_copy(
                update={"retrieved_at": observed, "snapshot_id": "late-revenue"}
            ),
        }
    )
    for delta, expected, source in [
        (-1, 100, original),
        (0, 110, correction),
        (1, 110, correction),
    ]:
        cutoff = (observed + timedelta(microseconds=delta)).astimezone(
            timezone(timedelta(hours=5, minutes=30))
        )
        revenue = annual(normalize((original, correction), cutoff), "revenue")
        assert revenue.value == expected
        assert revenue.inputs == (source,)


def test_ytd_quarters_ttm_and_provenance(load_facts):
    result = normalize(load_facts(), AS_OF)
    qs = quarters(result, "cfo")
    assert [v.value for v in qs] == [Decimal(10), Decimal(15), Decimal(20), Decimal(25)]
    assert [v.status for v in qs] == ["reported", "derived", "derived", "derived"]
    assert [v.method for v in qs] == ["reported", "derived", "derived", "derived"]
    assert qs[1].formula == "H1 - Q1"
    assert qs[2].formula == "9M - H1"
    assert qs[3].formula == "FY - 9M"
    assert qs[1].period.start == date(2024, 4, 1)
    assert {f.value for f in qs[3].inputs} == {Decimal(70), Decimal(45)}
    assert all(f.accession and f.filed_at and f.concept for f in qs[3].inputs)
    assert metric(result, "cfo").ttm.value == Decimal(70)
    assert metric(result, "cfo").ttm.formula == "Q1 + Q2 + Q3 + Q4"


def test_53_week_year_and_comparative_filing_metadata(load_facts):
    result = normalize(load_facts("retail53.json"), AS_OF)
    assert annual(result, "revenue").value == Decimal(100)
    qs = quarters(result, "revenue")
    assert [v.value for v in qs] == [Decimal(10), Decimal(20), Decimal(30), Decimal(40)]
    assert qs[3].period.start == date(2023, 10, 29)
    assert qs[3].period.end == date(2024, 2, 3)
    assert metric(result, "revenue").ttm.value == Decimal(100)


def test_formula_fallbacks_and_signs(load_facts):
    result = normalize(load_facts(), AS_OF)
    assert annual(result, "gross_profit").value == Decimal(35)
    assert annual(result, "gross_profit").formula == "revenue - cost_of_revenue"
    liabilities = metric(result, "liabilities").ttm
    assert liabilities.value == Decimal(125)
    assert liabilities.formula == "liabilities_and_equity - equity_including_noncontrolling"
    assert {f.value for f in liabilities.inputs} == {Decimal(200), Decimal(75)}
    assert metric(result, "equity").ttm.value == Decimal(70)
    assert metric(result, "equity_including_noncontrolling").ttm.value == Decimal(75)
    assert annual(result, "capex").value == Decimal(-8)
    assert annual(result, "net_income").value == Decimal(-5)
    disabled = normalize(
        load_facts(),
        AS_OF,
        config=NormalizationConfig(derive_liabilities=False, derive_gross_profit=False),
    )
    assert metric(disabled, "liabilities").status == "not_reported"
    assert annual(disabled, "gross_profit").value is None


@pytest.mark.parametrize("sic", [6020, 6029, 6035, 6036, 6798, 6311, 6331, 6399])
def test_sector_missing_is_not_applicable(load_facts, sic):
    result = normalize(load_facts(), AS_OF, sic=sic)
    for name in ("operating_income", "current_assets", "current_liabilities"):
        assert metric(result, name).status == "not_applicable"
        assert metric(result, name).ttm.value is None
    # Existing reports remain usable; absence is never estimated for these sectors.
    assert annual(result, "capex").status == "reported"
    assert annual(result, "gross_profit").status == "not_applicable"


@pytest.mark.parametrize("sic", [6019, 6030, 6034, 6037, 6310, 6400, None])
def test_sector_boundaries(load_facts, sic):
    assert (
        metric(normalize(load_facts(), AS_OF, sic=sic), "operating_income").status == "not_reported"
    )


def test_class_only_eps_and_non_additive_types(load_facts):
    result = normalize(load_facts(), AS_OF)
    assert annual(result, "eps_basic").status == "not_reported"
    template = next(
        f for f in load_facts() if f.concept == "NetCashProvidedByUsedInOperatingActivities"
    )
    eps = [
        f.model_copy(update={"concept": "EarningsPerShareDiluted", "unit": "USD/shares"})
        for f in load_facts()
        if f.concept == template.concept
    ]
    shares = [
        f.model_copy(
            update={
                "concept": "WeightedAverageNumberOfDilutedSharesOutstanding",
                "unit": "shares",
                "currency": None,
            }
        )
        for f in eps
    ]
    result = normalize((*load_facts(), *eps, *shares), AS_OF)
    for name in ("eps_diluted", "weighted_shares_diluted"):
        assert [v.value for v in quarters(result, name)] == [Decimal(10), None, None, None]
        assert metric(result, name).ttm.value is None


def test_unit_conflicts_and_tag_family_do_not_derive(load_facts):
    facts = load_facts()
    cfo = [f for f in facts if f.concept == "NetCashProvidedByUsedInOperatingActivities"]
    bad = [
        f.model_copy(update={"unit": "EUR", "currency": "EUR"})
        if f.period_end == date(2024, 6, 30)
        else f
        for f in cfo
    ]
    result = normalize(bad, AS_OF)
    assert quarters(result, "cfo")[1].value is None
    assert quarters(result, "cfo")[1].reason == "unit_conflict"
    assert metric(result, "cfo").ttm.value is None
    switched = [
        f.model_copy(update={"concept": "SalesRevenueNet" if i % 2 else "Revenues"})
        for i, f in enumerate(cfo)
    ]
    assert all(v.value is None for v in quarters(normalize(switched, AS_OF), "revenue")[1:])


def test_direct_quarters_preferred_and_q4_from_sum(load_facts):
    facts = load_facts()
    source = next(f for f in facts if f.concept == "NetCashProvidedByUsedInOperatingActivities")
    direct = [
        source.model_copy(
            update={
                "period_start": start,
                "period_end": end,
                "value": Decimal(value),
                "form": "10-K" if end.month == 12 else "10-Q",
            }
        )
        for start, end, value in [
            (date(2024, 1, 1), date(2024, 3, 31), 10),
            (date(2024, 4, 1), date(2024, 6, 30), 15),
            (date(2024, 7, 1), date(2024, 9, 30), 20),
            (date(2024, 1, 1), date(2024, 12, 31), 70),
        ]
    ]
    qs = quarters(normalize(direct, AS_OF), "cfo")
    assert [v.value for v in qs] == [Decimal(10), Decimal(15), Decimal(20), Decimal(25)]
    assert qs[-1].formula == "FY - (Q1 + Q2 + Q3)"
    # One missing day must block arithmetic.
    direct[1] = direct[1].model_copy(update={"period_start": date(2024, 4, 2)})
    gap = normalize(direct, AS_OF)
    assert quarters(gap, "cfo")[-1].value is None
    assert metric(gap, "cfo").ttm.value is None


def test_decimal_arithmetic_does_not_depend_on_callers_context(load_facts):
    with localcontext() as context:
        context.prec = 2
        result = normalize(load_facts(), AS_OF)
    assert metric(result, "liabilities").ttm.value == Decimal(125)


def test_no_fy_anchor_no_invented_fiscal_year(load_facts):
    facts = [f for f in load_facts() if f.form == "10-Q"]
    result = normalize(facts, AS_OF)
    cfo = metric(result, "cfo")
    assert all(v.period.fiscal_year is None for v in cfo.values)
    assert cfo.ttm.value is None
    assert cfo.ttm.reason == "fiscal_calendar_unknown"


@pytest.mark.parametrize(
    "start,end,expected",
    [
        ("2024-01-01", "2024-03-31", "Q"),
        ("2024-01-01", "2024-06-30", "H1"),
        ("2024-01-01", "2024-09-30", "9M"),
        ("2024-01-01", "2024-12-31", "FY"),
        ("2023-01-29", "2024-02-03", "FY"),
        (None, "2024-12-31", "instant"),
        ("2024-01-01", "2024-01-20", None),
    ],
)
def test_period_windows(start, end, expected):
    assert (
        classify_period(date.fromisoformat(start) if start else None, date.fromisoformat(end))
        == expected
    )


def test_configurable_windows_and_naive_cutoff(load_facts):
    assert classify_period(date(2024, 1, 1), date(2024, 3, 31), PeriodWindows(q_min=92)) is None
    with pytest.raises(ValueError):
        normalize(load_facts(), datetime(2025, 1, 1))


def test_priority_is_per_exact_period_and_reported_overrides_fallback(load_facts):
    facts = load_facts()
    original = next(
        f for f in facts if f.concept.startswith("RevenueFromContract") and f.filed_at.year == 2025
    )
    low_priority = original.model_copy(update={"concept": "Revenues", "value": Decimal(999)})
    gross = original.model_copy(update={"concept": "GrossProfit", "value": Decimal(40)})
    result = normalize((*facts, low_priority, gross), AS_OF)
    assert annual(result, "revenue").value == Decimal(100)
    assert annual(result, "gross_profit").value == Decimal(40)
    assert annual(result, "gross_profit").status == "reported"


def test_latest_instant_not_summed_and_no_inclusive_equity_substitute(load_facts):
    facts = load_facts()
    equity = next(f for f in facts if f.concept == "StockholdersEquity")
    newer = equity.model_copy(update={"period_end": date(2025, 3, 31), "value": Decimal(80)})
    result = normalize((*facts, newer), AS_OF)
    assert metric(result, "equity").ttm.value == Decimal(80)
    assert metric(result, "equity").ttm.period.kind == "instant"
    without_inclusive = [
        f for f in facts if not f.concept.startswith("StockholdersEquityIncluding")
    ]
    # A reported historical minority tag forbids assuming inclusive equity equals equity.
    minority = equity.model_copy(
        update={
            "concept": "MinorityInterest",
            "period_end": date(2023, 12, 31),
            "value": Decimal(3),
        }
    )
    assert metric(normalize((*without_inclusive, minority), AS_OF), "liabilities").ttm.value is None


def test_rolling_ttm_does_not_return_stale_chain(load_facts):
    facts = load_facts()
    q1 = next(f for f in facts if f.concept == "NetCashProvidedByUsedInOperatingActivities")
    newer = q1.model_copy(
        update={
            "period_start": date(2025, 1, 1),
            "period_end": date(2025, 3, 31),
            "value": Decimal(30),
        }
    )
    result = normalize((*facts, newer), AS_OF)
    assert metric(result, "cfo").ttm.value == Decimal(90)
    assert metric(result, "cfo").ttm.period.start == date(2024, 4, 1)
    # Another metric establishes that Q1 2025 is visible, but CFO Q1 is absent.
    newer = newer.model_copy(update={"concept": "Revenues"})
    result = normalize((*facts, newer), AS_OF)
    assert metric(result, "cfo").ttm.value is None


def test_weekly_fiscal_projection_starts_after_observed_year(load_facts):
    facts = load_facts("retail53.json")
    q1 = facts[0].model_copy(
        update={
            "period_start": date(2024, 2, 4),
            "period_end": date(2024, 5, 4),
            "value": Decimal(15),
        }
    )
    qs = quarters(normalize((*facts, q1), AS_OF), "revenue", year=2025)
    assert len(qs) == 1
    assert qs[0].value == Decimal(15)
    assert qs[0].period.quarter == 1


def test_ytd_derivation_in_projected_53_week_calendar(load_facts):
    facts = load_facts("retail53.json")
    q1 = facts[0].model_copy(
        update={
            "period_start": date(2024, 2, 4),
            "period_end": date(2024, 5, 4),
            "value": Decimal(15),
        }
    )
    h1 = q1.model_copy(update={"period_end": date(2024, 8, 3), "value": Decimal(40)})
    qs = quarters(normalize((*facts, q1, h1), AS_OF), "revenue", year=2025)
    assert [v.value for v in qs] == [Decimal(15), Decimal(25)]
    assert qs[1].period.start == date(2024, 5, 5)


def test_same_day_accession_ties_follow_domain_rule(load_facts):
    facts = load_facts()
    base = next(f for f in facts if f.concept == "SalesRevenueNet")
    later_accession = base.model_copy(
        update={"accession": "0000000001-25-000099", "value": Decimal(95)}
    )
    tied = later_accession.model_copy(update={"value": Decimal(96)})
    assert annual(
        normalize((*facts, later_accession, tied), AS_OF), "revenue", 2023
    ).value == Decimal(96)
    assert annual(
        normalize((*facts, tied, later_accession), AS_OF), "revenue", 2023
    ).value == Decimal(95)


def test_no_future_calendar_leak_and_single_company(load_facts):
    facts = load_facts()
    early = normalize(facts, date(2024, 12, 31))
    assert all(not v.inputs for m in early.metrics for v in m.values)
    assert all(v.period.fiscal_year is None for m in early.metrics for v in m.values)
    with pytest.raises(ValueError):
        normalize((*facts, facts[0].model_copy(update={"company_id": "other"})), AS_OF)


def test_configurable_sector_profile(load_facts):
    from research.normalization import SectorProfile

    custom = NormalizationConfig(
        sector_profiles=(
            SectorProfile(
                name="custom", sic_ranges=((1234, 1234),), not_applicable=("interest_expense",)
            ),
        )
    )
    result = normalize(load_facts(), AS_OF, sic=1234, config=custom)
    assert result.sector_profile == "custom"
    assert metric(result, "interest_expense").status == "not_applicable"
    assert annual(result, "gross_profit").value == Decimal(35)


def test_large_decimals_are_exact(load_facts):
    facts = load_facts()
    left = next(f for f in facts if f.concept == "LiabilitiesAndStockholdersEquity")
    right = next(f for f in facts if f.concept.startswith("StockholdersEquityIncluding"))
    result = normalize(
        (
            left.model_copy(update={"value": Decimal("123456789012345678901234567890.125")}),
            right.model_copy(update={"value": Decimal("0.124")}),
        ),
        AS_OF,
    )
    assert metric(result, "liabilities").ttm.value == Decimal("123456789012345678901234567890.001")


def test_bank_fixture_has_na_missing_and_currency_conflicts(load_facts):
    result = normalize(load_facts("bank_units.json"), AS_OF, sic=6020)
    assert annual(result, "capex").status == "not_applicable"
    assert annual(result, "revenue").reason == "unit_conflict"
    assert annual(result, "eps_basic").status == "not_reported"
    # A newer incompatible unit must not silently return an older USD balance.
    assert metric(result, "assets").ttm.value is None
    assert metric(result, "assets").ttm.reason == "unit_conflict"


def test_ttm_eps_uses_only_four_reported_discrete_quarters(load_facts):
    facts = load_facts()
    template = next(f for f in facts if f.concept == "NetCashProvidedByUsedInOperatingActivities")
    eps = [
        template.model_copy(
            update={
                "concept": "EarningsPerShareBasic",
                "unit": "USD/shares",
                "period_start": start,
                "period_end": end,
                "value": Decimal(value),
            }
        )
        for start, end, value in [
            (date(2024, 1, 1), date(2024, 3, 31), "0.1"),
            (date(2024, 4, 1), date(2024, 6, 30), "0.2"),
            (date(2024, 7, 1), date(2024, 9, 30), "0.3"),
            (date(2024, 10, 1), date(2024, 12, 31), "0.4"),
        ]
    ]
    result = normalize((*facts, *eps), AS_OF)
    assert metric(result, "eps_basic").ttm.value == Decimal("1.0")
    assert len(metric(result, "eps_basic").ttm.inputs) == 4


def test_gross_profit_fallback_uses_derived_revenue_quarters(load_facts):
    template = next(
        f for f in load_facts() if f.concept == "NetCashProvidedByUsedInOperatingActivities"
    )
    revenue = [
        f.model_copy(update={"concept": "Revenues"})
        for f in load_facts()
        if f.concept == template.concept
    ]
    cost = [
        template.model_copy(
            update={
                "concept": "CostOfRevenue",
                "period_start": start,
                "period_end": end,
                "value": Decimal(value),
                "form": form,
            }
        )
        for start, end, value, form in [
            (date(2024, 1, 1), date(2024, 3, 31), 4, "10-Q"),
            (date(2024, 4, 1), date(2024, 6, 30), 5, "10-Q"),
            (date(2024, 7, 1), date(2024, 9, 30), 6, "10-Q"),
            (date(2024, 1, 1), date(2024, 12, 31), 22, "10-K"),
        ]
    ]
    result = normalize((*revenue, *cost), AS_OF)
    assert [v.value for v in quarters(result, "gross_profit")] == [
        Decimal(6),
        Decimal(10),
        Decimal(14),
        Decimal(18),
    ]
    assert metric(result, "gross_profit").ttm.value == Decimal(48)
    assert quarters(result, "gross_profit")[1].formula == "revenue - cost_of_revenue"


def test_currency_metadata_conflict_is_a_unit_gap(load_facts):
    fact = next(f for f in load_facts() if f.concept == "StockholdersEquity")
    invalid = fact.model_copy(update={"currency": "EUR"})
    result = normalize((invalid,), AS_OF)
    assert metric(result, "equity").values[0].reason == "unit_conflict"
