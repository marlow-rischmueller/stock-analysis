"""Pure, offline XBRL normalization; domain contracts see ``research.domain.CONTRACT_VERSION``."""

from .engine import load_mapping, normalize
from .models import (
    NORMALIZATION_VERSION,
    Mapping,
    MetricMapping,
    MetricResult,
    NormalizationConfig,
    NormalizationResult,
    NormalizedValue,
    Period,
    PeriodWindows,
    SectorProfile,
    ShareClassCheck,
)
from .periods import classify_period

__all__ = [
    "NORMALIZATION_VERSION",
    "Mapping",
    "MetricMapping",
    "MetricResult",
    "NormalizationConfig",
    "NormalizationResult",
    "NormalizedValue",
    "Period",
    "PeriodWindows",
    "SectorProfile",
    "ShareClassCheck",
    "classify_period",
    "load_mapping",
    "normalize",
]
