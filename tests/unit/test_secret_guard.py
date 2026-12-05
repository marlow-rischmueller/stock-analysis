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
    repository = tmp_path / "repo"
    repository.mkdir()
    monkeypatch.chdir(repository)
    for key in list(os.environ):
        if key.startswith("GIT_"):
            monkeypatch.delenv(key)
    # Repo und repo-lose Geschwister liegen UNTER der Grenze. Git für Windows
    # begrenzt die Suche nicht zuverlässig, wenn cwd selbst die Grenze ist.
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    git("init", "-q")
    git("config", "user.name", "Offline Test")
    git("config", "user.email", "test@example.invalid")
    git("config", "core.hooksPath", str(repository / "no-hooks"))
    env = repository / ".env"
    env.write_text(f"SEC_CONTACT_EMAIL={CONTACT}\nOTHER=unconfigured-test\n", encoding="utf-8")
    return repository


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


def test_read_and_git_errors_are_generic(repo, tmp_path, capsys, monkeypatch):
    assert invoke(capsys, "scan", "nonexistent")[0] == 2
    without_repo = tmp_path / "ohne_repo"
    without_repo.mkdir()
    monkeypatch.chdir(without_repo)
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
    shutil.copyfile(project / "tools/secret-output.py", repo / "tools/secret-output.py")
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


def test_repo_fixture_blocks_parent_discovery(repo, tmp_path):
    # Auch unter einem Checkout darf ein absichtlich repo-loser Aufruf nichts finden.
    boundary = Path(os.environ["GIT_CEILING_DIRECTORIES"])
    assert boundary == tmp_path
    without_repo = tmp_path / "ohne_repo"
    without_repo.mkdir()
    assert without_repo.parent == boundary
    assert repo.parent == boundary
    result = subprocess.run(
        ["git", "-C", str(without_repo), "rev-parse", "--show-toplevel"], capture_output=True
    )
    assert result.returncode != 0
    # Kontrollversuch ausschließlich im Temp-Repo: ohne Grenze wird der Vorfahr
    # tatsächlich gefunden, mit Grenze nicht (unabhängig von Sandbox-ACLs).
    nested = repo / "boundary" / "cwd"
    nested.mkdir(parents=True)
    command = ["git", "-C", str(nested), "rev-parse", "--show-toplevel"]
    environment = dict(os.environ, GIT_CEILING_DIRECTORIES=str(nested.parent))
    assert subprocess.run(command, env=environment, capture_output=True).returncode != 0
    environment.pop("GIT_CEILING_DIRECTORIES")
    assert subprocess.run(command, env=environment, capture_output=True).returncode == 0


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16-le", "utf-16-be"])
@pytest.mark.parametrize("bom", [False, True])
@pytest.mark.parametrize("mode", ["scan", "staged", "history"])
def test_windows_log_encodings(repo, capsys, encoding, bom, mode):
    # Großschreibung, BOM und eingebettete Binärbytes müssen zusammen funktionieren.
    payload = ("Vorspann " + CONTACT.upper() + " Ende").encode(encoding)
    if bom and encoding != "utf-8-sig":
        payload = (b"\xfe\xff" if encoding == "utf-16-be" else b"\xff\xfe") + payload
    path = repo / "windows.log"
    path.write_bytes(b"\xff" + payload + b"\xff")
    git("add", "windows.log")
    if mode == "history":
        git("commit", "-qm", "encoded fixture")
        args = ["scan", "--git-history"]
    else:
        args = ["scan", str(path)] if mode == "scan" else ["staged"]
    result, output = invoke(capsys, *args)
    assert result == 1 and "windows.log" in output


@pytest.mark.parametrize("key", ["sec_contact_email", "SeC_cOnTaCt_EmAiL"])
def test_dotenv_keys_match_settings_case_insensitively(repo, capsys, key):
    (repo / ".env").write_text(f"{key}={CONTACT}\n", encoding="utf-8")
    (repo / "payload").write_text(CONTACT, encoding="utf-8")
    assert invoke(capsys, "scan", "payload")[0] == 1


def test_dotenv_case_insensitive_last_assignment_wins(repo, capsys):
    (repo / ".env").write_text(
        f"SEC_CONTACT_EMAIL={CONTACT}\nsec_contact_email=<kontakt-email>\n", encoding="utf-8"
    )
    assert invoke(capsys, "scan", "missing")[0] == 0


