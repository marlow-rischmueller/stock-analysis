"""App factory: thin read layer over injected services (no logic, no SQL, no formulas)."""

import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from importlib import metadata
from typing import Annotated, Protocol
from urllib.parse import urlsplit

from fastapi import APIRouter, FastAPI, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime
from starlette.exceptions import HTTPException as StarletteHTTPException

from research.domain import Company, FinancialFact, MissingValue
from research.ir import IrCoverage, IrQueryMode, IrSourceOnDay
from research.jobs import Job, JobStatus, JobType, MassIntakeStatus
from research.storage import Repository

from .models import (
    API_CONTRACT_VERSION,
    CompaniesResponse,
    CompanyResponse,
    ErrorDetail,
    ErrorResponse,
    FactResponse,
    FactsResponse,
    HealthResponse,
    IrCoverageResponse,
    IrSourceResponse,
    IrSourcesResponse,
    JobResponse,
    JobsResponse,
    JobStatusResponse,
    MassIntakeResponse,
    ProvenanceResponse,
)

PREFIX = "/api/v1"
CONTRACT_HEADER = "X-API-Contract-Version"
CSRF_HEADER = "X-Requested-With"
_HOST = re.compile(r"(127\.0\.0\.1|localhost|\[::1\])(?::([0-9]{1,5}))?", re.ASCII)
_ORIGIN_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_log = logging.getLogger(__name__)


class JobsPort(Protocol):
    def jobs(self) -> tuple[Job, ...]: ...
    def status(self, kind: JobType | str, key: str) -> JobStatus: ...
    def mass_intake(self) -> MassIntakeStatus: ...
    def approve_mass_intake(self, now: datetime) -> None: ...
    def revoke_mass_intake(self, now: datetime) -> None: ...


class IrPort(Protocol):
    def active_sources(
        self,
        company_id: str,
        day: date,
        *,
        include_unverified: bool = False,
        mode: IrQueryMode = IrQueryMode.AS_KNOWN_AT,
    ) -> tuple[IrSourceOnDay, ...]: ...
    def coverage(
        self, company_id: str, day: date, *, mode: IrQueryMode = IrQueryMode.AS_KNOWN_AT
    ) -> IrCoverage: ...


@dataclass(frozen=True)
class Services:
    """Injected dependencies; the app owns no global state."""

    repository: Repository
    jobs: JobsPort
    ir: IrPort
    clock: Callable[[], datetime]


def _software_version() -> str:
    try:
        return metadata.version("research")
    except metadata.PackageNotFoundError:
        return "0.0.0+unknown"


def _error(status: int, code: str, message: str) -> JSONResponse:
    body = ErrorResponse(error=ErrorDetail(code=code, message=message))
    return JSONResponse(
        body.model_dump(mode="json"),
        status_code=status,
        headers={CONTRACT_HEADER: API_CONTRACT_VERSION},
    )


def _host_allowed(header: str) -> bool:
    match = _HOST.fullmatch(header.lower())
    return match is not None and (match.group(2) is None or int(match.group(2)) <= 65535)


def _origin_allowed(origin: str) -> bool:
    try:
        return urlsplit(origin).hostname in _ORIGIN_HOSTS
    except ValueError:
        return False


def _guard_post(request: Request) -> JSONResponse | None:
    """CSRF guard: a custom header cannot be set by browser forms or cross-origin simple requests
    (CORS is off, so no preflight succeeds); a body must be JSON."""
    origin = request.headers.get("origin")
    if not request.headers.get(CSRF_HEADER) or (origin is not None and not _origin_allowed(origin)):
        return _error(403, "csrf_rejected", "Request rejected.")
    has_body = request.headers.get("content-length", "0") != "0" or (
        "transfer-encoding" in request.headers
    )
    media = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if has_body and media != "application/json":
        return _error(415, "unsupported_media_type", "Unsupported media type.")
    return None


