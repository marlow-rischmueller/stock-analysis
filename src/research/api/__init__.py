"""Local read API (M2.8): thin FastAPI layer, loopback only, versioned contract."""

from .app import IrPort, JobsPort, Services, create_app
from .models import API_CONTRACT_VERSION
from .server import ApiBindError, serve

__all__ = [
    "API_CONTRACT_VERSION",
    "ApiBindError",
    "IrPort",
    "JobsPort",
    "Services",
    "create_app",
    "serve",
]