def test_explicit_history_test_contact_exception_is_narrow(repo, capsys):
    (repo / "fixture").write_text(CONTACT, encoding="utf-8")
    git("add", "fixture")
    git("commit", "-qm", "synthetic fixture")
    assert invoke(capsys, "scan", "--git-history")[0] == 1
    assert invoke(capsys, "scan", "--git-history", "--ignore-test-contact")[0] == 0
    assert invoke(capsys, "scan", "fixture", "--ignore-test-contact")[0] == 2
    # Auch mit Ausnahme müssen andere konfigurierte Werte weiter gescannt werden.
    (repo / ".env").write_text(
        f"SEC_CONTACT_EMAIL={CONTACT}\nOTHER=unconfigured-test\n", encoding="utf-8"
    )
    (repo / "other").write_text("unconfigured-test", encoding="utf-8")
    git("add", "other")
    git("commit", "-qm", "other fixture")
    assert (
        invoke(
            capsys,
            "--key",
            "SEC_CONTACT_EMAIL",
            "--key",
            "OTHER",
            "scan",
            "--git-history",
            "--ignore-test-contact",
        )[0]
        == 1
    )
    (repo / ".env").write_text(f"SEC_CONTACT_EMAIL=prefix{CONTACT}\n", encoding="utf-8")
    (repo / "similar").write_text("prefix" + CONTACT, encoding="utf-8")
    git("add", "similar")
    git("commit", "-qm", "similar fixture")
    assert invoke(capsys, "scan", "--git-history", "--ignore-test-contact")[0] == 1


def test_check_history_allows_own_synthetic_fixtures(repo):
    shutil.copytree(SOURCE.parent / "tools", repo / "tools")
    shutil.copytree(SOURCE, repo / "src")
    (repo / "historic-fixture").write_text(CONTACT, encoding="utf-8")
    git("add", "historic-fixture")
    git("commit", "-qm", "synthetic fixture")
    # Nur die teuren Qualitätswerkzeuge ersetzen; den Historien-Scan echt ausführen.
    stub = repo / "python-wrapper.sh"
    stub.write_text(
        '#!/usr/bin/env bash\nif [[ "$2" == research.secret_guard ]]; then\n'
        f'  exec "{Path(sys.executable).as_posix()}" "$@"\nfi\nexit 0\n',
        encoding="utf-8",
    )
    result = subprocess.run(
        ["bash", "tools/check.sh"],
        capture_output=True,
        env=dict(os.environ, VPY=stub.as_posix(), SECRET_GUARD_ENV_FILE=str(repo / ".env")),
    )
    assert CONTACT.encode() not in result.stdout + result.stderr
    assert result.returncode == 0


@pytest.mark.parametrize("script", ["secret-guard.sh", "check.sh"])
@pytest.mark.parametrize("failure", ["git-config", "python"])
def test_shell_errors_do_not_expose_contact(repo, script, failure):
    shutil.copytree(SOURCE.parent / "tools", repo / "tools")
    shutil.copytree(SOURCE, repo / "src")
    environment = dict(os.environ, SECRET_GUARD_ENV_FILE=str(repo / ".env"), VPY=sys.executable)
    if failure == "git-config":
        config = repo / (CONTACT + ".gitconfig")
        config.write_text("[broken\n", encoding="utf-8")
        environment.update(GIT_CONFIG_GLOBAL=str(config), GIT_CONFIG_NOSYSTEM="1")
    else:
        stub = repo / "python-stub.sh"
        stub.write_text(f"#!/usr/bin/env bash\nprintf '%s\\n' '{CONTACT}' >&2\nexit 23\n")
        environment["VPY"] = stub.as_posix()
    result = subprocess.run(
        ["bash", str(repo / "tools" / script), "staged"], env=environment, capture_output=True
    )
    output = (result.stdout + result.stderr).lower()
    assert CONTACT.encode().lower() not in output
    assert result.returncode == (23 if failure == "python" else 128)
    assert b"fehler" in output


