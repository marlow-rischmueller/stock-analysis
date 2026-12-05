"""Offline-Bewertung v1 gegen den archivierten Goldstandard."""

import argparse
import csv
import hashlib
import json
import math
import unicodedata
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from statistics import mean
from typing import Any

from spikes.ollama.contracts import parse_json, safe_path, schema_valid


def normalized(value: Any, mode: str) -> Any:
    if mode == "zahl":
        if type(value) not in (int, float, str):
            return None
        try:
            number = Decimal(str(value).strip().replace(",", "."))
            return number if number.is_finite() else None
        except InvalidOperation:
            return None
    if mode == "text":
        return " ".join(unicodedata.normalize("NFKC", str(value)).casefold().split())
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def evaluate(task: dict[str, Any], content: str) -> dict[str, Any]:
    gold = task["gold"]
    row: dict[str, Any] = {
        "json_gueltig": False,
        "schema_gueltig": False,
        "feldtreffer": 0,
        "felder_gesamt": len(gold["felder"]),
        "belegfehler": 0,
        "enthaltungen_richtig": 0,
        "halluzinationen": 0,
        "fehlende_fakten_gesamt": len(gold["fehlende_fakten"]),
        "widerspruch_richtig": False,
        "punkte": 0.0,
    }
    try:
        answer = parse_json(content)
    except (ValueError, UnicodeError):
        return row
    row["json_gueltig"] = True
    row["schema_gueltig"] = schema_valid(answer, task["schema"])
    if not isinstance(answer, dict):
        return row
    for field, rule in gold["felder"].items():
        actual = normalized(answer.get(field), rule["vergleich"])
        expected = normalized(rule["wert"], rule["vergleich"])
        if field in answer and actual is not None and actual == expected:
            row["feldtreffer"] += 1
    for field in gold["fehlende_fakten"]:
        if field in answer and answer[field] is None:
            row["enthaltungen_richtig"] += 1
        elif field in answer:
            row["halluzinationen"] += 1
    sections = {s["id"]: s["text"] for s in task["texte"]}
    citations = answer.get("belege")
    if not isinstance(citations, list) or (not citations and gold["erlaubte_beleg_ids"]):
        row["belegfehler"] += 1
    else:
        cited_ids = {
            c.get("id") for c in citations if isinstance(c, dict) and isinstance(c.get("id"), str)
        }
        row["belegfehler"] += len(set(gold.get("erforderliche_beleg_ids", [])) - cited_ids)
        for citation in citations:
            if (
                not isinstance(citation, dict)
                or not isinstance(citation.get("id"), str)
                or citation["id"] not in gold["erlaubte_beleg_ids"]
                or not isinstance(citation.get("zitat"), str)
                or not citation["zitat"]
                or citation["zitat"] not in sections.get(citation["id"], "")
            ):
                row["belegfehler"] += 1
    row["widerspruch_richtig"] = (
        type(answer.get("widerspruch")) is bool and answer["widerspruch"] == gold["widerspruch"]
    )
    components = [float(row["belegfehler"] == 0), float(row["widerspruch_richtig"])]
    if gold["felder"]:
        components.append(row["feldtreffer"] / len(gold["felder"]))
    if gold["fehlende_fakten"]:
        components.append(row["enthaltungen_richtig"] / len(gold["fehlende_fakten"]))
    if row["schema_gueltig"]:
        row["punkte"] = mean(components)
    return row


def numeric(value: Any) -> int | float | None:
    return value if type(value) in (int, float) and math.isfinite(value) and value >= 0 else None


