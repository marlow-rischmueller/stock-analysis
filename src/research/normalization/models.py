"""Immutable normalization v1 contracts, separate from persisted domain contracts."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from research.domain import FinancialFact
from research.domain.models import ExactDecimal, Text, UtcTimestamp
from research.shares import EconomicShareCount

NORMALIZATION_VERSION: Final = "1.1.1"
type NormalizationVersion = Literal["1.0.0", "1.1.0", "1.1.1"]
type ShareClassOutcome = Literal[
    "applied",
    "applied_single_class_reported",
    "reported_within_tolerance",
    "blocked_mismatch",
    "conflict",
    "not_assessable",
]
SHARE_CLASS_METHOD: Final = "economic_share_classes"
type Status = Literal["reported", "derived", "not_applicable", "not_reported"]
type PeriodKind = Literal["Q", "H1", "9M", "FY", "instant", "TTM", "other"]
type UnitType = Literal["monetary", "per_share", "shares", "pure"]
type CalendarIssue = Literal["ambiguous_fiscal_year", "fiscal_year_change"]
PositiveInt = Annotated[int, Field(strict=True, gt=0)]


class NormalizationModel(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        validate_default=True,
        json_schema_extra={"x-normalization-version": NORMALIZATION_VERSION},
    )


class PeriodWindows(NormalizationModel):
    q_min: PositiveInt = 75
    q_max: PositiveInt = 105
    h1_min: PositiveInt = 160
    h1_max: PositiveInt = 200
    m9_min: PositiveInt = 250
    m9_max: PositiveInt = 290
    fy_min: PositiveInt = 350
    fy_max: PositiveInt = 380

    @model_validator(mode="after")
    def ordered_windows(self) -> Self:
        values = list(self.model_dump().values())
        if values != sorted(set(values)):
            raise ValueError("Period windows must be positive, ordered and disjoint")
        return self


class MetricMapping(NormalizationModel):
    metric: Text
    tags: tuple[Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]+:[A-Za-z0-9_]+$")], ...]
    unit_type: UnitType
    period_type: Literal["duration", "instant"]

    @model_validator(mode="after")
    def unique_tags(self) -> Self:
        if not self.tags or len(set(self.tags)) != len(self.tags):
            raise ValueError("A metric needs a nonempty ordered unique tag chain")
        return self

    @property
    def unit(self) -> str:
        return {"monetary": "USD", "per_share": "USD/shares", "shares": "shares", "pure": "pure"}[
            self.unit_type
        ]


class Mapping(NormalizationModel):
    version: Literal["1.0.0", "1.1.0"]
    sources: tuple[Text, ...]
    metrics: tuple[MetricMapping, ...]

    @model_validator(mode="after")
    def unique_metrics(self) -> Self:
        names = [m.metric for m in self.metrics]
        if not names or len(set(names)) != len(names):
            raise ValueError("Metric identifiers must be unique")
        return self


class SectorProfile(NormalizationModel):
    name: Text
    sic_ranges: tuple[tuple[PositiveInt, PositiveInt], ...]
    not_applicable: tuple[Text, ...]

    @model_validator(mode="after")
    def valid_ranges(self) -> Self:
        if any(start > end or end > 9999 for start, end in self.sic_ranges):
            raise ValueError("Invalid SIC range")
        return self


_SECTOR_METRICS = (
    "operating_income",
    "capex",
    "gross_profit",
    "current_assets",
    "current_liabilities",
)
DEFAULT_PROFILES = (
    SectorProfile(
        name="bank", sic_ranges=((6020, 6029), (6035, 6036)), not_applicable=_SECTOR_METRICS
    ),
    SectorProfile(name="reit", sic_ranges=((6798, 6798),), not_applicable=_SECTOR_METRICS),
    SectorProfile(name="insurer", sic_ranges=((6311, 6399),), not_applicable=_SECTOR_METRICS),
)


class NormalizationConfig(NormalizationModel):
    version: NormalizationVersion = NORMALIZATION_VERSION
    windows: PeriodWindows = PeriodWindows()
    derive_liabilities: bool = True
    derive_gross_profit: bool = True
    derive_equity: bool = True
    noncontrolling_interest_tags: tuple[Text, ...] = (
        "us-gaap:MinorityInterest",
        "us-gaap:StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
        "us-gaap:NetIncomeLossAttributableToNoncontrollingInterest",
        "us-gaap:ComprehensiveIncomeNetOfTaxAttributableToNoncontrollingInterest",
        "us-gaap:RedeemableNoncontrollingInterestEquityCarryingAmount",
    )
    sector_profiles: tuple[SectorProfile, ...] = DEFAULT_PROFILES
    fiscal_projection_years: Annotated[int, Field(strict=True, ge=0, le=2)] = 1
    fiscal_year_january_cutoff_day: Annotated[int, Field(strict=True, ge=0, le=31)] = 7
    # M2.15b2: relative tolerance |reported - economic| <= economic * tolerance (inclusive)
    # between a classless companyfacts total and the evidenced class value of the same instant.
    share_class_tolerance: Annotated[ExactDecimal, Field(ge=0, le=1)] = Decimal("0.005")

    @model_validator(mode="after")
    def disjoint_profiles(self) -> Self:
        occupied: set[int] = set()
        for profile in self.sector_profiles:
            for start, end in profile.sic_ranges:
                codes = set(range(start, end + 1))
                if codes & occupied:
                    raise ValueError("SIC profiles must not overlap")
                occupied.update(codes)
        return self


class Period(NormalizationModel):
    kind: PeriodKind
    start: date | None = None
    end: date | None = None
    fiscal_year: PositiveInt | None = None
    quarter: Annotated[int, Field(strict=True, ge=1, le=4)] | None = None
    calendar_issue: CalendarIssue | None = None

    @model_validator(mode="after")
    def valid_interval(self) -> Self:
        if self.start is not None and (self.end is None or self.start > self.end):
            raise ValueError("Invalid normalized period")
        if self.quarter is not None and self.kind != "Q":
            raise ValueError("Quarter numbers belong to discrete quarters")
        if self.calendar_issue is not None and (
            self.fiscal_year is not None or self.quarter is not None
        ):
            raise ValueError("Uncertain calendars cannot assign fiscal years or quarters")
        return self


class NormalizedValue(NormalizationModel):
    metric: Text
    period: Period
    unit: Text
    status: Status
    value: ExactDecimal | None = None
    reason: Text | None = None
    method: Literal["reported", "derived", "economic_share_classes"] | None = None
    formula: Text | None = None
    selected_tags: tuple[Text, ...] = ()
    inputs: tuple[FinancialFact, ...] = ()
    assumptions: tuple[Text, ...] = ()
    share_classes: EconomicShareCount | None = None

    @model_validator(mode="after")
    def consistent_value(self) -> Self:
        classes = self.method == SHARE_CLASS_METHOD
        if classes != (self.share_classes is not None):
            raise ValueError("Class-based values require exactly their economic share count")
        if classes:
            assert self.share_classes is not None
            if (
                self.status != "derived"
                or self.unit != "shares"
                or self.inputs
                or self.share_classes.status != "ok"
                or self.share_classes.accession is None
                or self.value != self.share_classes.value
                or self.period.end != self.share_classes.instant
            ):
                raise ValueError("Class-based values are derived shares of one ok economic count")
        elif self.status in {"reported", "derived"}:
            if self.value is None or self.method != self.status or not self.inputs:
                raise ValueError("Present values require a method and source facts")
            if not self.selected_tags or self.reason is not None:
                raise ValueError("Present values require selected tags and no missing reason")
            if self.status == "derived" and not self.formula:
                raise ValueError("Derived values require a formula")
        elif self.value is not None or not self.reason or self.method is not None:
            raise ValueError("Missing values require a reason and no numeric value or method")
        return self


class MetricResult(NormalizationModel):
    metric: Text
    status: Status
    values: tuple[NormalizedValue, ...]
    ttm: NormalizedValue


class ShareClassCheck(NormalizationModel):
    """Application of one economic share count (M2.15b2): outcome, the classless companyfacts
    value of the same instant (if any), relative deviation and tolerance, explanation."""

    outcome: ShareClassOutcome
    economic: EconomicShareCount
    reported: NormalizedValue | None = None
    deviation: ExactDecimal | None = None
    tolerance: ExactDecimal
    reason: Text


class NormalizationResult(NormalizationModel):
    normalization_version: NormalizationVersion = NORMALIZATION_VERSION
    mapping: Mapping
    config: NormalizationConfig
    as_of: UtcTimestamp
    company_id: Text | None
    sic: Annotated[int, Field(strict=True, ge=1, le=9999)] | None
    sector_profile: Text | None
    metrics: tuple[MetricResult, ...]
    share_class_checks: tuple[ShareClassCheck, ...] = ()