def _decimal(value: Decimal) -> str:
    return format(value, "f")  # fixed notation, never float or exponent form


def _fact(fact: FinancialFact) -> FactResponse:
    p = fact.provenance
    return FactResponse(
        company_id=fact.company_id,
        taxonomy=fact.taxonomy,
        concept=fact.concept,
        value=None if isinstance(fact.value, MissingValue) else _decimal(fact.value),
        missing_reason=fact.value.reason if isinstance(fact.value, MissingValue) else None,
        unit=fact.unit,
        currency=fact.currency,
        period_start=fact.period_start,
        period_end=fact.period_end,
        fiscal_year=fact.fiscal_year,
        fiscal_period=fact.fiscal_period,
        form=fact.form,
        accession=fact.accession,
        filed_at=fact.filed_at,
        provenance=ProvenanceResponse(
            snapshot_id=p.snapshot_id,
            provider=str(p.provider),
            original_field=p.original_field,
            retrieved_at=p.retrieved_at,
            accession=p.accession,
            filed_at=p.filed_at,
        ),
    )


def _company(company: Company) -> CompanyResponse:
    return CompanyResponse(
        id=company.id,
        name=company.name,
        cik=company.cik,
        reporting_currency=company.reporting_currency,
        lei=company.lei,
        sector=company.sector,
    )


def _ir_source(source: IrSourceOnDay) -> IrSourceResponse:
    return IrSourceResponse(
        company_id=source.company_id,
        url=source.url,
        kind=source.kind,
        status=source.status,
        origin=source.origin,
        origin_reference=source.origin_reference,
        valid_from=source.valid_from,
        valid_to=source.valid_to,
        verified_at=source.verified_at,
        verified_by=source.verified_by,
        note=source.note,
        recorded_at=source.recorded_at,
        mode=str(source.mode),
        retroactive=source.retroactive,
    )


def _coverage(coverage: IrCoverage) -> IrCoverageResponse:
    return IrCoverageResponse(
        company_id=coverage.company_id,
        day=coverage.day,
        status=str(coverage.status),
        source_count=coverage.source_count,
        mode=str(coverage.mode),
        retroactive_count=coverage.retroactive_count,
        retroactively_removed_count=coverage.retroactively_removed_count,
    )


def _job(job: Job) -> JobResponse:
    return JobResponse(
        id=job.id,
        kind=str(job.kind),
        key=job.key,
        company_id=job.company_id,
        provider=job.provider,
        priority=job.priority,
        next_run=job.next_run,
        trigger=job.trigger,
        status=job.status,
        attempts=job.attempts,
        last_attempt=job.last_attempt,
        last_success=job.last_success,
        error=str(job.error) if job.error else None,
    )


def _mass_intake(status: MassIntakeStatus) -> MassIntakeResponse:
    return MassIntakeResponse(approved=status.approved, changed_at=status.changed_at)


class CompanyNotFound(Exception):
    """Mapped to a generic 404; carries no identifier."""


def _utc_now(services: Services) -> datetime:
    return services.clock().astimezone(UTC)


