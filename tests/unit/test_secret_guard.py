"""Offline-Abnahme ausschließlich mit eigenen Git-Repositories und Temp-.env."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

CONTACT = "kontakt.test@example.invalid"
SOURCE = Path(__file__).resolve().parents[2] / "src"


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True).stdout


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for key in list(os.environ):
        if key.startswith("GIT_"):
            monkeypatch.delenv(key)
    git("init", "-q")
    git("config", "user.name", "Offline Test")
    git("config", "user.email", "test@example.invalid")
    git("config", "core.hooksPath", str(tmp_path / "no-hooks"))
    env = tmp_path / ".env"
    env.write_text(f"SEC_CONTACT_EMAIL={CONTACT}\nOTHER=unconfigured-test\n", encoding="utf-8")
    return tmp_path


def invoke(capsys, *args):
    from research.secret_guard import main

    result = main(list(args))
    captured = capsys.readouterr()
    output = captured.out + captured.err
    assert "kontakt.test" not in output.lower()
    assert "unconfigured-test" not in output
    assert "Traceback" not in output
    return result, output


@pytest.mark.parametrize(
    "content",
    [CONTACT.upper().encode(), b"kontakt.test%40example.invalid", b"\x00\xff" + CONTACT.encode()],
)
def test_staged_bytes_and_case(repo, capsys, content):
    (repo / "payload.bin").write_bytes(content)
    git("add", "payload.bin")
    result, output = invoke(capsys, "staged")
    assert result == 1
    assert "payload.bin" in output and "SEC_CONTACT_EMAIL" in output


def test_only_index_not_working_copy(repo, capsys):
    path = repo / "clean.txt"
    path.write_text("sauber", encoding="utf-8")
    git("add", "clean.txt")
    path.write_text(CONTACT, encoding="utf-8")
    assert invoke(capsys, "staged")[0] == 0
    assert path.read_text(encoding="utf-8") == CONTACT


def test_staged_deletion_and_rename(repo, capsys):
    (repo / "old.txt").write_text("sauber", encoding="utf-8")
    git("add", "old.txt")
    git("commit", "-qm", "fixture")
    git("mv", "old.txt", "new name.txt")
    assert invoke(capsys, "staged")[0] == 0
    git("commit", "-qm", "fixture renamed")
    git("rm", "new name.txt")
    assert invoke(capsys, "staged")[0] == 0


def test_commit_message(repo, capsys):
    message = repo / "message.txt"
    message.write_text(CONTACT.upper(), encoding="utf-8")
    result, output = invoke(capsys, "staged", "--commit-msg-file", str(message))
    assert result == 1 and "message.txt" in output


@pytest.mark.parametrize("value", ["<kontakt-email>", '""', "", "   "])
def test_placeholders(repo, capsys, value):
    (repo / ".env").write_text(f"SEC_CONTACT_EMAIL={value}\n", encoding="utf-8")
    result, output = invoke(capsys, "staged")
    assert result == 0 and "kein vertraulicher Wert konfiguriert" in output


def test_missing_env(repo, capsys):
    result, output = invoke(capsys, "--env-file", "missing.env", "staged")
    assert result == 0 and "kein vertraulicher Wert konfiguriert" in output


def test_custom_keys_and_dotenv_literals(repo, capsys):
    env = repo / "own.env"
    env.write_text(
        f'# Kommentar\nexport CUSTOM = "{CONTACT}" # Kommentar\n'
        "OTHER=unconfigured-test\nIGNORED\nSEC_CONTACT_EMAIL=<kontakt-email>\n",
        encoding="utf-8",
    )
    (repo / "data.txt").write_text(CONTACT, encoding="utf-8")
    result, output = invoke(capsys, "scan", "--env-file", str(env), "--key", "CUSTOM", "data.txt")
    assert result == 1 and "CUSTOM" in output


def test_scan_recursive_and_no_changes(repo, capsys):
    nested = repo / "reports" / "nested"
    nested.mkdir(parents=True)
    path = nested / "report.log"
    payload = b"prefix\x00" + CONTACT.encode()
    path.write_bytes(payload)
    result, output = invoke(capsys, "scan", "reports")
    assert result == 1 and "report.log" in output
    assert path.read_bytes() == payload
    assert invoke(capsys, "scan", "--key", "OTHER", "reports")[0] == 0


def test_history_old_commit_and_other_ref(repo, capsys):
    path = repo / "historic.txt"
    path.write_text(CONTACT, encoding="utf-8")
    git("add", "historic.txt")
    git("commit", "-qm", "fixture old")
    blob = git("rev-parse", "HEAD:historic.txt").decode().strip()
    git("branch", "kept-ref")
    path.write_text("sauber", encoding="utf-8")
    git("add", "historic.txt")
    git("commit", "-qm", "fixture clean")
    result, output = invoke(capsys, "scan", "--git-history")
    assert result == 1 and blob in output and "historic.txt" in output


def test_default_env_uses_main_repo_for_worktree(repo, capsys, monkeypatch):
    (repo / "clean.txt").write_text("sauber", encoding="utf-8")
    git("add", "clean.txt")
    git("commit", "-qm", "fixture")
    linked = repo / "linked"
    git("worktree", "add", "-qb", "linked-test", str(linked))
    monkeypatch.chdir(linked)
    (linked / "leak.txt").write_text(CONTACT, encoding="utf-8")
    git("add", "leak.txt")
    assert invoke(capsys, "staged")[0] == 1


@pytest.mark.parametrize(
    "arguments", [["scan"], ["scan", "--git-history", "file"], ["staged", "--unknown", CONTACT]]
)
def test_argument_errors_are_generic(repo, capsys, arguments):
    result, output = invoke(capsys, *arguments)
    assert result == 2 and "Fehler" in output


def test_read_and_git_errors_are_generic(repo, capsys, monkeypatch):
    assert invoke(capsys, "scan", "nonexistent")[0] == 2
    monkeypatch.chdir(repo.parent)
    assert invoke(capsys, "--env-file", str(repo / ".env"), "staged")[0] == 2


def test_paths_containing_secret_are_masked(repo, capsys):
    path = repo / CONTACT
    path.write_text(CONTACT, encoding="utf-8")
    result, output = invoke(capsys, "scan", str(path))
    assert result == 1 and "[REDACTED]" in output


def test_cli_entry(repo):
    environment = dict(os.environ, PYTHONPATH=str(SOURCE))
    result = subprocess.run(
        [sys.executable, "-m", "research.secret_guard", "--env-file", str(repo / ".env"), "staged"],
        capture_output=True,
        env=environment,
    )
    assert result.returncode == 0
    assert b"kontakt.test" not in (result.stdout + result.stderr).lower()


@pytest.mark.parametrize("value", [f'"{CONTACT}', f'"{CONTACT}" invalid'])
def test_malformed_selected_value_fails_closed(repo, capsys, value):
    (repo / ".env").write_text(f"SEC_CONTACT_EMAIL={value}\n", encoding="utf-8")
    assert invoke(capsys, "staged")[0] == 2


def test_unselected_values_are_not_interpreted_or_scanned(repo, capsys):
    (repo / ".env").write_text(
        f"OTHER=\"malformed\nSEC_CONTACT_EMAIL='{CONTACT}'\n", encoding="utf-8"
    )
    (repo / "data.txt").write_text("unconfigured-test", encoding="utf-8")
    assert invoke(capsys, "scan", "data.txt")[0] == 0


def test_history_in_other_ref_only(repo, capsys):
    (repo / "file.txt").write_text("sauber", encoding="utf-8")
    git("add", "file.txt")
    git("commit", "-qm", "fixture clean")
    clean = git("rev-parse", "HEAD").decode().strip()
    git("checkout", "-qb", "other-ref")
    (repo / "file.txt").write_text(CONTACT, encoding="utf-8")
    git("add", "file.txt")
    git("commit", "-qm", "fixture other")
    blob = git("rev-parse", "HEAD:file.txt").decode().strip()
    git("checkout", "--detach", clean)
    result, output = invoke(capsys, "scan", "--git-history")
    assert result == 1 and blob in output


def test_directory_errors_fail_closed(repo, capsys, monkeypatch):
    from research import secret_guard

    def broken_walk(path, *, onerror, followlinks):
        onerror(PermissionError(CONTACT))

    monkeypatch.setattr(secret_guard.os, "walk", broken_walk)
    assert invoke(capsys, "scan", str(repo))[0] == 2


@pytest.mark.parametrize("stage", ["pre-commit", "commit-msg"])
def test_actual_local_hook_with_temp_config(repo, stage):
    project = SOURCE.parent
    (repo / "tools").mkdir()
    shutil.copyfile(project / "tools/secret-guard.sh", repo / "tools/secret-guard.sh")
    shutil.copytree(
        SOURCE / "research", repo / "src/research", ignore=shutil.ignore_patterns("__pycache__")
    )
    shutil.copyfile(project / ".pre-commit-config.yaml", repo / ".pre-commit-config.yaml")
    name = "payload.txt" if stage == "pre-commit" else "message.txt"
    (repo / name).write_text(CONTACT.upper(), encoding="utf-8")
    git("add", "tools", "src", ".pre-commit-config.yaml")
    if stage == "pre-commit":
        git("add", name)
    hook_id = "secret-guard" if stage == "pre-commit" else "secret-guard-commit-msg"
    args = [sys.executable, "-m", "pre_commit", "run", hook_id, "--hook-stage", stage]
    if stage == "commit-msg":
        args += ["--commit-msg-filename", name]
    environment = dict(
        os.environ,
        VPY=sys.executable,
        PRE_COMMIT_HOME=str(repo / "hook-cache"),
        SECRET_GUARD_ENV_FILE=str(repo / ".env"),
    )
    result = subprocess.run(args, capture_output=True, env=environment)
    output = (result.stdout + result.stderr).decode("utf-8", errors="replace")
    assert result.returncode == 1
    assert name in output and "SEC_CONTACT_EMAIL" in output
    assert "kontakt.test" not in output.lower()
