"""M2.11a: import boundaries (E06) and launch arguments (pure function, no server start)."""

import ast
from pathlib import Path

import pytest

from research.ui.launcher import LaunchError, build_launch

UI_DIR = Path(__file__).resolve().parents[3] / "src" / "research" / "ui"
FORBIDDEN_PREFIXES = (
    "research.storage",
    "research.normalization",
    "research.quality",
    "research.providers",
    "research.jobs",
    "sqlite3",
    "sqlalchemy",
    "ollama",
)


def ui_sources() -> list[Path]:
    files = sorted(UI_DIR.glob("*.py"))
    assert {f.name for f in files} >= {"client.py", "app.py", "launcher.py"}
    return files


def imported_modules(path: Path) -> list[str]:
    names: list[str] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = ("." * node.level) + (node.module or "")
            names.append(base)
            names += [f"{base}.{a.name}" for a in node.names]
    return names


@pytest.mark.parametrize("path", ui_sources(), ids=lambda p: p.name)
def test_no_forbidden_imports(path: Path) -> None:
    for name in imported_modules(path):
        stripped = name.lstrip(".")
        assert not stripped.startswith(FORBIDDEN_PREFIXES), (path.name, name)
        if name.startswith("."):
            # relative imports must stay inside research.ui
            assert stripped.split(".")[0] in {"client", "launcher", "app"}, (path.name, name)


@pytest.mark.parametrize("path", ui_sources(), ids=lambda p: p.name)
def test_no_float_conversion(path: Path) -> None:
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "float"
        ):
            raise AssertionError(f"float used in {path.name}")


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
