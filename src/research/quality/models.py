"""Versioned immutable contracts for deterministic data quality checks."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Final, Literal, Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from research.domain import Provenance
from research.domain.models import ExactDecimal, Text, UtcTimestamp
from research.normalization.models import Period

QUALITY_VERSION: Final = "1.5.1"
type Severity = Literal["info", "warning", "critical"]
type CheckStatus = Literal["passed", "failed", "not_assessable", "not_comparable"]
type ComponentName = Literal["completeness", "sources", "freshness", "reconciliation", "history"]
type FilerStatus = Literal["large_accelerated", "accelerated", "non_accelerated", "unknown"]
type Measurements = tuple[tuple[str, ExactDecimal | str | None], ...]
Fraction = Annotated[ExactDecimal, Field(ge=0, le=1)]
Score = Annotated[ExactDecimal, Field(ge=0, le=100)]
PositiveInt = Annotated[int, Field(strict=True, gt=0)]


class QualityModel(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        validate_default=True,
        json_schema_extra={"x-quality-version": QUALITY_VERSION},
    )


class QualityConfig(QualityModel):
    version: Literal["1.5.0", "1.5.1"] = QUALITY_VERSION
    balance_tolerance: Fraction = Decimal("0.005")
    quarter_tolerance: Fraction = Decimal("0.005")
    source_tolerance: Fraction = Decimal("0.01")
    outlier_factor: Annotated[ExactDecimal, Field(gt=1)] = Decimal("10")
    shares_jump_fraction: Annotated[ExactDecimal, Field(gt=0)] = Decimal("0.5")
    expected_currency: Text = "USD"
    capex_convention: Literal["positive_outflow", "negative_outflow"] = "positive_outflow"
    nonnegative_metrics: tuple[Text, ...] = (
        "revenue",
        "assets",
        "shares_outstanding",
        "weighted_shares_diluted",
    )
    stable_sign_metrics: tuple[Text, ...] = (
        "revenue",
        "assets",
        "shares_outstanding",
        "weighted_shares_diluted",
        "capex",
    )
    critical_inputs: tuple[tuple[Text, tuple[Text, ...]], ...] = (
        (
            "general",
            ("revenue", "net_income", "cfo", "capex", "shares_outstanding", "equity", "assets"),
        ),
    )
    weights: tuple[tuple[ComponentName, PositiveInt], ...] = (
        ("completeness", 30),
        ("sources", 25),
        ("freshness", 20),
        ("reconciliation", 15),
        ("history", 10),
    )
    provider_scores: tuple[tuple[Text, Score], ...] = (
        ("sec", Decimal("100")),
        ("ir", Decimal("100")),
        ("yfinance", Decimal("50")),
        ("manual", Decimal("50")),
    )
    history_years: PositiveInt = 10
    critical_basis: Literal["annual", "latest", "ttm"] = "annual"
    block_historical_critical: bool = False
    quarter_xbrl_start: date = date(2009, 6, 15)
    temporary_equity_tags: tuple[Text, ...] = (
        "TemporaryEquityRedemptionValue",
        "TemporaryEquityCarryingAmountAttributableToParent",
        "RedeemableNoncontrollingInterestEquityCarryingAmount",
    )
    annual_interval_min_days: PositiveInt = 350
    annual_interval_max_days: PositiveInt = 380
    filer_status: FilerStatus = "unknown"
    filing_deadlines: tuple[tuple[FilerStatus, PositiveInt, PositiveInt], ...] = (
        ("large_accelerated", 40, 60),
        ("accelerated", 40, 75),
        ("non_accelerated", 45, 90),
        ("unknown", 45, 90),
    )
    price_gap_days: Annotated[int, Field(strict=True, ge=0)] = 5
    price_jump_fraction: Annotated[ExactDecimal, Field(gt=0)] = Decimal("0.5")

    @model_validator(mode="after")
    def unique_configuration(self) -> Self:
        if self.annual_interval_min_days > self.annual_interval_max_days:
            raise ValueError("Invalid annual interval")
        names = [name for name, _ in self.weights]
        if set(names) != {"completeness", "sources", "freshness", "reconciliation", "history"}:
            raise ValueError("All five quality weights required")
        if len(names) != 5 or sum(weight for _, weight in self.weights) != 100:
            raise ValueError("Unique quality weights must sum to 100")
        for entries in (self.critical_inputs, self.provider_scores, self.filing_deadlines):
            if len({entry[0] for entry in entries}) != len(entries):
                raise ValueError("Duplicate configuration key")
        if {entry[0] for entry in self.filing_deadlines} != {
            "large_accelerated",
            "accelerated",
            "non_accelerated",
            "unknown",
        }:
            raise ValueError("Deadlines required for every filer status")
        if any(
            not metrics or len(set(metrics)) != len(metrics) for _, metrics in self.critical_inputs
        ):
            raise ValueError("Nonempty unique critical metric lists required")
        return self


class Finding(QualityModel):
    rule_id: Text
    severity: Severity
    status: CheckStatus
    metric: Text
    period: Period
    measured: Measurements = ()
    tolerance: ExactDecimal | None = None
    reason: Text
    provenance: tuple[Provenance, ...] = ()
    affected_periods: tuple[Period, ...] = ()


class Component(QualityModel):
    name: ComponentName
    score: Score | None
    weight: PositiveInt
    effective_weight: Fraction
    formula: Text
    inputs: Measurements
    reason: Text


class FilingExpectation(QualityModel):
    period_end: date
    form: Literal["10-Q", "10-K"]
    filed_at: UtcTimestamp | None = None
    basis: Text = "explicit_schedule"


class ScheduleConfig(QualityModel):
    """Derived filing schedule (M2.13).

    ``match_window_days``: an observed 10-Q/10-K period end within +/- this many calendar
    days of the projected end satisfies the expectation. 14 days covers the extra week of a
    53-week year (7 days) plus the at most +/-3..6 day offset of 52/53-week or weekday
    quarter ends from calendar month ends, while staying far below half a quarter
    (PeriodWindows.q_min 75 days / 2), so consecutive quarters cannot compete for a fact.
    """

    match_window_days: Annotated[int, Field(strict=True, ge=1, le=37)] = 14
    weekly_quarter_days: Annotated[int, Field(strict=True, ge=84, le=98)] = 91


class SecondaryValue(QualityModel):
    metric: Text
    period: Period
    value: ExactDecimal
    unit: Text
    comparable: bool
    definition: Text
    provenance: Provenance


class SecondarySource(Protocol):
    """Optional offline adapter; definition comparability must be stated by the adapter."""

    def values(self, company_id: str, as_of: datetime) -> tuple[SecondaryValue, ...]: ...


class QualityResult(QualityModel):
    quality_version: Literal["1.5.0", "1.5.1"] = QUALITY_VERSION
    company_id: Text | None
    as_of: UtcTimestamp
    module: Text
    config: QualityConfig
    weights_validated: Literal[False] = False
    score: Score | None
    coverage: Score
    components: tuple[Component, ...]
    findings: tuple[Finding, ...]
    valuation_blocked: bool
    blocking_reasons: tuple[Text, ...]
