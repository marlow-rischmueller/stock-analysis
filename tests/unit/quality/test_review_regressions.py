import hashlib
import os
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from research.domain import SourceSnapshot
from research.normalization import normalize
from research.normalization.models import NormalizedValue, Period
from research.providers.sec.companyfacts import parse_companyfacts
from research.quality import QualityConfig, evaluate
from research.quality.report import main

from .conftest import FIXTURES, result, value


def load_review():
    body = (FIXTURES / "review_companyfacts.json").read_bytes()
    snapshot = SourceSnapshot(
        id="review",
        provider="sec",
        endpoint="offline/companyfacts",
        fetched_at=datetime(2025, 5, 15, tzinfo=UTC),
        sha256=hashlib.sha256(body).hexdigest(),
        byte_count=len(body),
        raw_path="review/companyfacts.json",
        status="success",
    )
    facts = parse_companyfacts(body, "review", snapshot).facts
    return normalize(facts, date(2025, 5, 15)), facts


def rule(output, name):
    return [f for f in output.findings if f.rule_id == name]


def test_real_normalization_slots_do_not_mask_current_inputs():
    normalized, _ = load_review()
    output = evaluate(normalized)
    assert not output.valuation_blocked
    selected = {f.metric: f for f in rule(output, "valuation_input")}
    assert selected["assets"].period.end == date(2025, 3, 31)
    assert dict(selected["assets"].measured)["value"] == 110
    assert selected["equity"].period.end == date(2025, 3, 31)
    assert selected["shares_outstanding"].period.end == date(2025, 4, 25)
    assert selected["revenue"].period.start == date(2024, 1, 1)
    assert selected["revenue"].period.end == date(2024, 12, 31)
    assert dict(selected["revenue"].measured)["value"] == 100


def test_old_stock_value_cannot_fill_current_balance_gap():
    normalized = result(
        value("assets", "100", kind="instant"),
        value("equity", "40", kind="instant"),
        value("shares_outstanding", "10", kind="instant", year=2011),
    )
    config = QualityConfig(critical_inputs=(("shares", ("shares_outstanding",)),))
    output = evaluate(normalized, config=config)
    assert output.valuation_blocked
    selected = rule(output, "valuation_input")[0]
    assert selected.period.end == date(2024, 12, 31)
    assert dict(selected.measured)["input_status"] == "not_reported"


def test_missing_flow_at_actual_latest_fy_still_blocks():
    missing = NormalizedValue(
        metric="net_income",
        unit="USD",
        status="not_reported",
        reason="not_reported",
        period=Period(kind="FY", start=date(2024, 1, 1), end=date(2024, 12, 31), fiscal_year=2024),
    )
    output = evaluate(
        result(value("net_income", "10", year=2023), missing),
        config=QualityConfig(critical_inputs=(("income", ("net_income",)),)),
    )
    assert output.valuation_blocked
    assert rule(output, "valuation_input")[0].period == missing.period


def test_ttm_basis_never_selects_instant_duration_placeholder():
    normalized, _ = load_review()
    config = QualityConfig(critical_basis="ttm", critical_inputs=(("balance", ("assets",)),))
    output = evaluate(normalized, config=config)
    assert not output.valuation_blocked
    assert rule(output, "valuation_input")[0].period.kind == "instant"
    assert rule(output, "valuation_input")[0].period.end == date(2025, 3, 31)


def test_historical_critical_retained_but_only_current_blocks_by_default():
    normalized = result(
        value("assets", "-10", kind="instant", year=2023), value("assets", "100", kind="instant")
    )
    config = QualityConfig(critical_inputs=(("assets_only", ("assets",)),))
    output = evaluate(normalized, config=config)
    assert rule(output, "negative")[0].severity == "critical"
    assert not output.valuation_blocked
    history = next(c for c in output.components if c.name == "history")
    assert history.score == 10  # One usable year / ten target years, not two / ten.
    assert evaluate(
        normalized, config=config.model_copy(update={"block_historical_critical": True})
    ).valuation_blocked
    current_bad = result(value("assets", "-10", kind="instant"))
    assert evaluate(current_bad, config=config).valuation_blocked


def test_same_year_historical_critical_quarter_does_not_block_latest_instant():
    old = value("assets", "-10", kind="instant")
    old = old.model_copy(
        update={"period": old.period.model_copy(update={"end": date(2024, 3, 31)})}
    )
    output = evaluate(
        result(old, value("assets", "100", kind="instant")),
        config=QualityConfig(critical_inputs=(("assets_only", ("assets",)),)),
    )
    assert not output.valuation_blocked


