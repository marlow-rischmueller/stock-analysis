"""Archivierte Messläufe vergleichen; keine Originale oder Netzquellen öffnen."""

import argparse
import csv
import hashlib
import io
import json
import re
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from spikes.docs.convert import table_count


def _normalize(text: str) -> str:
    return " ".join(text.split())


def _local(archive: Path, name: str) -> Path:
    path = (archive / name).resolve()
    if not path.is_relative_to(archive.resolve()):
        raise ValueError("Ausgabepfad außerhalb des Archivs")
    return path


def compare(folder: Path, out: Path, checks: Path | None = None) -> list[dict[str, Any]]:
    required: dict[str, list[str]] = (
        json.loads(checks.read_text(encoding="utf-8")) if checks else {}
    )
    if not isinstance(required, dict) or any(
        not isinstance(key, str)
        or not isinstance(value, list)
        or any(not isinstance(phrase, str) or not phrase.strip() for phrase in value)
        for key, value in required.items()
    ):
        raise ValueError("Pflichtphrasen müssen Dokument → Liste nichtleerer Texte sein")
    manifests = sorted(folder.rglob("manifest.json"))
    if not manifests:
        raise ValueError("Keine Konvertierungsläufe gefunden")
    result: list[dict[str, Any]] = []
    for manifest_path in manifests:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest["schema_version"] != 1:
            raise ValueError("Unbekannte Archivversion")
        archive = manifest_path.parent
        grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for record in manifest["records"]:
            grouped[record["document"], record["engine"]].append(record)
        for (document, engine), attempts in sorted(grouped.items()):
            phrases = required.get(document, required.get(Path(document).name, []))
            numbers = [phrase for phrase in phrases if re.fullmatch(r"[\d,.%+$€()\s-]+", phrase)]
            texts = []
            hashes = []
            intact = True
            for attempt in attempts:
                text = ""
                if attempt["output"] and not attempt["error"]:
                    raw = _local(archive, attempt["output"]).read_bytes()
                    text = raw.decode("utf-8")
                    digest = hashlib.sha256(raw).hexdigest()
                    hashes.append(digest)
                    intact = intact and digest == attempt["sha256"]
                texts.append(text)
            normalized = [_normalize(text) for text in texts]
            missing = [
                phrase
                for phrase in phrases
                if not all(_normalize(phrase) in text for text in normalized)
            ]
            table_texts = [
                _normalize(
                    "\n".join(line for line in text.splitlines() if line.strip().startswith("|"))
                )
                for text in texts
            ]
            source_hashes = {a["source_sha256"] for a in attempts}
            successful = sum(a["error"] is None for a in attempts)
            pages_ok = all(
                a["pages"]
                and a["pages"] == list(range(1, len(a["pages"]) + 1))
                and [int(n) for n in re.findall(r"^<!-- page (\d+) -->$", text, re.M)] == a["pages"]
                for a, text in zip(attempts, texts, strict=True)
            )
            row = {
                "run": archive.name,
                "document": document,
                "engine": engine,
                "success": f"{successful}/{len(attempts)}",
                "errors": len(attempts) - successful,
                "seconds_mean": sum(a["seconds"] for a in attempts) / len(attempts),
                "peak_bytes": max(a["peak_bytes"] for a in attempts),
                "memory_method": "tracemalloc",
                "characters_min": min(map(len, texts)),
                "words_min": min(len(text.split()) for text in texts),
                "page_anchors": bool(pages_ok),
                "sections": sorted(set.intersection(*(set(a["sections"]) for a in attempts))),
                "tables_min": min(table_count(text) for text in texts),
                "table_checks_found": sum(
                    all(_normalize(p) in t for t in table_texts) for p in numbers
                )
                if numbers
                else None,
                "table_checks_total": len(numbers) if numbers else None,
                "stable": intact
                and len(attempts) == successful == 2
                and {a["attempt"] for a in attempts} == {1, 2}
                and len(set(hashes)) == len(source_hashes) == 1,
                "checks_found": len(phrases) - len(missing),
                "checks_total": len(phrases),
                "checks_ratio": (len(phrases) - len(missing)) / len(phrases) if phrases else None,
                "missing_phrases": missing,
            }
            result.append(row)
    columns = list(result[0]) if result else []
    csv_buffer = io.StringIO(newline="")
    writer = csv.DictWriter(csv_buffer, fieldnames=columns)
    writer.writeheader()
    for row in result:
        writer.writerow(
            {
                key: json.dumps(value, ensure_ascii=False) if isinstance(value, list) else value
                for key, value in row.items()
            }
        )

    def cell(value: Any) -> str:
        if isinstance(value, bool):
            return "ja" if value else "nein"
        if value is None:
            return "nicht geprüft"
        if isinstance(value, float):
            return f"{value:.6f}"
        return str(value).replace("|", r"\|").replace("\n", " ").replace("\r", " ")

    markdown = [
        "# Dokumentvergleich M1.4",
        "",
        "Je Archiv, Dokument und Engine; zwei Läufe, Zeitmittel und RAM-Maximum.",
        "RAM: tracemalloc (Python-Allokationen, kein vollständiger Prozess-RAM).",
        "Tabellen: Markdown-Tabellen; Stichprobe nur für numerische Pflichtphrasen.",
        "Pflichtphrasen: wörtlich, Groß-/Kleinschreibung erhalten, Whitespace normalisiert.",
        "Ohne Prüfliste bleibt die Qualität ungeprüft; Fehler sind keine stabilen Erfolge.",
        "",
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    markdown.extend("| " + " | ".join(cell(row[c]) for c in columns) + " |" for row in result)
    markdown += ["", "## Pflichtphrasen", ""]
    for row in result:
        markdown.append(
            f"- {cell(Path(row['document']).name)} / {row['engine']}: "
            f"{row['checks_found']}/{row['checks_total']}"
        )
        phrases = required.get(row["document"], required.get(Path(row["document"]).name, []))
        for phrase in phrases:
            mark = " " if phrase in row["missing_phrases"] else "x"
            markdown.append(f"  - [{mark}] {cell(phrase)}")
    out = out.resolve()
    csv_path = out.with_suffix(".csv")
    if out == csv_path or out.exists() or csv_path.exists():
        raise ValueError("Neue Berichtspfade erforderlich")
    out.parent.mkdir(parents=True, exist_ok=True)
    # Exklusiv öffnen: auch bestehende Originale/Archive niemals überschreiben.
    with out.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(markdown) + "\n")
    with csv_path.open("x", encoding="utf-8", newline="") as handle:
        handle.write(csv_buffer.getvalue())
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--checks", type=Path)
    args = parser.parse_args(argv)
    try:
        compare(args.folder, args.out, args.checks)
    except Exception:
        parser.exit(1, "Vergleich fehlgeschlagen; Eingaben/Berichtspfade prüfen.\n")
    print("Vergleich als Markdown und CSV geschrieben.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
