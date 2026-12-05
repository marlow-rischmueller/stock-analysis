"""Offline coverage CLI: read local companyfacts, create one new Markdown/CSV file."""

import argparse
import csv
import gzip
import hashlib
import io
import json
import re
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from research.domain import Provider, SnapshotStatus, SourceSnapshot
from research.providers.sec.companyfacts import parse_companyfacts
from research.providers.sec.errors import SecError

from .engine import normalize
from .models import NORMALIZATION_VERSION, NormalizationResult


def coverage_rows(result: NormalizationResult, ticker: str) -> list[dict[str, Any]]:
    annual_ends = {
        v.period.end
        for m in result.metrics
        for v in m.values
        if v.period.kind == "FY" and v.period.fiscal_year is not None
    }
    rows = []
    for metric in result.metrics:
        annual = sorted(
            (
                v
                for v in metric.values
                if v.value is not None
                and v.period.fiscal_year is not None
                and (
                    v.period.kind == "FY"
                    or (v.period.kind == "instant" and v.period.end in annual_ends)
                )
            ),
            key=lambda v: v.period.end or date.min,
        )
        years = sorted({v.period.fiscal_year for v in annual if v.period.fiscal_year is not None})
        tags = [v.selected_tags for v in annual]
        changes = sum(a != b for a, b in zip(tags, tags[1:], strict=False))
        rows.append(
            dict(
                ticker=ticker,
                metric=metric.metric,
                status=metric.status,
                fy_count=len(years),
                oldest_year=min(years) if years else "",
                newest_year=max(years) if years else "",
                tag_changes=changes,
                tag_history="; ".join(
                    f"{v.period.fiscal_year}: {', '.join(v.selected_tags)}" for v in annual
                ),
                ttm_status=metric.ttm.status,
                ttm_reason=metric.ttm.reason or "",
                as_of=result.as_of.isoformat(),
                normalization_version=result.normalization_version,
            )
        )
    return rows


def write_report(
    companyfacts: Path,
    as_of: date,
    out: Path,
    *,
    sic: dict[str, int] | None = None,
) -> None:
    """No repository, settings, network, or raw data writes; out must be new."""
    if out.suffix.lower() not in {".md", ".csv"}:
        raise ValueError("Report output must be Markdown or CSV")
    if out.exists() or out.is_symlink():
        raise FileExistsError("Report output must be new")
    if not companyfacts.is_dir() or companyfacts.is_symlink():
        raise ValueError("Companyfacts directory required")
    rows = []
    for folder in sorted(companyfacts.iterdir()):
        if not folder.is_dir() or folder.is_symlink():
            continue
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", folder.name):
            raise ValueError("Invalid ticker directory")
        candidates = [
            p
            for p in (folder / "companyfacts.json", folder / "companyfacts.json.gz")
            if p.exists() or p.is_symlink()
        ]
        if not candidates:
            continue
        if len(candidates) != 1 or candidates[0].is_symlink():
            raise ValueError("Exactly one regular companyfacts file per ticker required")
        path = candidates[0]
        raw = path.read_bytes()
        body = gzip.decompress(raw) if raw.startswith(b"\x1f\x8b") else raw
        digest = hashlib.sha256(raw).hexdigest()
        snapshot = SourceSnapshot(
            id=f"offline:{digest}",
            provider=Provider.SEC,
            endpoint="offline/companyfacts",
            fetched_at=datetime.fromtimestamp(path.stat().st_mtime, UTC),
            sha256=digest,
            byte_count=len(raw),
            raw_path=f"{folder.name}/{path.name}",
            status=SnapshotStatus.SUCCESS,
        )
        parsed = parse_companyfacts(body, folder.name, snapshot)
        result = normalize(parsed.facts, as_of, sic=(sic or {}).get(folder.name))
        for row in coverage_rows(result, folder.name):
            row["parser_skipped"] = json.dumps(parsed.skipped, sort_keys=True)
            rows.append(row)
    if not rows:
        raise ValueError("No companyfacts files found")
    # Render before creating anything; exclusive creation also protects against races.
    if out.suffix.lower() == ".csv":
        buffer = io.StringIO(newline="")
        writer = csv.DictWriter(buffer, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
        rendered = buffer.getvalue()
    else:
        fields = (
            "ticker",
            "metric",
            "status",
            "fy_count",
            "oldest_year",
            "newest_year",
            "tag_changes",
            "tag_history",
            "parser_skipped",
        )
        lines = [
            "# XBRL-Abdeckung v1",
            "",
            f"Stichtag: {as_of.isoformat()} (einschließlich UTC-Tagesende). "
            f"Normalisierung: {NORMALIZATION_VERSION}.",
            "",
            "Quelle: lokale SEC-companyfacts, M2.3-Parser. FY-Anzahl zählt vorhandene "
            "FY-Werte bzw. Stände am Geschäftsjahresende, keine TTM-Summen. "
            "Tag-Wechsel zählen Wechsel zwischen vorhandenen FY-Werten. "
            "Offline-Snapshots verwenden Dateizeit und Rohdatei-Hash; "
            "dies ist kein belegter SEC-Abrufzeitpunkt.",
            "",
            "|" + "|".join(fields) + "|",
            "|" + "|".join("---" for _ in fields) + "|",
        ]
        lines.extend(
            "|" + "|".join(str(row[f]).replace("|", "\\|") for f in fields) + "|" for row in rows
        )
        rendered = "\n".join(lines) + "\n"
    with out.open("x", encoding="utf-8", newline="") as stream:
        stream.write(rendered)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--companyfacts", type=Path, required=True)
    parser.add_argument("--sic", type=Path, help="JSON: ticker -> submissions SIC code")
    parser.add_argument("--as-of", type=date.fromisoformat, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        codes = None
        if args.sic:
            data = json.loads(args.sic.read_bytes())
            if not isinstance(data, dict):
                raise ValueError("SIC mapping required")
            codes = {}
            for ticker, code in data.items():
                if isinstance(code, str) and re.fullmatch(r"[0-9]{1,4}", code):
                    code = int(code)
                if type(code) is not int or not 1 <= code <= 9999:
                    raise ValueError("Invalid SIC code")
                codes[ticker] = code
        write_report(args.companyfacts, args.as_of, args.out, sic=codes)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, SecError):
        print("XBRL-Bericht abgebrochen: Eingaben oder neue Ausgabedatei prüfen.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
