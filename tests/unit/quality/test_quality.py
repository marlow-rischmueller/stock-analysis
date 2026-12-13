from datetime import date, timedelta
from decimal import ROUND_UP, Decimal, localcontext

import pytest
from pydantic import ValidationError

from research.domain import CorporateAction, PriceBar, Provider
from research.normalization import normalize
from research.normalization.models import NormalizedValue, Period
from research.quality import (
    QUALITY_VERSION,
    FilingExpectation,
    QualityConfig,
    SecondaryValue,
    evaluate,
)

from .conftest import AS_OF, FIXTURES, result, value


def findings(output, rule):
    return [f for f in output.findings if f.rule_id == rule]


@pytest.mark.parametrize("case", ["balanced", "below", "boundary", "above"])
def test_balance_hand_tolerance(case, cases):
    data = cases[case]
    inputs = [
        value(m, data[m], kind="instant")
        for m in ("assets", "liabilities", "equity_including_noncontrolling")
    ]
    output = evaluate(result(*inputs))
    check = findings(output, "balance")[0]
    assert check.status == data["status"]
    assert check.tolerance == Decimal("0.005")
    assert len(check.provenance) == 3
    assert output.quality_version == QUALITY_VERSION
    with pytest.raises(ValidationError):
        output.valuation_blocked = False


@pytest.mark.parametrize(
    "formula,assumptions",
    [
        ("assets - equity_including_noncontrolling", ()),
        ("liabilities_and_equity - equity_including_noncontrolling", ()),
        ("equity", ("no_noncontrolling_interest_reported",)),
    ],
)
def test_balance_circular_or_assumed_is_uncheckable(formula, assumptions):
    output = evaluate(
        result(
            value("assets", "1000", kind="instant"),
            value(
                "liabilities",
                "600",
                kind="instant",
                status="derived",
                method="derived",
                formula=formula,
                assumptions=assumptions,
            ),
            value("equity_including_noncontrolling", "400", kind="instant"),
        )
    )
    assert findings(output, "balance")[0].status == "not_assessable"


def test_negative_revenue_capex_and_critical_blocking(cases):
    data = cases["negative"]
    output = evaluate(result(value("revenue", data["revenue"]), value("capex", data["capex"])))
    assert findings(output, "negative")[0].severity == "critical"
    assert findings(output, "capex_sign")[0].severity == "warning"
    assert output.valuation_blocked
    assert any("revenue" in reason for reason in output.blocking_reasons)
    assert value("capex", "-8").value == -8


def test_units_currency_per_share_and_duplicate_conflicts():
    a = value("revenue", "100")
    eur = a.inputs[0].model_copy(update={"unit": "EUR", "currency": "EUR"})
    output = evaluate(
        result(
            a,
            value("revenue", "110", inputs=(eur,), unit="EUR"),
            value("eps_basic", "2", unit="USD"),
        )
    )
    assert findings(output, "unit")
    assert findings(output, "currency")
    assert findings(output, "conflict")[0].severity == "critical"
    assert findings(output, "per_share_unit")


def test_quality_only_uses_source_evidence_after_retrieval():
    assets = value("assets", "100", kind="instant")
    liabilities = value("liabilities", "60", kind="instant")
    equity = value("equity_including_noncontrolling", "35", kind="instant")
    (original,) = assets.inputs
    observed = AS_OF + timedelta(microseconds=1)
    temporary = original.model_copy(
        update={
            "concept": "TemporaryEquityRedemptionValue",
            "value": Decimal(5),
            "provenance": original.provenance.model_copy(
                update={"retrieved_at": observed, "snapshot_id": "late-temporary-equity"}
            ),
        }
    )
    for cutoff, expected in [(AS_OF, None), (observed, Decimal(5))]:
        assessed = evaluate(
            result(assets, liabilities, equity, as_of=cutoff), source_facts=(temporary,)
        )
        (balance,) = findings(assessed, "balance")
        assert dict(balance.measured).get("temporary_equity") == expected


