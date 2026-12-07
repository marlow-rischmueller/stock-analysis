"""M2.9 manually curated registry of official IR sources (no fetching)."""

from .models import (
    IR_REGISTRY_VERSION,
    KIND_PRIORITY,
    IrCoverage,
    IrCoverageStatus,
    IrSource,
    IrSourceKind,
    IrSourceStatus,
    normalize_ir_url,
)
from .registry import IrRegistry, IrRegistryError

__all__ = [
    "IR_REGISTRY_VERSION",
    "KIND_PRIORITY",
    "IrCoverage",
    "IrCoverageStatus",
    "IrRegistry",
    "IrRegistryError",
    "IrSource",
    "IrSourceKind",
    "IrSourceStatus",
    "normalize_ir_url",
]
