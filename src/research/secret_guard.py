"""Lokale Commit-Sperre und Leak-Scan; ausschließlich Standardbibliothek.

Exitcodes: 0 sauber/kein Wert, 1 Fund, 2 Prüfung nicht vollständig möglich.
Keine Inhalte, Git-Fehlertexte oder Exceptions nach außen weitergeben.
"""

import argparse
import json
import os
import re
import subprocess
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import NoReturn
from urllib.parse import quote


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise ValueError("Ungültiger Aufruf")


def _git(*args: str) -> bytes:
    return subprocess.run(
        ["git", *args], check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
    ).stdout


def _default_env() -> Path:
    common = Path(os.fsdecode(_git("rev-parse", "--git-common-dir").strip())).resolve()
    return common.parent / ".env"


def _secrets(path: Path, keys: Sequence[str]) -> dict[str, tuple[bytes, ...]]:
    if not path.exists():
        return {}
    found: dict[str, tuple[bytes, ...]] = {}
    selected = {key.lower(): key for key in keys}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        match = re.fullmatch(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)", line)
        if not match or match[1].lower() not in selected:
            continue
        key, value = selected[match[1].lower()], match[2].strip()
        if value.startswith(("'", '"')):
            end = value.find(value[0], 1)
            tail = value[end + 1 :].strip()
            if end < 0 or (tail and not tail.startswith("#")):
                raise ValueError("Ungültige Konfiguration")
            value = value[1:end]
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0].strip()
        found.pop(key, None)
        if value and not (value.startswith("<") and value.endswith(">")):
            found[key] = tuple(
                {value.encode("utf-8").lower(), quote(value, safe="").encode("ascii").lower()}
            )
    return found


def _staged(message: str | None) -> Iterator[tuple[str, bytes]]:
    paths = _git("diff", "--cached", "--name-only", "-z", "--diff-filter=ACMRT")
    for raw_path in paths.split(b"\0"):
        if raw_path:
            path = os.fsdecode(raw_path)
            yield path, _git("show", ":" + path)
    if message:
        yield message, Path(message).read_bytes()


def _walk_error(error: OSError) -> NoReturn:
    raise error


def _files(paths: Sequence[str]) -> Iterator[tuple[str, bytes]]:
    for name in paths:
        path = Path(name)
        if path.is_dir():
            for root, _, names in os.walk(path, onerror=_walk_error, followlinks=False):
                for child in names:
                    file = Path(root) / child
                    # Keine fremden Verzeichnisse über symbolische Links lesen.
                    if not file.is_symlink():
                        yield str(file), file.read_bytes()
        else:
            yield name, path.read_bytes()


def _history() -> Iterator[tuple[str, bytes]]:
    objects = _git("rev-list", "--all", "--objects").splitlines()
    with subprocess.Popen(
        ["git", "cat-file", "--batch"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as process:
        assert process.stdin is not None and process.stdout is not None
        try:
            for item in objects:
                oid, _, path = item.partition(b" ")
                process.stdin.write(oid + b"\n")
                process.stdin.flush()
                header = process.stdout.readline().split()
                if len(header) != 3 or header[0] != oid:
                    raise ValueError("Ungültige Git-Antwort")
                size = int(header[2])
                data = process.stdout.read(size)
                if len(data) != size or process.stdout.read(1) != b"\n":
                    raise ValueError("Unvollständige Git-Antwort")
                if header[1] == b"blob":
                    yield os.fsdecode(oid + b" " + path), data
            process.stdin.close()
            if process.wait() != 0:
                raise ValueError("Git-Prüfung fehlgeschlagen")
        finally:
            process.stdin.close()
            process.stdout.close()
            if process.poll() is None:
                process.terminate()
            process.wait()


def _scan(items: Iterator[tuple[str, bytes]], secrets: dict[str, tuple[bytes, ...]]) -> int:
    result = 0
    # Byte-Suche statt Gesamtdokument-Dekodierung: auch gemischte Binärdaten,
    # ungerade Offsets und UTF-16 ohne BOM zuverlässig prüfen.
    encoded = {
        key: tuple(
            pattern.decode("utf-8").encode(encoding).lower()
            for pattern in patterns
            for encoding in ("utf-8", "utf-16-le", "utf-16-be")
        )
        for key, patterns in secrets.items()
    }
    for location, data in items:
        lowered = data.lower()
        for key, patterns in encoded.items():
            if any(pattern in lowered for pattern in patterns):
                # Auch ein Dateiname/Schlüssel könnte den vertraulichen Wert enthalten.
                label = f"{location} ({key})"
                for variants in secrets.values():
                    for variant in variants:
                        label = re.sub(
                            re.escape(variant.decode("utf-8")),
                            "[REDACTED]",
                            label,
                            flags=re.IGNORECASE,
                        )
                print(json.dumps(label, ensure_ascii=True))
                result = 1
    return result


def main(argv: Sequence[str] | None = None) -> int:
    """Fehler vollständig abfangen; keine möglicherweise vertraulichen Details ausgeben."""
    try:
        shared = _Parser(add_help=False)
        shared.add_argument("--env-file", default=argparse.SUPPRESS)
        shared.add_argument("--key", action="append", default=argparse.SUPPRESS)
        parser = _Parser(description=__doc__, parents=[shared])
        modes = parser.add_subparsers(dest="mode", required=True, parser_class=_Parser)
        staged = modes.add_parser("staged", parents=[shared])
        staged.add_argument("--commit-msg-file")
        scan = modes.add_parser("scan", parents=[shared])
        scan.add_argument("paths", nargs="*")
        scan.add_argument("--git-history", action="store_true")
        scan.add_argument("--ignore-test-contact", action="store_true")
        args = parser.parse_args(argv)
        if args.mode == "scan" and bool(args.paths) == args.git_history:
            raise ValueError("Scan-Ziel fehlt oder ist mehrdeutig")
        if args.mode == "scan" and args.ignore_test_contact and not args.git_history:
            raise ValueError("Testwert-Ausnahme nur für Historien-Scans")
        env = Path(args.env_file) if hasattr(args, "env_file") else _default_env()
        secrets = _secrets(env, getattr(args, "key", ["SEC_CONTACT_EMAIL"]))
        if args.mode == "scan" and args.ignore_test_contact:
            # Ausschließlich der reservierte synthetische SEC-Testkontakt.
            reserved = ("kontakt.test" + "@example.invalid").encode("ascii")
            secrets = {
                key: patterns
                for key, patterns in secrets.items()
                if not (key.lower() == "sec_contact_email" and reserved in patterns)
            }
        if not secrets:
            print("kein vertraulicher Wert konfiguriert")
            return 0
        if args.mode == "staged":
            items = _staged(args.commit_msg_file)
        elif args.git_history:
            items = _history()
        else:
            items = _files(args.paths)
        return _scan(items, secrets)
    except Exception:
        print("Fehler: Secret-Prüfung nicht vollständig möglich.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
