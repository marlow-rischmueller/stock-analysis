"""Hand expectations for review-1: distinct fiscal years and safe quarter chains."""

from datetime import date
from decimal import Decimal

import pytest

from research.normalization import NormalizationConfig, normalize


def revenue(result):
    return next(m for m in result.metrics if m.metric == "revenue")


def test_week_year_rollover_has_distinct_years_and_ttm_140(load_facts):
    result = revenue(normalize(load_facts("week_year_rollover.json"), date(2023, 12, 31)))
    annual = [v for v in result.values if v.period.kind == "FY"]
    assert [(v.period.fiscal_year, v.value) for v in annual] == [
        (2021, Decimal(100)),
        (2022, Decimal(140)),
    ]
    quarters = [v for v in result.values if v.period.kind == "Q" and v.period.fiscal_year == 2022]
    assert [v.value for v in quarters] == [Decimal(20), Decimal(30), Decimal(40), Decimal(50)]
    assert result.ttm.value == Decimal(140)


@pytest.mark.parametrize(
    "fixture,config",
    [
        ("fiscal_year_collision.json", NormalizationConfig()),
        ("week_year_rollover.json", {"fiscal_year_january_cutoff_day": 0}),
    ],
)
def test_colliding_years_are_explicit_gaps(load_facts, fixture, config):
    if isinstance(config, dict):
        config = NormalizationConfig(**config)
    result = revenue(normalize(load_facts(fixture), date(2023, 12, 31), config=config))
    annual = [v for v in result.values if v.period.kind == "FY"]
    assert len(annual) == 2
    assert all(v.value is None and v.reason == "ambiguous_fiscal_year" for v in annual)
    assert all(
        v.period.fiscal_year is None and v.period.calendar_issue == "ambiguous_fiscal_year"
        for v in annual
    )
    assert result.ttm.value is None
    assert result.ttm.reason == "ambiguous_fiscal_year"


def test_retail_53_week_year_remains_end_year(load_facts):
    result = revenue(normalize(load_facts("retail53.json"), date(2025, 1, 1)))
    annual = next(v for v in result.values if v.period.kind == "FY")
    assert annual.period.end == date(2024, 2, 3)
    assert annual.period.fiscal_year == 2024
    assert result.ttm.value == Decimal(100)


@pytest.mark.parametrize("as_of", [date(2022, 12, 31), date(2023, 12, 31)])
def test_stub_year_quarters_have_no_invented_numbers(load_facts, as_of):
    result = revenue(normalize(load_facts("fiscal_year_change.json"), as_of))
    stub = [
        v
        for v in result.values
        if v.period.kind == "Q"
        and v.period.start is not None
        and date(2022, 1, 1) <= v.period.start <= date(2022, 6, 30)
    ]
    assert len(stub) == 2
    assert [v.value for v in stub] == [Decimal(10), Decimal(20)]
    assert all(
        v.period.quarter is None and v.period.calendar_issue == "fiscal_year_change" for v in stub
    )
    assert not any(
        v.period.quarter == 4 and v.period.end == date(2022, 6, 30) for v in result.values
    )
    assert result.ttm.value is None
    if as_of.year == 2022:
        assert result.ttm.reason == "fiscal_year_change"


def test_ttm_search_ignores_extra_discrete_period_variants(load_facts):
    facts = load_facts("retail53.json")
    template = facts[0]
    direct = [
        template.model_copy(
            update={
                "period_start": start,
                "period_end": end,
                "value": Decimal(value),
            }
        )
        for start, end, value in [
            (date(2023, 1, 29), date(2023, 4, 29), 10),
            (date(2023, 4, 30), date(2023, 7, 29), 20),
            (date(2023, 7, 30), date(2023, 10, 28), 30),
            (date(2023, 10, 29), date(2024, 2, 3), 40),
            # Another Q3 shape ends later; it does not connect to Q2 or Q4.
            (date(2023, 8, 1), date(2023, 10, 30), 999),
        ]
    ]
    result = revenue(normalize((*facts, *direct), date(2025, 1, 1)))
    assert result.ttm.value == Decimal(100)
    assert {f.value for f in result.ttm.inputs} == {
        Decimal(10),
        Decimal(20),
        Decimal(30),
        Decimal(40),
    }


def test_ttm_finds_latest_valid_end_within_the_current_quarter(load_facts):
    facts = load_facts()
    template = next(f for f in facts if f.concept == "NetCashProvidedByUsedInOperatingActivities")
    q1 = template.model_copy(
        update={
            "period_start": date(2025, 1, 1),
            "period_end": date(2025, 3, 31),
            "value": Decimal(30),
        }
    )
    extra = q1.model_copy(
        update={
            "period_start": date(2025, 1, 3),
            "period_end": date(2025, 4, 1),
            "value": Decimal(999),
        }
    )
    result = normalize((*facts, q1, extra), date(2025, 12, 31))
    cfo = next(m for m in result.metrics if m.metric == "cfo")
    assert cfo.ttm.value == Decimal(90)
    assert cfo.ttm.period.end == date(2025, 3, 31)
    assert all(f.value != Decimal(999) for f in cfo.ttm.inputs)


@pytest.mark.parametrize(
    "end,start,expected",
    [
        (date(2022, 1, 7), date(2021, 1, 2), 2021),
        (date(2022, 1, 8), date(2021, 1, 3), 2022),
        (date(2021, 1, 31), date(2020, 1, 27), 2021),
        (date(2021, 2, 1), date(2020, 1, 28), 2021),
    ],
)
def test_january_rule_boundaries_and_53_week_retail_year(load_facts, end, start, expected):
    fact = load_facts("retail53.json")[-1].model_copy(
        update={
            "period_start": start,
            "period_end": end,
        }
    )
    result = revenue(normalize((fact,), date(2025, 1, 1)))
    annual = next(v for v in result.values if v.period.kind == "FY")
    assert annual.period.fiscal_year == expected
    assert annual.value == Decimal(100)
