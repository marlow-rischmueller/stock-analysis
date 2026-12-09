"""M2.15a: share counts per share class from iXBRL and evidenced economic equivalence.

Pure functions and frozen contracts; no persistence, network or configuration access."""

from .economic import economic_share_count
from .ixbrl import parse_share_class_counts
from .models import (
    BLOCKING_CLASS_STATUSES,
    CLASS_AXIS,
    DEFAULT_CONCEPTS,
    SHARES_VERSION,
    EconomicInput,
    EconomicShareCount,
    EconomicWarning,
    ShareClassCount,
    ShareClassEquivalence,
    ShareClassMapping,
    ShareCountConflict,
    ShareCountExtraction,
    ShareEvidence,
    SkippedFact,
)
from .text import MIN_EXCERPT_CHARS

__all__ = [
    "BLOCKING_CLASS_STATUSES",
    "CLASS_AXIS",
    "DEFAULT_CONCEPTS",
    "MIN_EXCERPT_CHARS",
    "SHARES_VERSION",
    "EconomicInput",
    "EconomicShareCount",
    "EconomicWarning",
    "ShareClassCount",
    "ShareClassEquivalence",
    "ShareClassMapping",
    "ShareCountConflict",
    "ShareCountExtraction",
    "ShareEvidence",
    "SkippedFact",
    "economic_share_count",
    "parse_share_class_counts",
]