@pytest.mark.parametrize("timestamp", ["filed_at", "retrieved_at"])
def test_quality_rejects_normalized_inputs_until_they_are_known(timestamp):
    assets = value("assets", "100", kind="instant")
    (original,) = assets.inputs
    known_at = AS_OF + timedelta(microseconds=1)
    update = (
        {"filed_at": known_at}
        if timestamp == "filed_at"
        else {"provenance": original.provenance.model_copy(update={"retrieved_at": known_at})}
    )
    assets = assets.model_copy(update={"inputs": (original.model_copy(update=update),)})
    with pytest.raises(ValueError, match="as-of"):
        evaluate(result(assets))
    assert evaluate(result(assets, as_of=known_at)).as_of == known_at


def test_quarters_and_history_gaps(cases):
    data = cases["annual_quarters"]
    output = evaluate(
        result(
            value("revenue", data["fy"]),
            *(value("revenue", a, kind="Q", quarter=i) for i, a in enumerate(data["quarters"], 1)),
            value("revenue", "80", year=2022),
        )
    )
    check = findings(output, "quarter_sum")[0]
    assert check.status == "failed"
    assert dict(check.measured)["difference"] == Decimal(data["difference"])
    assert findings(output, "year_gap")
    incomplete = evaluate(
        result(value("revenue", "100"), value("revenue", "20", kind="Q", quarter=1))
    )
    assert findings(incomplete, "missing_quarters")


def test_future_quarters_are_not_missing():
    quarter = value("revenue", "10", year=2025, kind="Q", quarter=1)
    from datetime import UTC, datetime

    output = evaluate(result(quarter, as_of=datetime(2025, 5, 15, tzinfo=UTC)))
    assert not findings(output, "missing_quarters")


def test_derived_quarter_and_nonadditive_metrics_are_not_summed():
    quarters = [value("revenue", "25", kind="Q", quarter=i) for i in range(1, 5)]
    quarters[-1] = quarters[-1].model_copy(
        update={"status": "derived", "method": "derived", "formula": "FY - 9M"}
    )
    output = evaluate(result(value("revenue", "100"), *quarters))
    assert not findings(output, "quarter_sum")
    output = evaluate(
        result(
            value("eps_basic", "4"),
            *(value("eps_basic", "1", kind="Q", quarter=i) for i in range(1, 5)),
        )
    )
    assert not findings(output, "quarter_sum")


def test_outlier_hand_factor_and_sign_change():
    output = evaluate(result(value("revenue", "10", year=2023), value("revenue", "101")))
    assert findings(output, "outlier")[0].severity == "warning"
    assert not findings(
        evaluate(result(value("revenue", "10", year=2023), value("revenue", "100"))), "outlier"
    )
    assert findings(
        evaluate(result(value("revenue", "10", year=2023), value("revenue", "-10"))), "outlier"
    )


@pytest.mark.parametrize("split", [False, True])
def test_share_jump_with_and_without_split(split):
    first = value("shares_outstanding", "100", year=2023, kind="instant")
    second = value("shares_outstanding", "200", kind="instant")
    actions = (
        (
            CorporateAction(
                security_id="test-common",
                kind="split",
                ex_date=date(2024, 6, 1),
                split_numerator=2,
                split_denominator=1,
                provenance=first.inputs[0].provenance,
            ),
        )
        if split
        else ()
    )
    output = evaluate(result(first, second), actions=actions, security_id="test-common")
    assert bool(findings(output, "shares_split")) is (not split)


def test_other_security_split_does_not_explain_jump():
    first = value("shares_outstanding", "100", year=2023, kind="instant")
    action = CorporateAction(
        security_id="other",
        kind="split",
        ex_date=date(2024, 6, 1),
        split_numerator=2,
        split_denominator=1,
        provenance=first.inputs[0].provenance,
    )
    output = evaluate(
        result(first, value("shares_outstanding", "200", kind="instant")),
        actions=(action,),
        security_id="test-common",
    )
    assert findings(output, "shares_split")


