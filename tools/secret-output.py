"""Gemeinsamer, zeilenweiser Ausgabeschutz für lokale Shell-Prüfungen.

Nur Standardbibliothek; mit -I -S starten, ohne Site-/Umgebungs-Startcode.
VPY steuert die geprüften Werkzeuge, niemals den Redaktionsprozess selbst.
"""

import io
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from research.secret_guard import _default_env, _git, _Parser, _secrets  # noqa: E402


def _relay(raw: io.BufferedReader, pattern: re.Pattern[str] | None) -> None:
    # Windows-Textausgabe auch ohne BOM erkennen, bevor zeilenweise dekodiert wird.
    prefix = raw.peek(4)
    if prefix.startswith((b"\xff\xfe", b"\xfe\xff")):
        encoding = "utf-16"
    elif prefix[:1] == b"\x00":
        encoding = "utf-16-be"
    elif prefix[1:2] == b"\x00":
        encoding = "utf-16-le"
    else:
        encoding = "utf-8-sig"
    with io.TextIOWrapper(raw, encoding=encoding, errors="replace") as stream:
        for line in stream:
            print(pattern.sub("[REDACTED]", line) if pattern else line, end="", flush=True)


def _run(command: list[str], pattern: re.Pattern[str] | None, environment: dict[str, str]) -> int:
    # Bash erhält auch die bisher unterstützten VPY-Shell-Wrapper. Alle Argumente
    # bleiben einzelne argv-Werte, ohne Einsetzen in Shell-Quelltext.
    with subprocess.Popen(
        ["bash", "-c", 'exec "$@"', "secret-output", *command],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=environment,
    ) as process:
        assert isinstance(process.stdout, io.BufferedReader)
        try:
            _relay(process.stdout, pattern)
        except Exception:
            process.terminate()
            raise
        return process.wait()


def main() -> int:
    """Keine ungefilterten Tool-Diagnosen oder vertraulichen Exceptions ausgeben."""
    try:
        if isinstance(sys.stdout, io.TextIOWrapper):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace", write_through=True)
        mode, *arguments = sys.argv[1:]
        if mode not in ("check", "guard"):
            raise ValueError("Ungültiger Modus")
        root = Path(os.fsdecode(_git("rev-parse", "--show-toplevel").strip()))
        os.chdir(root)
        options = _Parser(add_help=False)
        options.add_argument("--env-file", default=os.environ.get("SECRET_GUARD_ENV_FILE"))
        options.add_argument("--key", action="append", default=[])
        selected, _ = options.parse_known_args(arguments if mode == "guard" else [])
        env_file = Path(selected.env_file) if selected.env_file else _default_env()
        secrets = _secrets(env_file, ["SEC_CONTACT_EMAIL", *selected.key])
        variants = {value.decode("utf-8") for values in secrets.values() for value in values}
        # Assertion-Rewrites und Tracebacks können UTF-16 als b'...\x00...'
        # zitieren, statt den enthaltenen Text zu dekodieren.
        variants.update(
            repr(value.encode(encoding))[2:-1]
            for value in tuple(variants)
            for encoding in ("utf-8", "utf-16-le", "utf-16-be")
        )
        pattern = (
            re.compile(
                "|".join(re.escape(value) for value in sorted(variants, key=len, reverse=True)),
                re.IGNORECASE,
            )
            if variants
            else None
        )
        vpy = os.environ.get("VPY") or str(_default_env().parent / ".venv/Scripts/python.exe")
        environment = dict(os.environ, PYTHONPATH=str(root / "src"), PYTHONUNBUFFERED="1")
        env_args = (
            ["--env-file", os.environ["SECRET_GUARD_ENV_FILE"]]
            if os.environ.get("SECRET_GUARD_ENV_FILE")
            else []
        )
        guard = [vpy, "-m", "research.secret_guard", *env_args]
        commands = (
            [
                [vpy, "-m", "ruff", "check", "src", "tests", "spikes"],
                [vpy, "-m", "ruff", "format", "--check", "src", "tests", "spikes"],
                [vpy, "-m", "mypy", "src", "spikes"],
                [vpy, "-m", "pytest", "--cov=research", "--cov-report=term-missing"],
                [*guard, "scan", "--git-history", "--ignore-test-contact"],
            ]
            if mode == "check"
            else [[*guard, *arguments]]
        )
        for command in commands:
            status = _run(command, pattern, environment)
            if status:
                return status if status > 0 else 128 - status
        return 0
    except subprocess.CalledProcessError as error:
        print("Fehler: Git-Prüfung fehlgeschlagen.", flush=True)
        return error.returncode if error.returncode > 0 else 128 - error.returncode
    except Exception:
        print("Fehler: Ausgabeschutz nicht vollständig möglich.", flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
