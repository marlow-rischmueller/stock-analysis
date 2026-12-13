"""Typed, immutable result of the read service (M2.19)."""

from datetime import date
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict

from research.domain import PriceBasis
from research.domain.models import UtcTimestamp
from research.quality import QualityResult

SERVICE_VERSION: Final = "1.0.3"
type IdentityKind = Literal["issuer_cik_link", "company_link", "history_continuity"]


class ServiceModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Versions(ServiceModel):
    service: str
    normalization: str
    quality: str
    history: str


class IdentityRef(ServiceModel):
    """Identity entry used without capture time: kind and its identifying values."""

    kind: IdentityKind
    key: tuple[str, ...]


class SegmentView(ServiceModel):
    issuer_id: str
    cik: str
    valid_from: date
    valid_to: date | None
    boundary: str
    reason: str | None
    gap_days: int


class SeriesView(ServiceModel):
    series: int
    series_id: str
    current: bool
    ciks: tuple[str, ...]
    fact_count: int
    segments: tuple[SegmentView, ...]


class CompanyOverview(ServiceModel):
    """Data basis and current data quality of one company as known at ``as_of``.

    ``quality`` evaluates only the current (youngest) series (E102); ``None`` with
    ``quality_note`` when there is none. ``lookback_risk``/``recorded_unknown``: identity
    entries without capture time were used (approximation, F21/F25).
    """

    service_version: Literal["1.0.1", "1.0.2", "1.0.3"] = SERVICE_VERSION
    company_id: str
    as_of: UtcTimestamp
    versions: Versions
    identity_basis: Literal["issuer_cik_links", "company_master"]
    series: tuple[SeriesView, ...]
    unassigned_fact_count: int
    lookback_risk: bool
    recorded_unknown: tuple[IdentityRef, ...]
    security_id: str | None
    security_note: Literal["no_security", "multiple_securities"] | None
    price_basis: PriceBasis
    price_count: int
    action_count: int
    schedule_note: str | None
    quality: QualityResult | None
    quality_note: Literal["no_cik_section_at_as_of"] | None
