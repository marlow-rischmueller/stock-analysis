"""M2.11a: import boundaries (E06) and launch arguments (pure function, no server start)."""

import ast
import sys
from pathlib import Path

import pytest

from research.ui.launcher import LaunchError, build_launch

UI_DIR = Path(__file__).resolve().parents[3] / "src" / "research" / "ui"
THIRD_PARTY = frozenset({"httpx", "streamlit"})
FORBIDDEN_STDLIB = frozenset({"importlib", "sqlite3", "pkgutil", "runpy"})
FORBIDDEN_CALLS = frozenset({"__import__", "exec", "eval", "float"})


def violations(source: str) -> list[str]:
    """Allowlist: stdlib, httpx, streamlit, research.ui.*; no dynamic imports/exec/eval/float()."""
    found: list[str] = []
    stdlib = sys.stdlib_module_names
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            modules = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                continue  # relative: stays inside research.ui
            modules = [node.module or ""]
        else:
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in FORBIDDEN_CALLS
            ):
                found.append(f"call {node.func.id}")
            continue
        for module in modules:
            top = module.split(".")[0]
            if module == "research.ui" or module.startswith("research.ui."):
                continue
            if top in FORBIDDEN_STDLIB or not (top in stdlib or top in THIRD_PARTY):
                found.append(f"import {module}")
    return found


def ui_sources() -> list[Path]:
    files = sorted(UI_DIR.rglob("*.py"))
    assert {f.name for f in files} >= {"client.py", "app.py", "launcher.py"}
    return files


@pytest.mark.parametrize("path", ui_sources(), ids=lambda p: p.name)
def test_import_allowlist_and_forbidden_calls(path: Path) -> None:
    assert violations(path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("import research.storage", "import research.storage"),
        ("from research.domain import Company", "import research.domain"),
        ("from research import jobs", "import research"),
        ("import requests", "import requests"),
        ("import sqlite3", "import sqlite3"),
        ("import importlib", "import importlib"),
        ("from importlib import import_module", "import importlib"),
        ("import pandas", "import pandas"),
        ("__import__('os')", "call __import__"),
        ("exec('x')", "call exec"),
        ("eval('1')", "call eval"),
        ("float('1')", "call float"),
    ],
)
def test_violations_detected(source: str, expected: str) -> None:
    assert expected in violations(source)


def test_allowed_imports_pass() -> None:
    source = (
        "import json\nimport httpx\nimport streamlit as st\n"
        "from research.ui.client import X\nfrom .client import Y"
    )
    assert violations(source) == []


def option(command: list[str], name: str) -> str:
    return command[command.index(name) + 1]


def test_default_launch() -> None:
    launch = build_launch([])
    cmd = launch.command
    assert cmd[1:4] == ["-m", "streamlit", "run"]
    assert cmd[4].endswith("app.py")
    assert option(cmd, "--server.address") == "127.0.0.1"
    assert option(cmd, "--server.port") == "8501"
    assert option(cmd, "--server.headless") == "true"
    assert option(cmd, "--browser.gatherUsageStats") == "false"
    assert launch.env["RESEARCH_UI_API_URL"] == "http://127.0.0.1:8000"


def test_custom_arguments() -> None:
    launch = build_launch(["--api-url", "http://localhost:9100", "--port", "8600"])
    assert option(launch.command, "--server.port") == "8600"
    assert launch.env["RESEARCH_UI_API_URL"] == "http://localhost:9100"


def test_host_always_loopback_in_command() -> None:
    assert build_launch(["--host", "::1"]).command.count("--server.address") == 1
    assert option(build_launch(["--host", "::1"]).command, "--server.address") == "::1"


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.0.2", "example.com", "", "::"])
def test_non_loopback_host_rejected(host: str) -> None:
    with pytest.raises(LaunchError):
        build_launch(["--host", host])


@pytest.mark.parametrize(
    "url", ["http://example.com:8000", "https://127.0.0.1:8000", "http://0.0.0.0:8000"]
)
def test_non_loopback_api_url_rejected(url: str) -> None:
    with pytest.raises(LaunchError):
        build_launch(["--api-url", url])


@pytest.mark.parametrize("port", ["0", "65536", "-1", "abc"])
def test_invalid_port_rejected(port: str) -> None:
    with pytest.raises(LaunchError):
        build_launch(["--port", port])


def test_unknown_argument_rejected() -> None:
    with pytest.raises(LaunchError):
        build_launch(["--server.address", "0.0.0.0"])


def test_no_browser_start_flags() -> None:
    assert "--server.headless" in build_launch([]).command
    assert "true" == option(build_launch([]).command, "--server.headless")
