"""Pure launch-argument handling for `python -m research.ui` (loopback, no telemetry)."""

import argparse
import ipaddress
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

from .client import ClientConfigError, validate_loopback_url

API_URL_ENV = "RESEARCH_UI_API_URL"
DEFAULT_API_URL = "http://127.0.0.1:8000"
DEFAULT_PORT = 8501
_LOOPBACK = frozenset({"127.0.0.1", "::1"})


class LaunchError(ValueError):
    """Refused launch argument."""


@dataclass(frozen=True)
class Launch:
    command: list[str]
    env: dict[str, str]


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise LaunchError("Ungültige Startargumente.")


def build_launch(argv: Sequence[str]) -> Launch:
    parser = _Parser(prog="python -m research.ui", add_help=False, allow_abbrev=False)
    parser.add_argument("--api-url", default=DEFAULT_API_URL)
    parser.add_argument("--port", default=str(DEFAULT_PORT))
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args(list(argv))
    try:
        api_url = validate_loopback_url(args.api_url)
    except ClientConfigError as exc:
        raise LaunchError(str(exc)) from None
    try:
        host = str(ipaddress.ip_address(args.host))
    except ValueError:
        host = ""
    if host not in _LOOPBACK:
        raise LaunchError("Die UI bindet nur an 127.0.0.1 oder ::1.")
    if not args.port.isascii() or not args.port.isdigit() or not 1 <= int(args.port) <= 65535:
        raise LaunchError("Der Port muss zwischen 1 und 65535 liegen.")
    app = str(Path(__file__).resolve().with_name("app.py"))
    command = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        app,
        "--server.address",
        host,
        "--server.port",
        str(int(args.port)),
        "--server.headless",
        "true",
        "--browser.gatherUsageStats",
        "false",
    ]
    return Launch(command=command, env={**os.environ, API_URL_ENV: api_url})