@pytest.mark.parametrize("comparable", [False, True])
def test_secondary_source(comparable):
    official = value("revenue", "100")
    other = SecondaryValue(
        metric="revenue",
        period=official.period,
        value="110",
        unit="USD",
        comparable=comparable,
        definition="Same GAAP revenue" if comparable else "Net vs gross",
        provenance=official.inputs[0].provenance.model_copy(update={"provider": Provider.YFINANCE}),
    )
    output = evaluate(result(official), secondary=(other,))
    check = findings(output, "source_difference")[0]
    assert check.status == ("failed" if comparable else "not_comparable")
    assert dict(check.measured)["official"] == 100
    assert dict(check.measured)["secondary"] == 110
    assert len(check.provenance) == 2


def test_missing_critical_and_bank_not_applicable():
    config = QualityConfig(critical_inputs=(("dcf", ("capex",)),))
    missing = NormalizedValue(
        metric="capex",
        unit="USD",
        period=Period(kind="FY"),
        status="not_reported",
        reason="not_reported",
    )
    assert evaluate(result(missing), config=config).valuation_blocked
    bank = missing.model_copy(update={"status": "not_applicable", "reason": "sector_profile"})
    output = evaluate(result(bank), config=config)
    assert not output.valuation_blocked
    assert findings(output, "sector_model")


def test_latest_missing_input_cannot_be_hidden_by_old_report():
    missing = NormalizedValue(
        metric="revenue",
        unit="USD",
        period=Period(kind="FY", end=date(2024, 12, 31), fiscal_year=2024),
        status="not_reported",
        reason="not_reported",
    )
    output = evaluate(
        result(value("revenue", "100", year=2023), missing),
        config=QualityConfig(critical_inputs=(("dcf", ("revenue",)),)),
    )
    assert output.valuation_blocked


def test_indicator_missing_components_hand_calculation(cases):
    output = evaluate(
        result(value("revenue", "100")),
        config=QualityConfig(critical_inputs=(("dcf", ("revenue",)),)),
    )
    parts = {p.name: p for p in output.components}
    assert parts["freshness"].score is None
    assert parts["reconciliation"].score is None
    assert parts["history"].score == 10
    assert output.coverage == Decimal(cases["indicator"]["coverage"])
    assert output.score == Decimal(cases["indicator"]["score"])
    assert output.weights_validated is False
    assert all(p.formula and p.inputs for p in output.components)


def test_fixture_readme_survives_line_endings(fixture_directory):
    assert (fixture_directory / "README.md").read_text(encoding="utf-8") == (
        FIXTURES / "README.md"
    ).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "form,status,days",
    [
        ("10-Q", "large_accelerated", 40),
        ("10-Q", "non_accelerated", 45),
        ("10-K", "large_accelerated", 60),
        ("10-K", "accelerated", 75),
        ("10-K", "non_accelerated", 90),
    ],
)
def test_filing_deadlines_not_fixed_age(form, status, days):
    expected = FilingExpectation(period_end=date(2024, 12, 31), form=form)
    output = evaluate(
        result(value("revenue", "100")),
        expected_filings=(expected,),
        config=QualityConfig(filer_status=status),
    )
    part = next(p for p in output.components if p.name == "freshness")
    assert dict(part.inputs)["deadline_days"] == days
    # As-of March 1 = day 60: FY non-accelerated is not yet due, Q is overdue.
    assert part.score == (0 if days < 60 else 100)


def test_price_plausibility_is_embedded_and_as_of_filtered():
    v = value("revenue", "100")
    bar = PriceBar(
        security_id="test-common",
        trading_day=date(2025, 2, 28),
        close="-1",
        currency="USD",
        delayed=False,
        price_basis="unadjusted",
        provenance=v.inputs[0].provenance,
    )
    output = evaluate(result(v), prices=(bar,), security_id="test-common")
    assert findings(output, "price.nonpositive_price")
    future = bar.model_copy(update={"trading_day": date(2026, 1, 1)})
    assert not findings(evaluate(result(v), prices=(future,)), "price.nonpositive_price")


def test_deterministic_under_input_order_and_decimal_context():
    a, b = value("revenue", "10", year=2023), value("revenue", "101")
    expected = evaluate(result(a, b))
    with localcontext() as context:
        context.prec = 6
        assert evaluate(result(b, a)) == expected
        context.rounding = ROUND_UP
        assert evaluate(result(b, a)) == expected


