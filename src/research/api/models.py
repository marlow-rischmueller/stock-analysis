"""Versioned response contract of the local API (own models, never storage rows)."""

from datetime import date
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict

API_CONTRACT_VERSION = "1.0.0"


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
    as_of: AwareDatetime | None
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


class ErrorDetail(Response):
    code: str
    message: str


class ErrorResponse(Response):
    error: ErrorDetail