def _router(services: Services) -> APIRouter:
    router = APIRouter(prefix=PREFIX, responses={422: {"model": ErrorResponse}})

    def known(company_id: str) -> None:
        if all(c.id != company_id for c in services.repository.companies()):
            raise CompanyNotFound

    @router.get("/health")
    def health() -> HealthResponse:
        return HealthResponse(
            status="ok",
            contract_version=API_CONTRACT_VERSION,
            software_version=_software_version(),
        )

    @router.get("/companies")
    def companies() -> CompaniesResponse:
        return CompaniesResponse(items=[_company(c) for c in services.repository.companies()])

    @router.get("/companies/{company_id}", responses={404: {"model": ErrorResponse}})
    def company(company_id: str) -> CompanyResponse:
        for item in services.repository.companies():
            if item.id == company_id:
                return _company(item)
        raise CompanyNotFound

    @router.get("/companies/{company_id}/facts", responses={404: {"model": ErrorResponse}})
    def facts(
        company_id: str,
        concept: str | None = None,
        as_of: AwareDatetime | None = None,
    ) -> FactsResponse:
        known(company_id)
        # Contract 1.0.0 has no revision history: always the point-in-time view (default: now, UTC).
        chosen = as_of if as_of is not None else _utc_now(services)
        rows = services.repository.facts_as_of(
            company_id, chosen, None if concept is None else [concept]
        )
        return FactsResponse(company_id=company_id, as_of=chosen, items=[_fact(f) for f in rows])

    @router.get("/companies/{company_id}/ir-sources", responses={404: {"model": ErrorResponse}})
    def ir_sources(
        company_id: str,
        day: date | None = None,
        mode: IrQueryMode = IrQueryMode.AS_KNOWN_AT,
        include_unverified: bool = False,
    ) -> IrSourcesResponse:
        known(company_id)
        chosen = day or _utc_now(services).date()
        items = services.ir.active_sources(
            company_id, chosen, include_unverified=include_unverified, mode=mode
        )
        coverage = services.ir.coverage(company_id, chosen, mode=mode)
        return IrSourcesResponse(
            company_id=company_id,
            day=chosen,
            mode=str(mode),
            coverage=_coverage(coverage),
            items=[_ir_source(s) for s in items],
        )

    @router.get("/jobs")
    def jobs() -> JobsResponse:
        return JobsResponse(items=[_job(j) for j in services.jobs.jobs()])

    @router.get("/jobs/status")
    def job_status(
        kind: Annotated[JobType, Query()], key: Annotated[str, Query(min_length=1)]
    ) -> JobStatusResponse:
        status = services.jobs.status(kind, key)
        return JobStatusResponse(
            kind=str(status.kind),
            key=status.key,
            status=status.status,
            last_attempt=status.last_attempt,
            last_success=status.last_success,
            next_run=status.next_run,
            error=str(status.error) if status.error else None,
        )

    @router.get("/mass-intake")
    def mass_intake() -> MassIntakeResponse:
        return _mass_intake(services.jobs.mass_intake())

    @router.post("/mass-intake/approve")
    def approve() -> MassIntakeResponse:
        services.jobs.approve_mass_intake(services.clock())
        return _mass_intake(services.jobs.mass_intake())

    @router.post("/mass-intake/revoke")
    def revoke() -> MassIntakeResponse:
        services.jobs.revoke_mass_intake(services.clock())
        return _mass_intake(services.jobs.mass_intake())

    return router


def create_app(services: Services) -> FastAPI:
    app = FastAPI(
        title="Research API",
        version=API_CONTRACT_VERSION,
        openapi_url=f"{PREFIX}/openapi.json",
        docs_url=None,
        redoc_url=None,
    )
    app.include_router(_router(services))

    @app.middleware("http")
    async def guard(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if not _host_allowed(request.headers.get("host", "")):
            return _error(400, "invalid_host", "Host not allowed.")
        if request.method not in _SAFE_METHODS and (rejected := _guard_post(request)):
            return rejected
        try:
            response = await call_next(request)
        except Exception:
            _log.error("Unhandled API error.")  # no exception text: may hold paths or secrets
            return _error(500, "internal_error", "Internal error.")
        response.headers[CONTRACT_HEADER] = API_CONTRACT_VERSION
        return response

    @app.exception_handler(CompanyNotFound)
    async def company_not_found(request: Request, exc: CompanyNotFound) -> JSONResponse:
        return _error(404, "company_not_found", "Company not found.")

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _error(422, "invalid_request", "Invalid request parameters.")

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        codes = {
            404: ("not_found", "Not found."),
            405: ("method_not_allowed", "Method not allowed."),
        }
        code, message = codes.get(exc.status_code, ("http_error", "Request failed."))
        return _error(exc.status_code, code, message)

    return app
