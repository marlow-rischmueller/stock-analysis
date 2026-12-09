"""M2.11a: import boundaries (E06) and launch arguments (pure function, no server start)."""

import ast
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

from research.ui.client import PRICE_BASES
from research.ui.launcher import LaunchError, build_launch

UI_DIR = Path(__file__).resolve().parents[3] / "src" / "research" / "ui"
THIRD_PARTY = frozenset({"httpx", "streamlit"})
FORBIDDEN_STDLIB = frozenset({"importlib", "sqlite3", "pkgutil", "runpy", "builtins"})
FORBIDDEN_CALLS = frozenset(
    {"__import__", "exec", "eval", "float", "compile", "getattr", "import_module"}
)
FORBIDDEN_NAMES = FORBIDDEN_CALLS | {"__builtins__", "globals", "vars", "locals"}
FORBIDDEN_ATTRIBUTES = frozenset(
    {"modules", "__builtins__", "__dict__", "__self__"}
)  # sys.modules, obj.__builtins__


def violations(source: str, package: str = "research.ui") -> list[str]:
    """Allowlist: stdlib, httpx, streamlit, research.ui.*; relative imports are resolved against
    `package`; no builtins import (it would allow aliased __import__/eval/exec/float), no dynamic
    imports/exec/eval/float()."""
    found: list[str] = []
    stdlib = sys.stdlib_module_names
    tree = ast.parse(source)
    annotations = {
        id(inner)
        for node in ast.walk(tree)
        for ann in (
            [node.annotation]
            if isinstance(node, ast.arg | ast.AnnAssign) and node.annotation
            else [node.returns]
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.returns
            else []
        )
        for inner in ast.walk(ann)
    }  # names used only as type annotations (e.g. `timeout: float`) are not values
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.module == "sys" and any(a.name == "modules" for a in node.names):
                found.append("call modules")
            if node.level:
                relative = "." * node.level + (node.module or "")
                try:
                    modules = [importlib.util.resolve_name(relative, package)]
                except ImportError:  # above the top-level package
                    found.append(f"import {relative}")
                    continue
            else:
                modules = [node.module or ""]
        else:
            name = None
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                name = node.func.id if node.func.id in FORBIDDEN_CALLS else None
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                name = node.func.attr if node.func.attr in FORBIDDEN_CALLS else None
            elif (
                isinstance(node, ast.Name)
                and node.id in FORBIDDEN_NAMES
                and id(node) not in annotations
            ):
                name = node.id
            elif isinstance(node, ast.Attribute) and node.attr in FORBIDDEN_ATTRIBUTES:
                name = node.attr
            if name:
                found.append(f"call {name}")
            continue
        for module in modules:
            top = module.split(".")[0]
            if module == "research.ui" or module.startswith("research.ui."):
                continue
            if top in FORBIDDEN_STDLIB or not (top in stdlib or top in THIRD_PARTY):
                found.append(f"import {module}")
    return found


def package_of(path: Path) -> str:
    """Package a UI source file belongs to: research.ui[.sub...] (a module's directory)."""
    parts = path.resolve().parent.relative_to(UI_DIR).parts
    return ".".join(("research", "ui", *parts))


def ui_sources() -> list[Path]:
    files = sorted(UI_DIR.rglob("*.py"))
    assert {f.name for f in files} >= {"client.py", "app.py", "launcher.py"}
    return files


@pytest.mark.parametrize("path", ui_sources(), ids=lambda p: p.name)
def test_import_allowlist_and_forbidden_calls(path: Path) -> None:
    assert violations(path.read_text(encoding="utf-8"), package_of(path)) == []


