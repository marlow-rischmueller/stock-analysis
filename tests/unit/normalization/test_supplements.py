from datetime import date
from decimal import Decimal, localcontext
from pathlib import Path

from research.normalization import load_mapping, normalize


def at(result, metric, year):
    return next(
        v
        for m in result.metrics
        if m.metric == metric
        for v in m.values
        if v.period.end == date(year, 12, 31) and v.period.kind in {"FY", "instant"}
    )


def test_income_exact_difference_missing_nci_and_reported_priority(load_facts):
    facts = load_facts("mapping_supplements.json")
    with localcontext() as context:
        context.prec = 2
        result = normalize(facts, date(2026, 3, 1))
    income = at(result, "net_income", 2022)
    assert income.value == Decimal(113)
    assert income.status == "derived" and len(income.inputs) == 2
    assert income.formula == "profit_loss - net_income_noncontrolling"
    assert at(result, "net_income", 2023).status == "not_reported"
    assert at(result, "net_income", 2024).value == 125
    assert at(result, "net_income", 2024).status == "reported"


def test_income_requires_same_period_and_unit(load_facts):
    facts = load_facts("mapping_supplements.json")
    for changes in ({"unit": "EUR", "currency": "EUR"}, {"period_start": date(2022, 2, 1)}):
        changed = tuple(
            f.model_copy(update=changes)
            if f.concept == "NetIncomeLossAttributableToNoncontrollingInterest"
            else f
            for f in facts
        )
        assert at(normalize(changed, date(2026, 3, 1)), "net_income", 2022).value is None


def test_equity_difference_and_explicit_per_date_assumption(load_facts):
    result = normalize(load_facts("mapping_supplements.json"), date(2026, 3, 1))
    assert at(result, "equity", 2022).value == 77
    assert not at(result, "equity", 2022).assumptions
    for year, expected in ((2023, 90), (2024, 100)):
        equity = at(result, "equity", year)
        assert equity.value == expected and equity.status == "derived"
        assert equity.assumptions == ("no_noncontrolling_interest_reported",)


def test_legacy_mapping_keeps_previous_results(load_facts):
    import research.normalization.engine as engine

    mapping = load_mapping(Path(engine.__file__).with_name("mapping_v1.json"))
    result = normalize(load_facts("mapping_supplements.json"), date(2026, 3, 1), mapping=mapping)
    assert at(result, "net_income", 2022).value is None
    assert at(result, "equity", 2023).value is None
