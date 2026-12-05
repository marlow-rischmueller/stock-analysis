"""Pure, offline XBRL normalization; domain contracts stay at 1.0.0."""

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
    "classify_period",
    "load_mapping",
    "normalize",
]
