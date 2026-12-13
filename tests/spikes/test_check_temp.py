"""Shell-Regression: isoliertes Hauptrepo und verknüpfter Worktree, kein echtes .env."""

import json
import os
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import pytest


@pytest.mark.parametrize("mode", ["external", "unset", "repo", "mixed", "sibling"])
def test_check_temp_fallback_and_preservation(tmp_path, mode):
    main = tmp_path / "main"
    main.mkdir()
    subprocess.run(["git", "init", "-q", str(main)], check=True)
    work = main / ".local/worktrees/test"
    work.mkdir(parents=True)
    (work / ".git").write_text(f"gitdir: {main.as_posix()}/.git/worktrees/test\n")
    admin = main / ".git/worktrees/test"
    admin.mkdir(parents=True)
    (admin / "commondir").write_text("../..\n")
    (admin / "gitdir").write_text(str(work / ".git"))
    (admin / "HEAD").write_text("ref: refs/heads/test\n")
    (work / "tools").mkdir()
    source = Path(__file__).resolve().parents[2] / "tools/check.sh"
    shutil.copyfile(source, work / "tools/check.sh")
    (work / "tools/secret-output.py").write_text(
        "import json, os\nprint(json.dumps({k: os.environ[k] for k in ('TEMP', 'TMP')}))\n"
    )
    environment = dict(os.environ)
    for key in list(environment):
        if key.startswith("GIT_") or key in ("TEMP", "TMP"):
            environment.pop(key)
    inside = work / "tmp"
    inside.mkdir()
    other = main / "tmp-other"
    other.mkdir()
    outside = tmp_path / "main-sibling"
    outside.mkdir()
    choices = {
        "external": (tmp_path, tmp_path),
        "repo": (inside, other),
        "mixed": (inside, tmp_path),
        "sibling": (outside, outside),
    }
    if mode != "unset":
        environment.update(zip(("TEMP", "TMP"), map(str, choices[mode]), strict=True))
    result = subprocess.run(
        ["bash", "tools/check.sh"],
        cwd=work,
        env=environment,
        capture_output=True,
        check=True,
    )
    values = json.loads(result.stdout.splitlines()[0])
    fallback = main / ".local/tmp/check"
    expected_temp = inside if mode in ("repo", "mixed") else fallback
    expected_tmp = other if mode == "repo" else fallback
    assert Path(values["TEMP"]).resolve() == expected_temp.resolve()
    assert Path(values["TMP"]).resolve() == expected_tmp.resolve()
    assert Path(values["TEMP"]).is_dir()


@pytest.mark.parametrize("policy", ["configured", "all"])
def test_pytest_retention_effect(tmp_path, policy):
    config = tomllib.loads(
        (Path(__file__).resolve().parents[2] / "pyproject.toml").read_text(encoding="utf-8")
    )
    options = config["tool"]["pytest"]["ini_options"]
    selected = options["tmp_path_retention_policy"] if policy == "configured" else "all"
    count = options["tmp_path_retention_count"]
    assert count == 3
    project = tmp_path / "project"
    project.mkdir()
    (project / "pyproject.toml").write_text(
        f'[tool.pytest.ini_options]\ntmp_path_retention_policy = "{selected}"\n'
        f"tmp_path_retention_count = {count}\n"
    )
    (project / "test_example.py").write_text(
        'def test_pass(tmp_path):\n    (tmp_path / "passed_marker").write_text("ok")\n'
        'def test_fail(tmp_path):\n    (tmp_path / "failed_marker").write_text("bad")\n'
        "    assert False\n"
    )
    temp = tmp_path / "subtemp"
    temp.mkdir()
    env = dict(os.environ, TEMP=str(temp), TMP=str(temp), PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q"], cwd=project, env=env, capture_output=True
    )
    assert result.returncode == 1
    assert bool(list(temp.rglob("passed_marker"))) is (policy == "all")
    assert list(temp.rglob("failed_marker"))


