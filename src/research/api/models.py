"""Versioned response contract of the local API (own models, never storage rows)."""

from datetime import date
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict

API_CONTRACT_VERSION = "1.1.0"


class Response(BaseModel):
    """Closed, immutable base; every field is always present (nullable, never omitted)."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class HealthResponse(Response):
    status: Literal["ok"]
    contract_version: str
    software_version: str


class CompanyResponse(Response):
    id: str
    name: str
    cik: str
    reporting_currency: str
    lei: str | None
    sector: str | None


class CompaniesResponse(Response):
    items: list[CompanyResponse]


class ProvenanceResponse(Response):
    snapshot_id: str
    provider: str
    original_field: str
    retrieved_at: AwareDatetime
    accession: str | None
    filed_at: AwareDatetime | None


class FactResponse(Response):
    company_id: str
    taxonomy: str
    concept: str
    value: str | None  # exact decimal as fixed-notation string, null when missing
    missing_reason: str | None
    unit: str
    currency: str | None
    period_start: date | None
    period_end: date
    fiscal_year: int
    fiscal_period: str
    form: str
    accession: str
    filed_at: AwareDatetime
    provenance: ProvenanceResponse


class FactsResponse(Response):
    company_id: str
    as_of: AwareDatetime
    items: list[FactResponse]


class IrSourceResponse(Response):
    company_id: str
    url: str
    kind: str
    status: str
    origin: str
    origin_reference: str | None
    valid_from: date
    valid_to: date | None
    verified_at: AwareDatetime | None
    verified_by: str | None
    note: str | None
    recorded_at: AwareDatetime
    mode: str
    retroactive: bool


class IrCoverageResponse(Response):
    company_id: str
    day: date
    status: str
    source_count: int
    mode: str
    retroactive_count: int
    retroactively_removed_count: int


class IrSourcesResponse(Response):
    company_id: str
    day: date
    mode: str
    coverage: IrCoverageResponse
    items: list[IrSourceResponse]


class JobResponse(Response):
    id: str
    kind: str
    key: str
    company_id: str
    provider: str
    priority: int
    next_run: AwareDatetime
    trigger: str
    status: str
    attempts: int
    last_attempt: AwareDatetime | None
    last_success: AwareDatetime | None
    error: str | None


class JobsResponse(Response):
    items: list[JobResponse]


class JobStatusResponse(Response):
    kind: str
    key: str
    status: str | None
    last_attempt: AwareDatetime | None
    last_success: AwareDatetime | None
    next_run: AwareDatetime | None
    error: str | None


class MassIntakeResponse(Response):
    approved: bool
    changed_at: AwareDatetime | None


class SecurityResponse(Response):
    id: str
    company_id: str
    share_class: str
    trading_currency: str
    isin: str | None
    mic: str | None


class SecuritiesResponse(Response):
    company_id: str
    items: list[SecurityResponse]


class PriceResponse(Response):
    security_id: str
    trading_day: date
    open: str | None  # exact decimal as fixed-notation string
    high: str | None
    low: str | None
    close: str | None
    volume: int | None
    price_basis: str
    currency: str
    delayed: bool
    provenance: ProvenanceResponse


class PricesResponse(Response):
    security_id: str
    basis: str
    as_of: AwareDatetime
    from_day: date | None
    to_day: date | None
    items: list[PriceResponse]


class VersionsResponse(Response):
    service: str
    normalization: str
    quality: str
    history: str


class IdentityRefResponse(Response):
    kind: str
    key: list[str]


class SegmentResponse(Response):
    issuer_id: str
    cik: str
    valid_from: date
    valid_to: date | None
    boundary: str
    reason: str | None
    gap_days: int


class SeriesResponse(Response):
    series: int
    series_id: str
    current: bool
    ciks: list[str]
    fact_count: int
    segments: list[SegmentResponse]


class PeriodResponse(Response):
    kind: str
    start: date | None
    end: date | None
    fiscal_year: int | None
    quarter: int | None
    calendar_issue: str | None


class MeasurementResponse(Response):
    key: str
    value: str | None  # decimals as fixed-notation string


class FindingResponse(Response):
    rule_id: str
    severity: str
    status: str
    metric: str
    period: PeriodResponse
    measured: list[MeasurementResponse]
    tolerance: str | None
    reason: str
    provenance: list[ProvenanceResponse]
    affected_periods: list[PeriodResponse]


class ComponentResponse(Response):
    name: str
    score: str | None
    weight: int
    effective_weight: str
    formula: str
    inputs: list[MeasurementResponse]
    reason: str


class QualityAssessmentResponse(Response):
    quality_version: str
    score: str | None
    coverage: str
    weights_validated: bool
    valuation_blocked: bool
    blocking_reasons: list[str]
    components: list[ComponentResponse]
    findings: list[FindingResponse]


class QualityResponse(Response):
    company_id: str
    as_of: AwareDatetime
    versions: VersionsResponse
    identity_basis: str
    lookback_risk: bool
    recorded_unknown: list[IdentityRefResponse]
    series: list[SeriesResponse]
    unassigned_fact_count: int
    security_id: str | None
    security_note: str | None
    price_basis: str
    price_count: int
    action_count: int
    schedule_note: str | None
    quality: QualityAssessmentResponse | None
    quality_note: str | None


class ErrorDetail(Response):
    code: str
    message: str


class ErrorResponse(Response):
    error: ErrorDetail
