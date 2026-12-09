"""Versioned immutable job contracts; errors are closed codes, never messages."""

from datetime import date, time
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

JOBS_VERSION: Literal["1.0"] = "1.0"
TEST_TICKERS = frozenset(
    {
        "MSFT",
        "AAPL",
        "GOOGL",
        "AMZN",
        "NVDA",
        "KO",
        "COST",
        "CAT",
        "XOM",
        "JNJ",
        "V",
        "F",
        "CRM",
        "BRK-B",
        "JPM",
        "O",
    }
)


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class JobType(StrEnum):
    PRICES = "prices"
    CORPORATE_ACTIONS = "corporate_actions"
    SEC_SUBMISSIONS = "sec_submissions"
    SEC_COMPANYFACTS = "sec_companyfacts"
    DOCUMENTS = "documents"
    AI_ANALYSIS = "ai_analysis"
    VALUATION_PRICE_DRIVEN = "valuation_price_driven"
    VALUATION_MANUAL = "valuation_manual"


class ErrorClass(StrEnum):
    TRANSIENT = "transient"
    UNEXPECTED = "unexpected"
    FORBIDDEN = "forbidden"
    CONTRACT = "contract"
    MISSING_APPROVAL = "missing_approval"
    PROVIDER_CIRCUIT = "provider_circuit"
    INTERRUPTED = "interrupted"
    DAILY_LIMIT = "daily_limit"
    MISSING_HANDLER = "missing_handler"


class JobRequest(Frozen):
    version: Literal["1.0"] = JOBS_VERSION
    kind: JobType
    key: str = Field(min_length=1)
    company_id: str = Field(min_length=1)
    provider: str = Field(min_length=1)
    priority: int = 0
    next_run: AwareDatetime
    trigger: Literal["schedule", "catch_up", "manual", "data_change"] = "schedule"


class Job(JobRequest):
    id: str
    status: Literal["queued", "running", "succeeded", "failed", "blocked", "cancelled"]
    attempts: int = Field(default=0, ge=0)
    last_attempt: AwareDatetime | None = None
    last_success: AwareDatetime | None = None
    error: ErrorClass | None = None

    @property
    def reason(self) -> str | None:
        return "Freigabe fehlt" if self.error == ErrorClass.MISSING_APPROVAL else self.error


class Company(Frozen):
    id: str = Field(min_length=1)
    ticker: str
    download: bool = False
    ai: bool = False
    watchlist: bool = False


class ApprovalStatus(Frozen):
    company: Company
    test_listed: bool
    download_allowed: bool
    ai_allowed: bool


class Result(Frozen):
    error: ErrorClass | None = None


class JobsConfig(Frozen):
    max_attempts: int = Field(default=3, ge=1, le=100)
    backoff_seconds: int = Field(default=60, ge=1)
    max_backoff_seconds: int = Field(default=3600, ge=1)
    provider_limit: int = Field(default=1, ge=1)
    provider_limits: tuple[tuple[str, Annotated[int, Field(ge=1)]], ...] = ()
    max_unapproved_companies: int = Field(default=16, ge=0)
    test_tickers: frozenset[str] = TEST_TICKERS
    market_close: time = time(16, 5)
    holidays: frozenset[date] = frozenset()
    prices_market_schedule: bool = True
    corporate_actions_seconds: int = Field(default=86400, ge=1)
    sec_submissions_seconds: int = Field(default=3600, ge=1)

    @field_validator("market_close")
    @classmethod
    def local_market_time(cls, value: time) -> time:
        if value.tzinfo is not None:
            raise ValueError("market close must be a local time without timezone")
        return value

    def limit(self, provider: str) -> int:
        return dict(self.provider_limits).get(provider, self.provider_limit)


class Schedule(Frozen):
    request: JobRequest
    interval_seconds: int | None = Field(default=None, ge=1)
    market: bool = False


class JobStatus(Frozen):
    kind: JobType
    key: str
    status: str | None = None
    last_attempt: AwareDatetime | None = None
    last_success: AwareDatetime | None = None
    next_run: AwareDatetime | None = None
    error: ErrorClass | None = None


class MassIntakeStatus(Frozen):
    approved: bool = False
    changed_at: AwareDatetime | None = None


class MassIntakeError(ValueError):
    """Explicit mass intake approval is required; no partial enqueue."""


DEFAULT_CONFIG = JobsConfig()