def test_concurrent_pytest_sessions_preserve_active_tmp_path(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    temp = tmp_path / "shared"
    temp.mkdir()
    signal = tmp_path / "signal"
    signal.mkdir()
    (project / "test_wait.py").write_text(
        "import os, time\nfrom pathlib import Path\n"
        "def test_wait(tmp_path):\n"
        '    signal = Path(os.environ["SIGNAL_DIR"])\n'
        '    (tmp_path / "marker").write_text("alive")\n'
        '    (signal / "path").write_text(str(tmp_path))\n'
        "    deadline = time.monotonic() + 30\n"
        '    while not (signal / "release").exists() and time.monotonic() < deadline:\n'
        "        time.sleep(0.02)\n"
        '    assert (signal / "release").exists()\n'
        '    assert (tmp_path / "marker").read_text() == "alive"\n'
    )
    (project / "test_other.py").write_text(
        "def test_other(tmp_path):\n    assert tmp_path.is_dir()\n"
    )
    env = dict(
        os.environ,
        TEMP=str(temp),
        TMP=str(temp),
        SIGNAL_DIR=str(signal),
        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
    )
    first = subprocess.Popen(
        [sys.executable, "-m", "pytest", "-q", "test_wait.py"],
        cwd=project,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        deadline = time.monotonic() + 20
        while not (signal / "path").exists() and time.monotonic() < deadline:
            assert first.poll() is None
            time.sleep(0.02)
        assert (signal / "path").exists()
        active = Path((signal / "path").read_text())
        assert (active.parent / ".lock").is_file()
        for _ in range(2):
            result = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "test_other.py"],
                cwd=project,
                env=env,
                capture_output=True,
                timeout=20,
            )
            assert result.returncode == 0, result.stdout
        assert (active / "marker").read_text() == "alive"
    finally:
        (signal / "release").touch()
        stdout, stderr = first.communicate(timeout=20)
    assert first.returncode == 0, (stdout, stderr)


@pytest.fixture
def check_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / "tools").mkdir()
    shutil.copyfile(Path(__file__).resolve().parents[2] / "tools/check.sh", repo / "tools/check.sh")
    (repo / "tools/secret-output.py").write_text(
        "import os, sys\nprint('stub')\nsys.exit(int(os.environ['STUB_EXIT']))\n"
    )
    temp = repo / "temp"
    temp.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(TEMP=str(temp), TMP=str(temp))
    return repo, temp, env


@pytest.mark.parametrize("code", [0, 7])
@pytest.mark.parametrize("du_fails", [False, True])
def test_size_line_and_exit_code(check_repo, code, du_fails):
    repo, temp, env = check_repo
    if du_fails:
        commands = repo / "commands"
        commands.mkdir()
        (commands / "du").write_text("#!/bin/sh\nexit 41\n")
        (commands / "du").chmod(0o755)
        env["PATH"] = str(commands) + os.pathsep + env["PATH"]
    env["STUB_EXIT"] = str(code)
    result = subprocess.run(
        ["bash", "tools/check.sh"],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == code
    lines = result.stdout.splitlines()
    sizes = [line for line in lines if line.startswith("Testtemp: ")]
    assert len(sizes) == 1
    assert lines[-1] == sizes[0]
    assert len(sizes[0].split()) == 2
    assert str(temp) not in sizes[0] and "/" not in sizes[0] and "\\" not in sizes[0]
    if du_fails:
        assert sizes[0] == "Testtemp: unbekannt"


def test_size_line_starts_on_own_line(check_repo):
    repo, _, env = check_repo
    (repo / "tools/secret-output.py").write_text("print('unfinished', end='')\n")
    result = subprocess.run(
        ["bash", "tools/check.sh"], cwd=repo, env=env, capture_output=True, text=True
    )
    assert result.returncode == 0
    assert result.stdout.splitlines()[0] == "unfinished"
    assert result.stdout.splitlines()[-1].startswith("Testtemp: ")


@pytest.mark.parametrize("code", [0, 7])
def test_closed_output_preserves_exit_code(check_repo, code):
    repo, _, env = check_repo
    signal = repo / "signal"
    signal.mkdir()
    commands = repo / "commands"
    commands.mkdir()
    (commands / "du").write_text(
        '#!/bin/sh\ntouch "$SIGNAL_DIR/ready"\n'
        'while [ ! -f "$SIGNAL_DIR/release" ]; do sleep 0.02; done\n'
        "printf '1K\\tignored\\n'\n"
    )
    (commands / "du").chmod(0o755)
    env.update(
        PATH=str(commands) + os.pathsep + env["PATH"], SIGNAL_DIR=str(signal), STUB_EXIT=str(code)
    )
    process = subprocess.Popen(
        ["bash", "tools/check.sh"],
        cwd=repo,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        deadline = time.monotonic() + 20
        while not (signal / "ready").exists() and time.monotonic() < deadline:
            assert process.poll() is None
            time.sleep(0.02)
        assert (signal / "ready").exists()
        process.stdout.close()
        (signal / "release").touch()
        assert process.wait(timeout=20) == code
    finally:
        (signal / "release").touch()
        if process.poll() is None:
            process.kill()
            process.wait(timeout=20)
        process.stderr.close()
