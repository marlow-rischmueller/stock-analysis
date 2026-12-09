"""Offline Markdown quality report from local SEC companyfacts; creates one new file."""

import argparse
import calendar
import gzip
import hashlib
import json
import re
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Literal, NamedTuple

from research.domain import FinancialFact, Provider, SnapshotStatus, SourceSnapshot
from research.normalization import normalize
from research.normalization.models import NormalizationResult
from research.normalization.periods import anniversary
from research.providers.sec.companyfacts import parse_companyfacts
from research.providers.sec.errors import SecError

from .engine import evaluate
from .models import QUALITY_VERSION, FilingExpectation, QualityResult, ScheduleConfig

DEFAULT_SCHEDULE = ScheduleConfig()


def _add_months(day: date, months: int) -> date:
    """Same day of month (month end stays month end), clamped to the target month."""
    year, month_zero = divmod(day.year * 12 + day.month - 1 + months, 12)
    last = calendar.monthrange(year, month_zero + 1)[1]
    month_end = day.day == calendar.monthrange(day.year, day.month)[1]
    return date(year, month_zero + 1, last if month_end else min(day.day, last))


def _is_month_end(day: date) -> bool:
    return day.day == calendar.monthrange(day.year, day.month)[1]


class _Filing(NamedTuple):
    accession: str
    form: str
    end: date
    filed_at: datetime
    has_duration: bool


