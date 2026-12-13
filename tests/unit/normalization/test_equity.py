"""Manager regressions: explicit NCI evidence, date alignment and as-of assumptions."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from research.normalization import NormalizationConfig, load_mapping, normalize

AS_OF = datetime(2025, 12, 31, tzinfo=UTC)
ASSUMPTION = "no_noncontrolling_interest_reported"


def at(result, name, year):
    metric = next(m for m in result.metrics if m.metric == name)
    return next(v for v in metric.values if v.period.end == date(year, 12, 31))


def test_amzn_shape_uses_explicit_no_nci_assumption(load_facts):
    facts = load_facts("equity_no_nci.json")
    result = normalize(facts, AS_OF)
    inclusive = at(result, "equity_including_noncontrolling", 2024)
    assert inclusive.status == inclusive.method == "derived"
    assert inclusive.value == Decimal(70)
    assert inclusive.assumptions == (ASSUMPTION,)
    assert ASSUMPTION in inclusive.formula
    assert inclusive.selected_tags == ("us-gaap:StockholdersEquity",)
    assert [f.concept for f in inclusive.inputs] == ["StockholdersEquity"]
    liabilities = at(result, "liabilities", 2024)
    assert liabilities.value == Decimal(130)
    assert liabilities.status == "derived"
    assert liabilities.assumptions == (ASSUMPTION,)
    assert {f.value for f in liabilities.inputs} == {Decimal(200), Decimal(70)}
    assert all(f.accession and f.filed_at for f in liabilities.inputs)


def test_historical_zero_nci_report_blocks_assumption_only_after_filing(load_facts):
    facts = load_facts("equity_no_nci.json")
    early = normalize(facts, AS_OF)
    late = normalize(facts, date(2026, 2, 1))
    assert at(early, "equity_including_noncontrolling", 2024).value == Decimal(70)
    assert at(late, "equity_including_noncontrolling", 2024).value is None
    assert at(late, "liabilities", 2024).value is None
    assert normalize(facts, AS_OF) == early


def test_equity_assumption_uses_only_retrieved_minority_evidence(load_facts):
    facts = load_facts("equity_no_nci.json")
    observed = AS_OF + timedelta(microseconds=1)
    minority = next(f for f in facts if f.concept == "MinorityInterest")
    late = minority.model_copy(
        update={
            "filed_at": AS_OF,
            "provenance": minority.provenance.model_copy(update={"retrieved_at": observed}),
        }
    )
    inputs = tuple(f for f in facts if f != minority) + (late,)
    assert at(normalize(inputs, AS_OF), "equity_including_noncontrolling", 2024).value == 70
    assert at(normalize(inputs, observed), "equity_including_noncontrolling", 2024).value is None


def test_inclusive_equity_is_reported_equity_plus_reported_minority_same_period(load_facts):
    result = normalize(load_facts("equity_minorities.json"), AS_OF)
    inclusive = at(result, "equity_including_noncontrolling", 2022)
    assert inclusive.value == Decimal(73)
    assert inclusive.status == "derived"
    assert inclusive.formula == "equity + noncontrolling_interest"
    assert inclusive.assumptions == ()
    assert {f.value for f in inclusive.inputs} == {Decimal(70), Decimal(3)}
    assert at(result, "liabilities", 2022).value == Decimal(127)
    # A previous year's NCI cannot fill the following year's missing NCI.
    assert at(result, "equity_including_noncontrolling", 2023).value is None
    assert at(result, "liabilities", 2023).value is None


def test_cat_shape_excludes_reported_minority_interest(load_facts):
    result = normalize(load_facts("equity_minorities.json"), AS_OF)
    equity = at(result, "equity", 2024)
    assert equity.value == Decimal(85)
    assert equity.status == equity.method == "derived"
    assert equity.formula == "equity_including_noncontrolling - noncontrolling_interest"
    assert equity.assumptions == ()
    assert {f.concept for f in equity.inputs} == {
        "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
        "MinorityInterest",
    }
    assert {f.value for f in equity.inputs} == {Decimal(90), Decimal(5)}
    assert at(result, "equity_including_noncontrolling", 2024).status == "reported"


def test_equity_derivations_require_same_units_and_reported_inputs(load_facts):
    import research.normalization.engine as engine

    legacy = load_mapping(Path(engine.__file__).with_name("mapping_v1.json"))
    facts = load_facts("equity_minorities.json")
    incompatible = [
        f.model_copy(update={"unit": "EUR", "currency": "EUR"})
        if f.concept == "MinorityInterest"
        else f
        for f in facts
    ]
    result = normalize(incompatible, AS_OF, mapping=legacy)
    assert at(result, "equity_including_noncontrolling", 2022).value is None
    assert at(result, "equity", 2024).value is None
    # The inclusive value in 2024 still blocks assumptions throughout the history.
    without_minorities = [f for f in facts if f.concept != "MinorityInterest"]
    result = normalize(without_minorities, AS_OF, mapping=legacy)
    assert at(result, "equity", 2024).value is None
    assert at(result, "equity_including_noncontrolling", 2022).value is None


def test_nci_detection_tags_and_derivations_are_configurable(load_facts):
    facts = load_facts("equity_no_nci.json")
    config = NormalizationConfig()
    guarded = config.model_copy(
        update={
            "noncontrolling_interest_tags": (
                *config.noncontrolling_interest_tags,
                "issuer:NoncontrollingHoldings",
            )
        }
    )
    result = normalize(facts, AS_OF, config=guarded)
    assert at(result, "equity_including_noncontrolling", 2024).value is None
    assert at(result, "liabilities", 2024).value is None
    disabled = normalize(facts, AS_OF, config=NormalizationConfig(derive_equity=False))
    assert at(disabled, "equity_including_noncontrolling", 2024).value is None


def test_reported_equity_has_priority(load_facts):
    facts = load_facts("equity_minorities.json")
    reported = next(f for f in facts if f.concept == "StockholdersEquity")
    inclusive = reported.model_copy(
        update={
            "concept": "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
            "value": Decimal(75),
        }
    )
    result = normalize((*facts, inclusive), AS_OF)
    assert at(result, "equity_including_noncontrolling", 2022).value == Decimal(75)
    assert at(result, "equity_including_noncontrolling", 2022).status == "reported"
    assert at(result, "equity", 2022).value == Decimal(70)
    assert at(result, "equity", 2022).status == "reported"