@pytest.mark.parametrize("variant", ["plain", "upper", "url", "url-upper"])
def test_check_redacts_ruff_source_on_stdout(repo, variant):
    shutil.copytree(SOURCE.parent / "tools", repo / "tools")
    shutil.copytree(SOURCE, repo / "src")
    value = CONTACT.replace("@", "%40") if variant.startswith("url") else CONTACT
    if "upper" in variant:
        value = value.upper()
    (repo / "src/research/leak.py").write_text(
        f'print(undefined_name, "{value}")\n', encoding="utf-8"
    )
    # Echte Ruff-Diagnose muss den Wert zitieren; nur der Skriptaufruf maskiert ihn.
    control = subprocess.run([sys.executable, "-m", "ruff", "check", "src"], capture_output=True)
    assert control.returncode == 1 and value.encode() in control.stdout
    result = subprocess.run(
        ["bash", "tools/check.sh"],
        capture_output=True,
        env=dict(os.environ, VPY=sys.executable, SECRET_GUARD_ENV_FILE=str(repo / ".env")),
    )
    output = result.stdout + result.stderr
    assert CONTACT.encode().lower() not in output.lower()
    assert CONTACT.replace("@", "%40").encode().lower() not in output.lower()
    assert b"[REDACTED]" in output and b"F821" in output
    assert result.returncode == 1


@pytest.mark.parametrize("script", ["check.sh", "secret-guard.sh"])
@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "utf-16-le", "utf-16-be"])
def test_shell_redacts_both_output_streams_and_preserves_status(repo, script, encoding):
    shutil.copytree(SOURCE.parent / "tools", repo / "tools")
    shutil.copytree(SOURCE, repo / "src")
    payload = "stdout " + CONTACT.upper() + "\nstderr " + CONTACT.replace("@", "%40") + "\n"
    child = repo / "child.py"
    first, second = payload.splitlines(keepends=True)
    child.write_text(
        "import sys\n"
        f"sys.stdout.buffer.write({first.encode(encoding)!r})\n"
        "sys.stdout.buffer.flush()\n"
        f"sys.stderr.buffer.write({second.encode(encoding)!r})\n"
        "sys.stderr.buffer.flush()\nsys.exit(23)\n",
        encoding="utf-8",
    )
    launcher = repo / "python-wrapper.sh"
    launcher.write_text(
        f'#!/usr/bin/env bash\nexec "{Path(sys.executable).as_posix()}" "{child.as_posix()}"\n',
        encoding="utf-8",
    )
    result = subprocess.run(
        ["bash", "tools/" + script, "staged"],
        capture_output=True,
        env=dict(os.environ, VPY=launcher.as_posix(), SECRET_GUARD_ENV_FILE=str(repo / ".env")),
    )
    output = result.stdout + result.stderr
    for form in (CONTACT, CONTACT.replace("@", "%40")):
        for codec in ("utf-8", "utf-16-le", "utf-16-be"):
            assert form.encode(codec).lower() not in output.lower()
    text = output.decode("utf-8")
    assert "stdout [REDACTED]" in text and "stderr [REDACTED]" in text
    assert result.returncode == 23


def test_secret_hook_blocks_following_checks(repo):
    shutil.copytree(SOURCE.parent / "tools", repo / "tools")
    shutil.copytree(SOURCE, repo / "src")
    shutil.copyfile(SOURCE.parent / ".pre-commit-config.yaml", repo / ".pre-commit-config.yaml")
    (repo / "tools/check.sh").write_text("#!/usr/bin/env bash\ntouch checks-were-run\n")
    (repo / "payload").write_text(CONTACT, encoding="utf-8")
    git("add", "tools", "src", ".pre-commit-config.yaml", "payload")
    result = subprocess.run(
        [sys.executable, "-m", "pre_commit", "run", "--hook-stage", "pre-commit"],
        capture_output=True,
        env=dict(
            os.environ,
            VPY=sys.executable,
            SECRET_GUARD_ENV_FILE=str(repo / ".env"),
            PRE_COMMIT_HOME=str(repo / "hook-cache"),
        ),
    )
    assert result.returncode == 1
    assert CONTACT.encode() not in result.stdout + result.stderr
    assert not (repo / "checks-were-run").exists()


