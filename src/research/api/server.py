"""Start function: loopback only; anything else needs an explicit option (default off)."""

import ipaddress

import uvicorn

from .app import Services, create_app

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1"})


class ApiBindError(ValueError):
    """Refused bind address or port."""


def serve(
    services: Services,
    host: str = "127.0.0.1",
    port: int = 8000,
    *,
    allow_non_loopback: bool = False,
) -> None:
    if type(port) is not int or not 1 <= port <= 65535:
        raise ApiBindError("Port must be between 1 and 65535.")
    try:
        loopback = str(ipaddress.ip_address(host)) in LOOPBACK_HOSTS
    except ValueError:
        loopback = False
    if not loopback and not allow_non_loopback:
        raise ApiBindError("API binds to loopback only (127.0.0.1 or ::1).")
    uvicorn.run(create_app(services), host=host, port=port, log_level="warning", access_log=False)