def test_historical_balance_conflict_reduces_reconciliation_not_current_valuation():
    inputs = [
        value(metric, amount, kind="instant", year=year)
        for year, amounts in ((2023, ("1000", "606", "400")), (2024, ("1000", "600", "400")))
        for metric, amount in zip(
            ("assets", "liabilities", "equity_including_noncontrolling"), amounts, strict=True
        )
    ]
    config = QualityConfig(critical_inputs=(("balance", ("assets",)),))
    output = evaluate(result(*inputs), config=config)
    assert not output.valuation_blocked
    assert {c.name: c.score for c in output.components}["reconciliation"] == 50
    assert {c.name: c.score for c in output.components}["history"] == 10
    assert evaluate(
        result(*inputs), config=config.model_copy(update={"block_historical_critical": True})
    ).valuation_blocked


def test_historical_unit_mix_does_not_mark_valid_current_unit_critical():
    old = value("revenue", "10", year=2023)
    old = old.model_copy(
        update={
            "unit": "EUR",
            "inputs": (old.inputs[0].model_copy(update={"unit": "EUR", "currency": "EUR"}),),
        }
    )
    config = QualityConfig(critical_inputs=(("income", ("revenue",)),))
    output = evaluate(result(old, value("revenue", "100")), config=config)
    assert any(f.severity == "critical" for f in rule(output, "unit"))
    assert not output.valuation_blocked


def test_ttm_blocks_critical_original_inputs_it_actually_uses():
    normalized = result(value("revenue", "-10", year=2023), value("revenue", "100"))
    metric = normalized.metrics[0]
    ttm = metric.values[-1].model_copy(
        update={
            "period": Period(kind="TTM", start=date(2024, 1, 1), end=date(2024, 12, 31)),
            "status": "derived",
            "method": "derived",
            "formula": "Q1 + Q2 + Q3 + Q4",
        }
    )
    normalized = normalized.model_copy(
        update={"metrics": (metric.model_copy(update={"ttm": ttm}),)}
    )
    config = QualityConfig(critical_basis="ttm", critical_inputs=(("income", ("revenue",)),))
    assert not evaluate(normalized, config=config).valuation_blocked
    uses_bad = ttm.model_copy(update={"inputs": (*ttm.inputs, metric.values[0].inputs[0])})
    normalized = normalized.model_copy(
        update={"metrics": (metric.model_copy(update={"ttm": uses_bad}),)}
    )
    assert evaluate(normalized, config=config).valuation_blocked


def test_quarter_gaps_before_series_onset_are_info_and_grouped():
    normalized = result(
        value("revenue", "100", year=2008),
        value("revenue", "100", year=2012),
        value("revenue", "100", year=2013),
        value("revenue", "100", year=2014),
        value("revenue", "100", year=2015),
        value("revenue", "25", year=2013, kind="Q", quarter=3),
    )
    gaps = rule(evaluate(normalized), "missing_quarters")
    assert len(gaps) == 2  # One info summary + one warning summary per metric.
    by_severity = {f.severity: f for f in gaps}
    assert dict(by_severity["info"].measured)["missing_count"] == 10  # 4 + 4 + Q1/Q2 2013
    assert dict(by_severity["warning"].measured)["missing_count"] == 9  # Q4 2013 + 4 + 4
    assert len(by_severity["warning"].affected_periods) == 3


def test_pre_mandate_quarters_are_info_even_after_earlier_observation():
    normalized = result(
        value("revenue", "100", year=2008), value("revenue", "20", year=2008, kind="Q", quarter=1)
    )
    gaps = rule(evaluate(normalized), "missing_quarters")
    assert len(gaps) == 1 and gaps[0].severity == "info"
    config = QualityConfig(quarter_xbrl_start=date(2000, 1, 1))
    assert rule(evaluate(normalized, config=config), "missing_quarters")[0].severity == "warning"


def test_normalization_unit_conflict_retains_original_values_and_provenance():
    normalized, facts = load_review()
    output = evaluate(normalized, source_facts=facts)
    conflict = next(
        f
        for f in rule(output, "unit")
        if f.metric == "eps_basic" and f.period.end == date(2008, 12, 31)
    )
    assert conflict.provenance[0].accession == "0000000001-09-000001"
    assert any(v == "USD" for _, v in conflict.measured)
    assert any(v == Decimal(2) for _, v in conflict.measured)
    assert "EarningsPerShareBasic" in conflict.reason


