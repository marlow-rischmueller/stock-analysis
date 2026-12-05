"""Shell-Regression: isoliertes Hauptrepo und verknüpfter Worktree, kein echtes .env."""

import json
import os
import shutil
import subprocess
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
    values = json.loads(result.stdout)
    fallback = main / ".local/tmp/check"
    expected_temp = inside if mode in ("repo", "mixed") else fallback
    expected_tmp = other if mode == "repo" else fallback
    assert Path(values["TEMP"]).resolve() == expected_temp.resolve()
    assert Path(values["TMP"]).resolve() == expected_tmp.resolve()
    assert Path(values["TEMP"]).is_dir()
