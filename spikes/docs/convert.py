"""Offline-Konvertierung mit zwei archivierten Messläufen je Dokument/Engine."""

import argparse
import gzip
import hashlib
import io
import json
import logging
import re
import time
import tracemalloc
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import TypedDict

from spikes.docs.engines import PDF_ENGINES, extract, offline


class Record(TypedDict):
    document: str
    source_sha256: str | None
    engine: str
    attempt: int
    output: str | None
    sha256: str | None
    seconds: float
    peak_bytes: int
    memory_method: str
    error: str | None
    characters: int
    words: int
    pages: list[int]
    sections: list[str]
    tables: int


def table_count(text: str) -> int:
    return len(re.findall(r"^\s*\|?\s*:?-{3,}:?\s*\|[\s|:\-]*$", text, re.M))


@contextmanager
def _quiet() -> Iterator[None]:
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            yield
    finally:
        logging.disable(previous)


def _kind(path: Path) -> str | None:
    name = path.name.lower().removesuffix(".gz")
    if name.endswith(".pdf"):
        return "pdf"
    if name.endswith((".htm", ".html")):
        return "html"
    return None


def convert(inputs: Sequence[Path], out: Path, engines: Sequence[str] = PDF_ENGINES) -> Path:
    if not inputs or not engines or set(engines) - set(PDF_ENGINES):
        raise ValueError("Eingaben und gültige Engines erforderlich")
    sources: set[Path] = set()
    out = out.resolve()
    for item in inputs:
        if item.is_dir():
            sources.update(
                p.resolve()
                for p in item.rglob("*")
                if p.is_file() and _kind(p.resolve()) and not p.resolve().is_relative_to(out)
            )
        else:
            if _kind(item.resolve()) is None:
                raise ValueError("Nur PDF und HTML unterstützt")
            sources.add(item.resolve())
    if not sources:
        raise ValueError("Keine Dokumente gefunden")
    out.mkdir(parents=True, exist_ok=True)
    archive = out / ("run-" + uuid.uuid4().hex)
    archive.mkdir()  # Neues Archiv, niemals Originale oder frühere Läufe überschreiben.
    records: list[Record] = []
    with offline():
        for index, source in enumerate(sorted(sources), 1):
            kind = _kind(source)
            selected = (
                list(dict.fromkeys(engines))
                if kind == "pdf"
                else [*(["markitdown"] if "markitdown" in engines else []), "html.parser"]
            )
            for engine in selected:
                for attempt in (1, 2):
                    row: Record = {
                        "document": str(source),
                        "source_sha256": None,
                        "engine": engine,
                        "attempt": attempt,
                        "output": None,
                        "sha256": None,
                        "seconds": 0,
                        "peak_bytes": 0,
                        "memory_method": "tracemalloc",
                        "error": None,
                        "characters": 0,
                        "words": 0,
                        "pages": [],
                        "sections": [],
                        "tables": 0,
                    }
                    start = time.perf_counter()
                    tracemalloc.start()
                    try:
                        # Auch Fehler/Warnings fremder Parser dürfen keine Dokumentdaten loggen.
                        with _quiet():
                            raw = source.read_bytes()
                            row["source_sha256"] = hashlib.sha256(raw).hexdigest()
                            data = gzip.decompress(raw) if raw.startswith(b"\x1f\x8b") else raw
                            text, pages, sections = extract(data, str(kind), engine)
                        name = f"{index:04d}-{engine}-{attempt}.md"
                        (archive / name).write_bytes(text.encode("utf-8"))
                        row.update(
                            {
                                "output": name,
                                "sha256": hashlib.sha256(text.encode()).hexdigest(),
                                "characters": len(text),
                                "words": len(text.split()),
                                "pages": pages,
                                "sections": sections,
                                "tables": table_count(text),
                            }
                        )
                    except Exception:
                        row["error"] = "Konvertierung fehlgeschlagen"
                    finally:
                        row["peak_bytes"] = tracemalloc.get_traced_memory()[1]
                        tracemalloc.stop()
                        row["seconds"] = time.perf_counter() - start
                    records.append(row)
    manifest = {
        "schema_version": 1,
        "created_at": datetime.now(UTC).isoformat(),
        "versions": {name: version(name) for name in PDF_ENGINES},
        "records": records,
    }
    (archive / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return archive


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--in", dest="inputs", type=Path, nargs="+", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--engines", choices=PDF_ENGINES, nargs="+", default=PDF_ENGINES)
    args = parser.parse_args(argv)
    try:
        convert(args.inputs, args.out, args.engines)
    except Exception:
        parser.exit(1, "Konvertierung konnte nicht gestartet/archiviert werden.\n")
    print("Konvertierung archiviert; Einzelfehler siehe manifest.json.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