def test_package_of_resolves_subpackages() -> None:
    assert package_of(UI_DIR / "app.py") == "research.ui"
    assert package_of(UI_DIR / "__init__.py") == "research.ui"
    assert package_of(UI_DIR / "pages" / "x.py") == "research.ui.pages"
    assert package_of(UI_DIR / "pages" / "__init__.py") == "research.ui.pages"
    assert package_of(UI_DIR / "pages" / "deep" / "y.py") == "research.ui.pages.deep"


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
        ("from ..storage import Database", "import research.storage"),
        ("from .. import domain", "import research"),
        ("from ...research import x", "import ...research"),
        ("import builtins\nbuiltins.__import__('os')", "import builtins"),
        ("from builtins import __import__ as imp", "import builtins"),
        ("import builtins\nbuiltins.float('1')", "import builtins"),
        ("import builtins as b\nb.eval('1')", "import builtins"),
        ("x.eval('1')", "call eval"),
        ("x.__import__('os')", "call __import__"),
        ("imp = __import__", "call __import__"),
        ("__builtins__['__import__']('os')", "call __builtins__"),
        ("x = __builtins__", "call __builtins__"),
        ("obj.__builtins__['eval']('1')", "call __builtins__"),
        ("getattr(x, '__import__')('os')", "call getattr"),
        ("import sys\nsys.modules['sqlite3']", "call modules"),
        ("m = sys.modules", "call modules"),
        ("from sys import modules", "call modules"),
        ("g = getattr\ng(x, '__import__')('research.storage')", "call getattr"),
        ("f = float\nf('1.5')", "call float"),
        ("c = compile", "call compile"),
        ("def f(t: float = float): ...", "call float"),
        ("m = import_module", "call import_module"),
        ("globals()['__builtins__']['__import__']('os')", "call globals"),
        ("vars(sys)['modules']", "call vars"),
        ("locals()", "call locals"),
        ("g = globals", "call globals"),
        ("sys.__dict__['modules']", "call __dict__"),
        ("print.__self__.__dict__['__import__']", "call __self__"),
        ("compile('x', 'f', 'exec')", "call compile"),
        ("importlib.import_module('sqlite3')", "call import_module"),
        ("import importlib.util", "import importlib.util"),
        ("from importlib.util import find_spec", "import importlib.util"),
    ],
    ids=lambda value: value.replace("\n", " ; ")[:48],
)
def test_violations_detected(source: str, expected: str) -> None:
    assert expected in violations(source)


@pytest.mark.parametrize(
    "source",
    [
        "x = {'a': 1}\nx.get('a')\nx.items()",
        "import json\njson.loads('1', parse_float=str)",
        "def f(self):\n    return self.value",
        "text = str(3)\nint(text)\nlen([1])",
        "def f(timeout: float = 1.0) -> float:\n    return timeout",
        "x: float = 1.0",
    ],
)
def test_harmless_code_has_no_violations(source: str) -> None:
    assert violations(source) == []


def test_runtime_import_closure_stays_inside_research_ui() -> None:
    """Fresh interpreter imports research.ui.app: no other research.* module may get loaded."""
    code = (
        f"import sys; sys.path.insert(0, {str(UI_DIR.parents[1])!r})\n"
        "import research.ui.app\n"
        "bad = sorted(m for m in sys.modules if m.startswith('research.')"
        " and m != 'research.ui' and not m.startswith('research.ui.'))\n"
        "print(repr(bad))"
    )
    done = subprocess.run(
        [sys.executable, "-I", "-c", code],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-300:]
    assert done.stdout.strip().splitlines()[-1] == "[]"


def test_price_bases_match_api_contract() -> None:
    from research.domain import PriceBasis  # allowed in tests only

    assert PRICE_BASES == tuple(str(b) for b in PriceBasis)


def test_relative_imports_resolved_against_package() -> None:
    assert violations("from .client import Y\nfrom . import client") == []
    assert violations("from .sub import Z", package="research.ui.pages") == []
    assert violations("from ..client import Z", package="research.ui.pages") == []
    assert "import research.storage" in violations(
        "from ...storage import Z", package="research.ui.pages"
    )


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
