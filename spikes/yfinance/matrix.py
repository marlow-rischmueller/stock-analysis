"""Offline-Feldmatrix aus archivierten Läufen, ohne automatische Verifikation."""

import argparse
import csv
import io
import json
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from spikes.yfinance.collect import ENDPOINTS

EXPECTED_FIELDS = {
    "analyst_price_targets": {"current", "mean", "high", "low", "median"},
    "upgrades_downgrades": {"Firm", "FromGrade", "ToGrade", "Action"},
}
VALUE_ENDPOINTS = {"analyst_price_targets", "recommendations", "recommendations_summary"}


def build_matrix(
    runs: Sequence[Path],
    *,
    prices_days: int = 5,
    quarterly_days: int = 120,
    analyst_days: int = 180,
) -> list[dict[str, Any]]:
    if not runs or min(prices_days, quarterly_days, analyst_days) < 0:
        raise ValueError("Mindestens ein Lauf und nichtnegative Schwellen erforderlich")
    loaded = [
        (run, json.loads((run / "manifest.json").read_text(encoding="utf-8"))) for run in runs
    ]
    loaded.sort(key=lambda pair: pair[1]["started_at"])
    fields = {e: set(EXPECTED_FIELDS.get(e, set())) for e in ENDPOINTS}
    tickers = set()
    for _, manifest in loaded:
        for record in manifest["records"]:
            fields.setdefault(record["endpoint"], set()).update(record["fields"])
            tickers.add(record["ticker"])
    result = []
    previous: dict[tuple[str, str], tuple[dict[str, Any], Any]] = {}
    for run, manifest in loaded:
        records = {(r["ticker"], r["endpoint"]): r for r in manifest["records"]}
        for ticker in sorted(tickers):
            for endpoint in ENDPOINTS:
                record = records.get((ticker, endpoint), {})
                newest = record.get("newest_date")
                threshold = (
                    prices_days
                    if endpoint == "history"
                    else quarterly_days
                    if endpoint.startswith("quarterly_")
                    else analyst_days
                    if endpoint in VALUE_ENDPOINTS | {"upgrades_downgrades"}
                    else None
                )
                age = (
                    (
                        datetime.fromisoformat(record["fetched_at"])
                        - datetime.fromisoformat(newest)
                    ).total_seconds()
                    / 86400
                    if newest
                    else None
                )
                stale = threshold is not None and age is not None and age > threshold
                raw_path = record.get("raw_path")
                payload = None
                if raw_path:
                    resolved = (run / raw_path).resolve()
                    if not resolved.is_relative_to(run.resolve()):
                        raise ValueError("Rohdatenpfad außerhalb des Laufs")
                    text = resolved.read_text(encoding="utf-8")
                    payload = (
                        json.loads(text)
                        if resolved.suffix == ".json"
                        else list(csv.DictReader(io.StringIO(text)))
                    )
                prior = previous.get((ticker, endpoint))
                schema_changed = bool(
                    prior and set(prior[0].get("columns", [])) != set(record.get("columns", []))
                )
                value_changed = bool(
                    prior
                    and endpoint in VALUE_ENDPOINTS
                    and payload is not None
                    and prior[1] is not None
                    and payload != prior[1]
                )
                for field in [None, *sorted(fields[endpoint])]:
                    status = (
                        record.get("status", "fehlend")
                        if field is None
                        else record.get("fields", {}).get(field, "fehlend")
                    )
                    if record.get("fehler"):
                        status = "fehlend"
                    if status == "vorhanden" and stale:
                        status = "veraltet"
                    result.append(
                        {
                            "lauf": str(run),
                            "ticker": ticker,
                            "feld": endpoint if field is None else f"{endpoint}.{field}",
                            "status": status,
                            "verifiziert": "unverifiziert",
                            "zeitbezug": newest or "unbekannt",
                            "alter_tage": age,
                            "schwelle_tage": threshold,
                            "schemaänderung": schema_changed,
                            "wertänderung": value_changed,
                            "endpunkt_laufzeit_s": record.get("duration_seconds"),
                            "laufzeit_s": manifest["duration_seconds"],
                            "fehlerquote": manifest["error_rate"],
                            "fehler": record.get("fehler", False),
                            "exceptiontyp": record.get("exception_type"),
                        }
                    )
                previous[ticker, endpoint] = record, payload
    return result


def write_matrix(rows: list[dict[str, Any]], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=False)
    columns = list(rows[0])
    with (out / "matrix.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)

    def cell(value: Any) -> str:
        return str(value if value is not None else "").replace("|", "\\|").replace("\n", " ")

    lines = [
        "# yfinance-Feldmatrix (unverifiziert)",
        "",
        "Quelle: Yahoo via yfinance (inoffiziell). Datum = Datenzeitbezug, nicht Abrufdatum.",
        "Undatierte Ziele/Konsense bleiben mit unbekanntem Alter; keine Aktualitätsbestätigung.",
        "Änderungen beziehen sich auf den vorherigen übergebenen Lauf.",
        "Fehlerquote = endgültig fehlgeschlagene Endpunkte / erfasste Endpunkte.",
        "Laufzeit enthält Pausen; Ereignis-/Periodenende ist kein Veröffentlichungsdatum.",
        "",
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
        *["| " + " | ".join(cell(r[c]) for c in columns) + " |" for r in rows],
    ]
    (out / "matrix.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs="+", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--prices-days", type=int, default=5)
    parser.add_argument("--quarterly-days", type=int, default=120)
    parser.add_argument("--analyst-days", type=int, default=180)
    args = parser.parse_args()
    rows = build_matrix(
        args.runs,
        prices_days=args.prices_days,
        quarterly_days=args.quarterly_days,
        analyst_days=args.analyst_days,
    )
    write_matrix(rows, args.out or args.runs[-1] / "matrix")


if __name__ == "__main__":
    main()