@pytest.mark.parametrize(
    "change",
    [
        {"balance_tolerance": "-1"},
        {"outlier_factor": "1"},
        {"weights": (("completeness", 0),)},
        {"history_years": 0},
    ],
)
def test_invalid_config(change):
    with pytest.raises(ValidationError):
        QualityConfig(**change)


def test_normalized_reported_annual_not_blocked_by_unreported_discrete_q4():
    fact = value("revenue", "100").inputs[0].model_copy(update={"concept": "Revenues"})
    normalized = normalize((fact,), date(2025, 3, 1))
    config = QualityConfig(critical_inputs=(("dcf", ("revenue",)),))
    output = evaluate(normalized, config=config)
    assert not output.valuation_blocked
    assert next(p for p in output.components if p.name == "completeness").score == 100


def test_bank_empty_normalization_preserves_not_applicable():
    normalized = normalize((), date(2025, 3, 1), sic=6020)
    config = QualityConfig(critical_inputs=(("dcf", ("capex",)),))
    output = evaluate(normalized, config=config)
    assert not output.valuation_blocked
    assert findings(output, "sector_model")


def test_yearly_rules_do_not_compare_annual_with_interim_instant():
    annual = value("assets", "100", kind="instant", year=2023)
    interim = value("assets", "2000", kind="instant", year=2024)
    interim = interim.model_copy(
        update={"period": interim.period.model_copy(update={"end": date(2024, 3, 31)})}
    )
    output = evaluate(result(annual, interim))
    assert not findings(output, "outlier")


def test_share_jump_inside_one_year():
    first = value("shares_outstanding", "100", kind="instant")
    first = first.model_copy(
        update={"period": first.period.model_copy(update={"end": date(2024, 3, 31)})}
    )
    second = value("shares_outstanding", "200", kind="instant")
    assert findings(evaluate(result(first, second)), "shares_split")


def test_exact_nci_derivation_remains_checkable():
    output = evaluate(
        result(
            value("assets", "1000", kind="instant"),
            value("liabilities", "600", kind="instant"),
            value(
                "equity_including_noncontrolling",
                "400",
                kind="instant",
                status="derived",
                method="derived",
                formula="equity + noncontrolling_interest",
            ),
        )
    )
    assert findings(output, "balance")[0].status == "passed"


def test_filing_received_after_asof_still_overdue():
    from datetime import UTC, datetime

    expectation = FilingExpectation(
        period_end=date(2024, 9, 30), form="10-Q", filed_at=datetime(2026, 1, 1, tzinfo=UTC)
    )
    output = evaluate(result(value("revenue", "100")), expected_filings=(expectation,))
    part = next(p for p in output.components if p.name == "freshness")
    assert part.score == 0
    assert dict(part.inputs)["filing_0.period_end"] == "2024-09-30"
    assert dict(part.inputs)["filing_0.deadline"] == "2024-11-14"


def test_price_measurements_preserve_ohlc_evidence():
    v = value("revenue", "100")
    bar = PriceBar(
        security_id="test",
        trading_day=date(2025, 2, 28),
        open="2",
        high="1",
        low="1",
        close="2",
        currency="USD",
        delayed=False,
        price_basis="unadjusted",
        provenance=v.inputs[0].provenance,
    )
    check = findings(evaluate(result(v), prices=(bar,)), "price.high_below_body")[0]
    assert dict(check.measured)["unadjusted.high"] == 1
    assert dict(check.measured)["unadjusted.open"] == 2


def test_configuration_changes_rule_boundary_and_critical_module():
    values = result(
        value("assets", "1000", kind="instant"),
        value("liabilities", "606", kind="instant"),
        value("equity_including_noncontrolling", "400", kind="instant"),
    )
    config = QualityConfig(
        balance_tolerance=Decimal("0.01"),
        critical_inputs=(("dcf", ("revenue",)), ("assets_only", ("assets",))),
    )
    output = evaluate(values, config=config, module="assets_only")
    assert findings(output, "balance")[0].status == "passed"
    assert not output.valuation_blocked
    assert evaluate(values, config=config, module="dcf").valuation_blocked
    with pytest.raises(ValueError):
        evaluate(values, config=config, module="unknown")