def schedule_assessment(
    result: NormalizationResult, config: ScheduleConfig = DEFAULT_SCHEDULE
) -> tuple[tuple[FilingExpectation, ...], str | None]:
    """Filing expectations derived from observed 10-Q/10-K period ends (M2.13).

    Anchor: latest unambiguous FY. Each further quarter is projected from the previous
    expected end (3 months, or 13 weeks for 52/53-week years; FY ends via the M2.4
    anniversary rule) and matched to the closest observed period end within
    ``match_window_days``. One filing (accession) is one candidate with the latest end
    of its reported durations and satisfies at most one expectation. Fiscal-year
    changes, equidistant candidates and observed ends outside every window make the plan
    not assessable (empty plan plus reason) instead of guessing.
    """
    values = [v for m in result.metrics for v in m.values]
    annual = [
        v.period
        for v in values
        if v.period.kind == "FY"
        and v.value is not None
        and v.period.calendar_issue is None
        and v.period.start
        and v.period.end
        # Only annual reports anchor the fiscal year (no trailing 12 months from 10-Qs).
        and any(f.form.removesuffix("/A") == "10-K" for f in v.inputs)
    ]
    if not annual:
        return (), "no_unambiguous_fiscal_year_anchor"
    anchor = max(annual, key=lambda p: (p.end or date.min, p.start or date.min))
    assert anchor.end is not None and anchor.start is not None
    facts = [f for v in values for f in v.inputs if f.filed_at <= result.as_of]
    if any(
        v.period.calendar_issue == "fiscal_year_change"
        and v.period.end is not None
        and v.period.end > anchor.end
        for v in values
    ) or any(
        f.form.removesuffix("/A") in {"10-KT", "10-QT"} and f.period_end > anchor.end for f in facts
    ):
        return (), "fiscal_year_change_after_latest_FY"
    # One filing (accession) = one candidate. Its own period end is the latest end of its
    # reported durations; instants are comparatives or cover-page dates (e.g. shares
    # outstanding) and only serve as fallback for filings without durations. Cover-page
    # (dei) instants are dated after the period end and never give a period end; a filing
    # with neither durations nor financial-statement instants is ignored (M2.17).
    grouped: dict[str, list[FinancialFact]] = {}
    for fact in facts:
        if fact.form.removesuffix("/A") in {"10-Q", "10-K"}:
            grouped.setdefault(fact.accession, []).append(fact)
    filings: list[_Filing] = []
    for accession, group in grouped.items():
        durations = [f.period_end for f in group if f.period_start is not None]
        instants = [f.period_end for f in group if f.period_start is None and f.taxonomy != "dei"]
        forms = {f.form.removesuffix("/A") for f in group}
        if len(forms) != 1:
            return (), f"ambiguous_form: {accession}"
        if not durations and not instants:
            continue
        filings.append(
            _Filing(
                accession=accession,
                form=forms.pop(),
                end=max(durations or instants),
                filed_at=min(f.filed_at for f in group),
                has_duration=bool(durations),
            )
        )
    filings.sort(key=lambda f: (f.end, f.filed_at, f.accession))
    weekly = (anchor.end - anchor.start).days + 1 in {364, 371}
    exact = (
        not weekly
        and _is_month_end(anchor.end)
        and all(
            _is_month_end(f.end)
            for f in filings
            if f.form == "10-Q" and f.has_duration and anchor.start <= f.end <= anchor.end
        )
    )
    window = timedelta(days=config.match_window_days)
    later = [f for f in filings if f.end > anchor.end]
    annual_filed = [f for f in filings if f.form == "10-K" and f.end == anchor.end]
    used = {f.accession for f in annual_filed}
    expectations = [
        FilingExpectation(
            period_end=anchor.end,
            form="10-K",
            filed_at=min((f.filed_at for f in annual_filed), default=None),
            basis="observed_fiscal_year_end",
        )
    ]
    windows: list[tuple[date, date]] = []
    previous = anchor.end
    step = 1
    while previous.year < 9998:
        form: Literal["10-K", "10-Q"] = "10-K" if step % 4 == 0 else "10-Q"
        if form == "10-K":
            nominal = anniversary(anchor.end, anchor.end.year + step // 4, weekly)
        elif exact:
            # Month-end calendar: quarter ends follow the anchor's month ends, even after an
            # observed quarter that closed before the month end (M2.17).
            nominal = _add_months(anchor.end, 3 * step)
        elif weekly:
            nominal = previous + timedelta(days=config.weekly_quarter_days)
        else:
            nominal = _add_months(previous, 3)
        low, high = nominal - window, nominal + window
        candidates = [
            f for f in later if f.form == form and low <= f.end <= high and f.accession not in used
        ]
        ends = sorted({f.end for f in candidates}, key=lambda d: (abs((d - nominal).days), d))
        if len(ends) > 1 and abs((ends[0] - nominal).days) == abs((ends[1] - nominal).days):
            return (), f"ambiguous_period_end: {ends[0]}/{ends[1]} near {nominal}"
        if ends:
            # Original and amendments of the same period: earliest filing counts.
            matched = [f for f in candidates if f.end == ends[0]]
            used.update(f.accession for f in matched)
            expectation = FilingExpectation(
                period_end=ends[0],
                form=form,
                filed_at=min(f.filed_at for f in matched),
                basis="observed_period_end",
            )
            previous = ends[0]
        elif nominal > result.as_of.date():
            break
        else:
            # Unobserved: month-end calendars keep the exact month end; otherwise the
            # latest end inside the window, so the deadline is never earlier than possible.
            expectation = FilingExpectation(
                period_end=nominal if exact else high,
                form=form,
                basis="projected_calendar_month_end"
                if exact
                else "projected_from_observed_cadence",
            )
            previous = nominal
        windows.append((low, high))
        expectations.append(expectation)
        step += 1
    unexplained = sorted(
        {
            f.end
            for f in later
            if f.has_duration
            and f.accession not in used
            and not any(lo <= f.end <= hi for lo, hi in windows)
        }
    )
    if unexplained:
        return (
            (),
            f"unexpected_period_end: {unexplained[0]} (cadence break, e.g. fiscal year change)",
        )
    return tuple(expectations), None


def expected_schedule(
    result: NormalizationResult, config: ScheduleConfig = DEFAULT_SCHEDULE
) -> tuple[FilingExpectation, ...]:
    """Derived plan or empty (freshness not assessable); see ``schedule_assessment``."""
    return schedule_assessment(result, config)[0]


def schedule_lines(
    result: NormalizationResult, config: ScheduleConfig = DEFAULT_SCHEDULE
) -> list[str]:
    plan, reason = schedule_assessment(result, config)
    if reason is not None:
        return [f"Einreichungsplan: nicht bewertbar – {_cell(reason)}.", ""]
    bases = ", ".join(sorted({e.basis for e in plan}))
    return [
        f"Einreichungsplan: {len(plan)} Erwartungen aus beobachteten Periodenenden "
        f"(Fenster ±{config.match_window_days} Tage); Herkunft: {bases}.",
        "",
    ]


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
        "kein Live-Abruf. Einreichungsplan aus beobachteten Periodenenden abgeleitet "
        "und je Erwartung mit Herkunft gekennzeichnet; unbekannter Filer-Status "
        "konservativ 45/90 Tage.",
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
        lines.extend(schedule_lines(normalized))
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