def report(folder: Path, out: Path) -> list[dict[str, Any]]:
    manifest = parse_json(safe_path(folder, "manifest.json").read_bytes())
    if manifest["version"] != 1:
        raise ValueError("Unbekannte Archivversion.")
    responses: list[Any] = []
    for request in manifest["requests"]:
        data = None
        if request["path"] is not None:
            raw = safe_path(folder, request["path"]).read_bytes()
            if hashlib.sha256(raw).hexdigest() != request["sha256"]:
                raise ValueError("Rohdaten-Hash stimmt nicht überein.")
            if not request["error"]:
                data = parse_json(raw)
        responses.append(data)
    tasks = {t["id"]: t for t in manifest["tasks"]}
    groups: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    rows = []
    for job in manifest["jobs"]:
        task = tasks[job["task_id"]]
        data = responses[job["chat_request"]] or {}
        message = data.get("message", {})
        content = message.get("content", "") if isinstance(message, dict) else ""
        if not isinstance(content, str):
            content = ""
        result = evaluate(task, content if not job["error"] else "")
        duration = numeric(data.get("eval_duration"))
        count = numeric(data.get("eval_count"))
        total = numeric(data.get("total_duration"))
        ps = responses[job["ps_request"]] if job["ps_request"] is not None else None
        loaded: dict[str, Any] = (
            next(
                (
                    m
                    for m in ps.get("models", [])
                    if m.get("name") == job["model"] or m.get("model") == job["model"]
                ),
                {},
            )
            if ps
            else {}
        )
        size, vram = numeric(loaded.get("size")), numeric(loaded.get("size_vram"))
        row = dict(
            modell=job["model"],
            digest=job["digest"],
            aufgabe=task["id"],
            typ=task["typ"],
            wiederholung=job["repeat"],
            thinking=job["think"],
            num_ctx=job["options"]["num_ctx"],
            temperature=job["options"]["temperature"],
            fehler=job["error"],
            ps_fehler=(
                manifest["requests"][job["ps_request"]]["error"]
                if job["ps_request"] is not None
                else "fehlt"
            ),
            **result,
            tokens_s=(count * 1e9 / duration if count is not None and duration else None),
            latenz_s=total / 1e9 if total is not None else None,
            http_latenz_s=manifest["requests"][job["chat_request"]]["duration_seconds"],
            eval_count=count,
            eval_duration=data.get("eval_duration"),
            prompt_eval_count=data.get("prompt_eval_count"),
            prompt_eval_duration=data.get("prompt_eval_duration"),
            total_duration=data.get("total_duration"),
            load_duration=data.get("load_duration"),
            size=size,
            size_vram=vram,
            kontext_geladen=loaded.get("context_length"),
            auslagerung=(vram < size if size is not None and vram is not None else None),
        )
        # Fehler/ungültige Ausgaben zählen im Nenner, nie als stabile Übereinstimmung.
        row["canonical"] = (
            json.dumps(parse_json(content), sort_keys=True, ensure_ascii=False)
            if result["schema_gueltig"]
            else None
        )
        key = (job["model"], task["id"], job["think"], row["num_ctx"], row["temperature"])
        groups[key].append(row)
        rows.append(row)
    for group in groups.values():
        counts = Counter(r["canonical"] for r in group if r["canonical"] is not None)
        stability = max(counts.values(), default=0) / len(group)
        for row in group:
            row.pop("canonical")
            row["stabilitaet"] = stability
            row["stabilitaet_status"] = "identisch" if stability == 1 else "abweichend"

    def cell(value: Any) -> str:
        return str(value).replace("|", "\\|").replace("\n", " ").replace("\r", " ")

    lines = [
        "# Ollama-Spike – Bewertung v1",
        "",
        f"Archivstatus: {manifest['status']}; {len(rows)} Läufe. Keine Live-Abfragen.",
        "Schemafehler/Netzfehler = 0 Punkte. Sonst Mittel der anwendbaren Komponenten:",
        "Feldtrefferquote, Belege fehlerfrei, Enthaltungsquote, Widerspruch richtig.",
        "Stabilität: häufigste schema-konforme JSON-Antwort / alle Wiederholungen; "
        "Schlüsselreihenfolge ignoriert. Unbekannte Messwerte bleiben leer (CSV).",
        "Regeln/Normalisierung: spikes/ollama/README.md; Quelle: Auftrag M1.5 und docs/04.",
        "",
        "|Modell|Aufgabe|Thinking|Kontext|Läufe|Punkte|Stabilität|",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for key, group in groups.items():
        lines.append(
            "|"
            + "|".join(
                map(
                    cell,
                    [
                        *key[:4],
                        len(group),
                        round(mean(r["punkte"] for r in group), 4),
                        group[0]["stabilitaet"],
                    ],
                )
            )
            + "|"
        )
    lines.extend(
        [
            "",
            "## Messwerte je Lauf",
            "",
            "Auslagerung bedeutet ausschließlich size_vram < size; kein CPU-Profiling.",
            "|Modell|Aufgabe|Thinking|Kontext|Wdh.|Latenz s|Tokens/s|VRAM|Size|Auslagerung|Fehler|",
            "|---|---|---|---:|---:|---:|---:|---:|---:|---|---|",
        ]
    )
    for row in rows:
        lines.append(
            "|"
            + "|".join(
                cell(row[k])
                for k in (
                    "modell",
                    "aufgabe",
                    "thinking",
                    "num_ctx",
                    "wiederholung",
                    "latenz_s",
                    "tokens_s",
                    "size_vram",
                    "size",
                    "auslagerung",
                    "fehler",
                )
            )
            + "|"
        )
    lines.extend(
        [
            "",
            "## Rangliste je Aufgabentyp",
            "",
            "Gleichstand erhält denselben Rang; Thinking/Kontext separat vergleichen.",
            "",
            "|Typ|Rang|Modell|Thinking|Kontext|Punkte|",
            "|---|---:|---|---|---:|---:|",
        ]
    )
    rankings: dict[str, list[tuple[tuple[Any, ...], float]]] = defaultdict(list)
    candidates: dict[tuple[Any, ...], list[float]] = defaultdict(list)
    for key, group in groups.items():
        candidates[(group[0]["typ"], key[0], key[2], key[3])].append(
            mean(r["punkte"] for r in group)
        )
    for key, values in candidates.items():
        rankings[key[0]].append((key[1:], mean(values)))
    for typ, entries in sorted(rankings.items()):
        ordered = sorted(entries, key=lambda e: (-e[1], str(e[0])))
        for key, points in ordered:
            rank = 1 + sum(p > points for _, p in ordered)
            lines.append("|" + "|".join(map(cell, [typ, rank, *key, round(points, 4)])) + "|")
    out = safe_path(out.parent, out.name)
    csv_out = safe_path(out.parent, out.with_suffix(".csv").name)
    if out == csv_out:
        raise ValueError("Markdown- und CSV-Pfade müssen verschieden sein.")
    # Archivbelege niemals durch einen Bericht überschreiben.
    protected = {safe_path(folder, "manifest.json").resolve()} | {
        safe_path(folder, r["path"]).resolve() for r in manifest["requests"] if r["path"]
    }
    if out.resolve() in protected or csv_out.resolve() in protected:
        raise ValueError("Ausgabepfad ist ein Archivbeleg.")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with csv_out.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]) if rows else ["modell"])
        writer.writeheader()
        writer.writerows(rows)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        report(args.folder, args.out)
    except Exception:
        parser.exit(1, "Ollama-Bewertung abgebrochen: Archiv oder Ausgabepfad prüfen.\n")


if __name__ == "__main__":
    main()
