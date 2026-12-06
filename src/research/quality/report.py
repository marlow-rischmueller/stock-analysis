"""Offline Markdown quality report from local SEC companyfacts; creates one new file."""

import argparse
import calendar
import gzip
import hashlib
import json
import re
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Literal

from research.domain import Provider, SnapshotStatus, SourceSnapshot
from research.normalization import normalize
from research.normalization.models import NormalizationResult
from research.providers.sec.companyfacts import parse_companyfacts
from research.providers.sec.errors import SecError

from .engine import evaluate
from .models import QUALITY_VERSION, FilingExpectation, QualityResult


def expected_schedule(result: NormalizationResult) -> tuple[FilingExpectation, ...]:
    """Conservative calendar-month-end projection, explicitly marked as an assumption.

    No projection for ambiguous, changing or 52/53-week calendars. Callers with an
    official filing calendar should pass explicit expectations to evaluate instead.
    """
    annual = [
        v.period
        for m in result.metrics
        for v in m.values
        if v.period.kind == "FY"
        and v.value is not None
        and v.period.calendar_issue is None
        and v.period.start
        and v.period.end
    ]
    if not annual:
        return ()
    anchor = max(annual, key=lambda p: p.end or date.min)
    assert anchor.end is not None and anchor.start is not None
    if (
        anchor.end.day != calendar.monthrange(anchor.end.year, anchor.end.month)[1]
        or anchor.start.day != 1
        or (anchor.end - anchor.start).days + 1 in {364, 371}
    ):
        return ()
    facts = tuple(f for m in result.metrics for v in m.values for f in v.inputs)
    expectations = []
    step = 0
    while True:
        month_index = anchor.end.year * 12 + anchor.end.month - 1 + step * 3
        year, month_zero = divmod(month_index, 12)
        if year > 9999:
            break
        month = month_zero + 1
        end = date(year, month, calendar.monthrange(year, month)[1])
        if end > result.as_of.date():
            break
        form: Literal["10-K", "10-Q"] = "10-K" if step % 4 == 0 else "10-Q"
        matching = [
            f.filed_at
            for f in facts
            if f.period_end == end
            and f.form.removesuffix("/A") == form
            and f.filed_at <= result.as_of
        ]
        expectations.append(
            FilingExpectation(
                period_end=end,
                form=form,
                filed_at=min(matching) if matching else None,
                basis="assumed_calendar_month_end_from_latest_FY",
            )
        )
        step += 1
    return tuple(expectations)


def _cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _render(ticker: str, result: QualityResult, skipped: dict[str, int]) -> list[str]:
    labels = {
        "completeness": "Vollständigkeit",
        "sources": "Quellenqualität",
        "freshness": "Aktualität",
        "reconciliation": "Abgleich",
        "history": "Historie",
    }
    score = f"{result.score:.2f}" if result.score is not None else "nicht bewertbar"
    lines = [
        f"## {ticker}",
        "",
        f"Indikator: {score}/100; Abdeckung: {result.coverage} %. "
        "Gewichte unvalidiert; Data Quality separat von Unternehmensqualität/Bewertung.",
        f"Bewertungssperre: {'ja' if result.valuation_blocked else 'nein'}.",
        *[f"- {_cell(reason)}" for reason in result.blocking_reasons],
        f"Parser übersprungen: {_cell(json.dumps(skipped, sort_keys=True))}",
        "",
        "|Teilwert|Punkte|Gewicht|Effektiv|Formel|Inputs / Begründung|",
        "|---|---|---|---|---|---|",
    ]
    for part in result.components:
        inputs = "; ".join(f"{key}={value}" for key, value in part.inputs)
        points = f"{part.score:.2f}" if part.score is not None else "nicht bewertbar"
        lines.append(
            "|"
            + "|".join(
                _cell(v)
                for v in (
                    labels[part.name],
                    points,
                    part.weight,
                    f"{part.effective_weight * 100:.2f}%",
                    part.formula,
                    f"{inputs}; {part.reason}",
                )
            )
            + "|"
        )
    lines.extend(
        [
            "",
            "|Schwere|Regel|Status|Kennzahl / Periode|Messwerte|Toleranz|Begründung|Herkunft|",
            "|---|---|---|---|---|---|---|---|",
        ]
    )
    for finding in result.findings:
        origin = "; ".join(p.model_dump_json() for p in finding.provenance) or "keine Wertquelle"
        lines.append(
            "|"
            + "|".join(
                _cell(v)
                for v in (
                    finding.severity,
                    finding.rule_id,
                    finding.status,
                    f"{finding.metric}: {finding.period.model_dump_json()}"
                    + (
                        "; betroffene Perioden: "
                        + ", ".join(p.model_dump_json() for p in finding.affected_periods)
                        if finding.affected_periods
                        else ""
                    ),
                    "; ".join(f"{k}={v}" for k, v in finding.measured),
                    finding.tolerance,
                    finding.reason,
                    origin,
                )
            )
            + "|"
        )
    lines.extend(["", "Konfiguration: `" + result.config.model_dump_json() + "`", ""])
    return lines


def write_report(
    companyfacts: Path, as_of: date, out: Path, *, sic: dict[str, int] | None = None
) -> None:
    """Read raw snapshots without archive/repository/settings; never overwrite output."""
    if out.exists() or out.is_symlink():
        raise FileExistsError("Report output must be new")
    if out.suffix.lower() != ".md" or not companyfacts.is_dir() or companyfacts.is_symlink():
        raise ValueError("Markdown output and regular companyfacts directory required")
    lines = [
        "# Datenqualität",
        "",
        f"Version: {QUALITY_VERSION}; Stichtag: {as_of} (einschließlich UTC-Tagesende).",
        "",
        "Lokale SEC-companyfacts → M2.3 → M2.4 → M2.6. Offline-Dateizeit ist kein "
        "belegter SEC-Abrufzeitpunkt. Kursdaten/Zweitquelle nicht mitgeliefert; "
        "kein Live-Abruf. Einreichungsplan gegebenenfalls als Monatsend-Projektion "
        "gekennzeichnet; unbekannter Filer-Status konservativ 45/90 Tage.",
        "",
    ]
    count = 0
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
        if len(candidates) != 1 or candidates[0].is_symlink() or not candidates[0].is_file():
            raise ValueError("Exactly one regular companyfacts file required")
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
        normalized = normalize(parsed.facts, as_of, sic=(sic or {}).get(folder.name))
        quality = evaluate(
            normalized, expected_filings=expected_schedule(normalized), source_facts=parsed.facts
        )
        lines.extend(_render(folder.name, quality, parsed.skipped))
        count += 1
    if not count:
        raise ValueError("No companyfacts files found")
    rendered = "\n".join(lines) + "\n"
    with out.open("x", encoding="utf-8", newline="") as stream:
        stream.write(rendered)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--companyfacts", type=Path, required=True)
    parser.add_argument("--sic", type=Path)
    parser.add_argument("--as-of", type=date.fromisoformat, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.sic.read_bytes()) if args.sic else {}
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
        print(
            "Qualitätsbericht abgebrochen: Eingaben oder neue Ausgabedatei prüfen.", file=sys.stderr
        )
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
