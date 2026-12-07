"""Offline-testable SEC EDGAR adapter (domain contracts: ``research.domain.CONTRACT_VERSION``)."""

from research.config import SecAccessBlocked

from .client import SecClient, SecResponse
from .errors import SecError
from .service import SecIngestService
from .transport import HttpResponse, HttpTransport, UrllibTransport

__all__ = [
    "HttpResponse",
    "HttpTransport",
    "SecAccessBlocked",
    "SecClient",
    "SecError",
    "SecIngestService",
    "SecResponse",
    "UrllibTransport",
]