@pytest.mark.parametrize("failed_step", ["ruff:check", "ruff:format", "mypy", "pytest"])
def test_check_preserves_each_step_status_and_stops(repo, failed_step):
    shutil.copytree(SOURCE.parent / "tools", repo / "tools")
    shutil.copytree(SOURCE, repo / "src")
    steps = ["ruff:check", "ruff:format", "mypy", "pytest"]
    status = 17 + steps.index(failed_step)
    child = repo / "child.py"
    child.write_text(
        "import pathlib, sys\n"
        'step = ":".join(sys.argv[2:4]) if sys.argv[2] == "ruff" else sys.argv[2]\n'
        'with pathlib.Path("calls").open("a") as out: out.write(step + "\\n")\n'
        f"print({CONTACT.upper()!r}, flush=True)\n"
        f"print({CONTACT.replace('@', '%40')!r}, file=sys.stderr, flush=True)\n"
        f"sys.exit({status} if step == {failed_step!r} else 0)\n",
        encoding="utf-8",
    )
    launcher = repo / "python-wrapper.sh"
    launcher.write_text(
        "#!/usr/bin/env bash\n"
        f'exec "{Path(sys.executable).as_posix()}" "{child.as_posix()}" "$@"\n',
        encoding="utf-8",
    )
    result = subprocess.run(
        ["bash", "tools/check.sh"],
        capture_output=True,
        env=dict(os.environ, VPY=launcher.as_posix(), SECRET_GUARD_ENV_FILE=str(repo / ".env")),
    )
    assert result.returncode == status
    assert (repo / "calls").read_text().splitlines() == steps[: steps.index(failed_step) + 1]
    assert CONTACT.encode().lower() not in (result.stdout + result.stderr).lower()
    assert (
        CONTACT.replace("@", "%40").encode().lower() not in (result.stdout + result.stderr).lower()
    )


@pytest.mark.parametrize("script", ["check.sh", "secret-guard.sh"])
def test_shell_redacts_lines_before_child_exits(repo, script):
    from concurrent.futures import ThreadPoolExecutor

    shutil.copytree(SOURCE.parent / "tools", repo / "tools")
    shutil.copytree(SOURCE, repo / "src")
    marker = repo / "continue"
    child = repo / "child.py"
    child.write_text(
        "import pathlib, time\n"
        f"print({CONTACT.upper()!r}, flush=True)\n"
        "deadline = time.monotonic() + 8\n"
        'while not pathlib.Path("continue").exists() and time.monotonic() < deadline:\n'
        "    time.sleep(0.02)\n",
        encoding="utf-8",
    )
    launcher = repo / "python-wrapper.sh"
    launcher.write_text(
        f'#!/usr/bin/env bash\nexec "{Path(sys.executable).as_posix()}" "{child.as_posix()}"\n',
        encoding="utf-8",
    )
    environment = dict(os.environ, VPY=launcher.as_posix())
    # Ohne Override die synthetische .env des Temp-Hauptrepos verwenden.
    environment.pop("SECRET_GUARD_ENV_FILE", None)
    with (
        subprocess.Popen(
            ["bash", "tools/" + script, "staged"],
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ) as process,
        ThreadPoolExecutor(max_workers=1) as pool,
    ):
        pending = pool.submit(process.stdout.readline)
        try:
            line = pending.result(timeout=4)
            assert line.strip() == b"[REDACTED]"
            assert process.poll() is None
        finally:
            marker.touch()
            pending.result(timeout=10)
            process.communicate(timeout=10)


def test_output_filter_fails_closed_for_invalid_dotenv(repo):
    shutil.copytree(SOURCE.parent / "tools", repo / "tools")
    shutil.copytree(SOURCE, repo / "src")
    (repo / ".env").write_bytes(b"SEC_CONTACT_EMAIL=" + CONTACT.encode() + b"\xff")
    launcher = repo / "python-wrapper.sh"
    launcher.write_text("#!/usr/bin/env bash\ntouch unfiltered-tool-was-run\nexit 23\n")
    result = subprocess.run(
        ["bash", "tools/check.sh"],
        capture_output=True,
        env=dict(os.environ, VPY=launcher.as_posix(), SECRET_GUARD_ENV_FILE=str(repo / ".env")),
    )
    assert result.returncode == 2
    assert not (repo / "unfiltered-tool-was-run").exists()
    assert CONTACT.encode() not in result.stdout + result.stderr


@pytest.mark.parametrize("encoding", ["utf-16-le", "utf-16-be"])
def test_shell_redacts_utf16_byte_reprs_in_tracebacks(repo, encoding):
    shutil.copytree(SOURCE.parent / "tools", repo / "tools")
    shutil.copytree(SOURCE, repo / "src")
    rendered = repr(CONTACT.upper().encode(encoding))
    launcher = repo / "python-wrapper.sh"
    launcher.write_text('#!/usr/bin/env bash\nprintf "%s\\n" "$RENDERED"\nexit 23\n')
    result = subprocess.run(
        ["bash", "tools/check.sh"],
        capture_output=True,
        env=dict(
            os.environ,
            VPY=launcher.as_posix(),
            RENDERED=rendered,
            SECRET_GUARD_ENV_FILE=str(repo / ".env"),
        ),
    )
    assert rendered.encode() not in result.stdout + result.stderr
    assert b"[REDACTED]" in result.stdout
    assert result.returncode == 23