@pytest.mark.parametrize(
    "year,assets,liabilities,equity,nci,parent,temp,delta",
    [
        (2020, "873729", "422393", "444908", "8172", "443164", None, "6428"),
        (2008, "67782", "61068", "6190", "103", "6087", "524", "524"),
    ],
)
def test_balance_diagnostic_explains_nci_or_temporary_equity_without_correction(
    year,
    assets,
    liabilities,
    equity,
    nci,
    parent,
    temp,
    delta,
):
    inputs = [
        value("assets", assets, kind="instant", year=year),
        value("liabilities", liabilities, kind="instant", year=year),
        value("equity_including_noncontrolling", equity, kind="instant", year=year),
        value("noncontrolling_interest", nci, kind="instant", year=year),
        value("equity", parent, kind="instant", year=year),
    ]
    evidence = ()
    if temp:
        evidence = (
            inputs[0]
            .inputs[0]
            .model_copy(
                update={"concept": "TemporaryEquityRedemptionValue", "value": Decimal(temp)}
            ),
        )
    output = evaluate(result(*inputs), source_facts=evidence)
    check = rule(output, "balance")[0]
    assert check.status == "failed" and check.severity == "critical"
    assert dict(check.measured)["difference"] == Decimal(delta)
    if temp:
        assert "TemporaryEquityRedemptionValue" in check.reason
        assert dict(check.measured)["temporary_equity"] == 524
    else:
        assert "Restatement" in check.reason
        assert dict(check.measured)["parent_plus_nci"] == Decimal("451336")
    assert inputs[2].value == Decimal(equity)


def test_cli_handfixture_current_inputs_and_conflict_origin(tmp_path):
    folder = tmp_path / "companies" / "REVIEW"
    folder.mkdir(parents=True)
    source = folder / "companyfacts.json"
    source.write_bytes((FIXTURES / "review_companyfacts.json").read_bytes())
    captured = datetime(2025, 5, 15, tzinfo=UTC).timestamp()
    os.utime(source, (captured, captured))
    out = tmp_path / "review.md"
    assert (
        main(["--companyfacts", str(folder.parent), "--as-of", "2025-05-15", "--out", str(out)])
        == 0
    )
    text = out.read_text(encoding="utf-8")
    assert "Bewertungssperre: nein" in text
    assert "valuation_input" in text and "2025-03-31" in text
    assert "EarningsPerShareBasic" in text and "0000000001-09-000001" in text
    assert "keine Wertquelle" not in next(
        line for line in text.splitlines() if "|eps_basic:" in line and "|unit|" in line
    )


@pytest.mark.parametrize(
    "numerator,denominator,current,warning",
    [
        (1, 2, "200", True),
        (3, 1, "200", True),
        (1, 2, "50", False),
        (2, 1, "200", False),
    ],
)
def test_split_factor_and_direction(numerator, denominator, current, warning):
    from research.domain import CorporateAction

    first = value("shares_outstanding", "100", year=2023, kind="instant")
    action = CorporateAction(
        security_id="common",
        kind="split",
        ex_date=date(2024, 6, 1),
        split_numerator=numerator,
        split_denominator=denominator,
        provenance=first.inputs[0].provenance,
    )
    output = evaluate(
        result(first, value("shares_outstanding", current, kind="instant")),
        actions=(action,),
        security_id="common",
    )
    checks = rule(output, "shares_split")
    assert bool(checks) is warning
    if warning:
        assert dict(checks[0].measured)["observed_factor"] == Decimal(current) / 100
        assert dict(checks[0].measured)["expected_factor"] == Decimal(numerator) / denominator


@pytest.mark.parametrize("has_ttm", [False, True])
def test_stub_year_never_silently_uses_old_fy(has_ttm):
    from research.normalization.models import MetricResult

    old = value("revenue", "100", year=2023)
    stub = value(
        "revenue",
        "30",
        period=Period(
            kind="H1",
            start=date(2024, 1, 1),
            end=date(2024, 6, 30),
            calendar_issue="fiscal_year_change",
        ),
    )
    ttm = (
        value(
            "revenue",
            "120",
            period=Period(kind="TTM", start=date(2023, 7, 1), end=date(2024, 6, 30)),
        )
        if has_ttm
        else NormalizedValue(
            metric="revenue",
            unit="USD",
            status="not_reported",
            reason="fiscal_year_change",
            period=Period(kind="TTM", end=date(2024, 6, 30)),
        )
    )
    normalized = result(old, stub)
    normalized = normalized.model_copy(
        update={
            "metrics": (
                MetricResult(metric="revenue", status="reported", values=(old, stub), ttm=ttm),
            )
        }
    )
    output = evaluate(normalized, config=QualityConfig(critical_inputs=(("flow", ("revenue",)),)))
    selected = rule(output, "valuation_input")[0]
    assert selected.period.end == date(2024, 6, 30)
    assert "Rumpfjahr \u2013 Basis pr\u00fcfen" in selected.reason
    assert output.valuation_blocked is (not has_ttm)
    assert dict(selected.measured)["value"] == (120 if has_ttm else None)


def test_price_basis_order_is_deterministic():
    from research.domain import PriceBar

    v = value("revenue", "100")
    bars = tuple(
        PriceBar(
            security_id="test",
            trading_day=date(2025, 2, 28),
            open="2",
            high="1",
            low="1",
            close="2",
            currency="USD",
            delayed=False,
            price_basis=basis,
            provenance=v.inputs[0].provenance,
        )
        for basis in ("unadjusted", "split_adjusted")
    )
    assert evaluate(result(v), prices=bars) == evaluate(result(v), prices=reversed(bars))
