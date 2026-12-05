"""Offline-Abdeckungsmatrix v1; Rohbelege bleiben unverändert."""

import csv
import hashlib
import json
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any

from spikes.sec.collect import SOURCE, SafeParser, contained, decoded

TAGS = {
    "revenue": [
        "us-gaap:Revenues",
        "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax",
        "us-gaap:RevenueFromContractWithCustomerIncludingAssessedTax",
        "us-gaap:SalesRevenueNet",
    ],
    "net_income": ["us-gaap:NetIncomeLoss"],
    "operating_income": ["us-gaap:OperatingIncomeLoss"],
    "eps_diluted": ["us-gaap:EarningsPerShareDiluted"],
    "assets": ["us-gaap:Assets"],
    "liabilities": ["us-gaap:Liabilities"],
    "equity": [
        "us-gaap:StockholdersEquity",
        "us-gaap:StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
    ],
    "cash": ["us-gaap:CashAndCashEquivalentsAtCarryingValue"],
    "cfo": ["us-gaap:NetCashProvidedByUsedInOperatingActivities"],
    "capex": ["us-gaap:PaymentsToAcquirePropertyPlantAndEquipment"],
    "long_term_debt": ["us-gaap:LongTermDebt", "us-gaap:LongTermDebtNoncurrent"],
    "shares": ["dei:EntityCommonStockSharesOutstanding", "us-gaap:CommonStockSharesOutstanding"],
}
INSTANT = {"assets", "liabilities", "equity", "cash", "long_term_debt", "shares"}


@dataclass(frozen=True)
class PeriodWindows:
    q_min: int = 75
    q_max: int = 105
    h1_min: int = 160
    h1_max: int = 200
    m9_min: int = 250
    m9_max: int = 290
    fy_min: int = 350
    fy_max: int = 380

    def __post_init__(self) -> None:
        values = list(asdict(self).values())
        if any(type(v) is not int or v <= 0 for v in values) or values != sorted(set(values)):
            raise ValueError("Ungültige Periodenfenster.")


WINDOWS = PeriodWindows()


def period_type(fact: dict[str, Any], windows: PeriodWindows = WINDOWS) -> str:
    if not fact.get("start"):
        return "instant"
    length = (date.fromisoformat(fact["end"]) - date.fromisoformat(fact["start"])).days + 1
    if windows.q_min <= length <= windows.q_max:
        return "Q"
    if windows.h1_min <= length <= windows.h1_max or windows.m9_min <= length <= windows.m9_max:
        return "YTD"
    if windows.fy_min <= length <= windows.fy_max:
        return "FY"
    return "other"


def coverage(
    company: dict[str, Any],
    priorities: dict[str, list[str]] | None = None,
    *,
    windows: PeriodWindows = WINDOWS,
) -> list[dict[str, Any]]:
    rows = []
    for metric, alternatives in (TAGS if priorities is None else priorities).items():
        units: dict[str, list[dict[str, Any]]] = {}
        tag = None
        for candidate in alternatives:
            namespace, name = candidate.split(":", 1)
            possible = company.get("facts", {}).get(namespace, {}).get(name, {}).get("units", {})
            if any(possible.values()):
                tag, units = candidate, possible
                break
        entries = [
            (unit, f)
            for unit, values in units.items()
            for f in values
            if f.get("form") in ("10-K", "10-Q", "10-K/A", "10-Q/A")
        ]
        groups: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
        kinds: dict[str, int] = defaultdict(int)
        for unit, fact in entries:
            kinds[period_type(fact, windows)] += 1
            groups[(unit, fact.get("start", ""), fact["end"])].append(fact)
        examples = []
        latest = []
        for (unit, start, end), versions in groups.items():
            ordered = sorted(versions, key=lambda f: (f.get("filed", ""), f.get("accn", "")))
            latest.append((unit, ordered[-1]))
            if (
                len({v["val"] for v in versions}) > 1
                and len({(v.get("accn"), v.get("filed")) for v in versions}) > 1
            ):
                examples.append(
                    dict(
                        unit=unit,
                        start=start,
                        end=end,
                        values=[v["val"] for v in ordered],
                        filings=[dict(accn=v.get("accn"), filed=v.get("filed")) for v in ordered],
                    )
                )
        annual = [
            (u, f)
            for u, f in latest
            if f["form"] in ("10-K", "10-K/A")
            and (period_type(f, windows) == "FY" or (metric in INSTANT and f.get("fp") == "FY"))
        ]
        quarters = {
            (u, f.get("start", ""), f["end"])
            for u, f in latest
            if period_type(f, windows) == "Q"
            or (metric in INSTANT and f.get("fp") in ("Q1", "Q2", "Q3", "Q4"))
        }
        q4 = []
        if metric not in INSTANT:
            for unit, fy in sorted(annual, key=lambda v: v[1]["end"], reverse=True):
                item: dict[str, Any] = dict(
                    end=fy["end"], unit=unit, status="nicht ableitbar", value=None
                )
                # Nur dieselbe Filing-Version: keine stille Vermischung von Restatements.
                qs = sorted(
                    (
                        f
                        for u, f in latest
                        if u == unit
                        and period_type(f, windows) == "Q"
                        and fy["start"] <= f["start"] <= f["end"] < fy["end"]
                        and f.get("accn") == fy.get("accn")
                        and f.get("filed") == fy.get("filed")
                        and f.get("accn")
                        and f.get("filed")
                    ),
                    key=lambda f: f["start"],
                )
                if metric != "eps_diluted" and len(qs) == 3 and qs[0]["start"] == fy["start"]:
                    gaps = [
                        (
                            date.fromisoformat(qs[i + 1]["start"])
                            - date.fromisoformat(qs[i]["end"])
                        ).days
                        for i in range(2)
                    ]
                    tail = (date.fromisoformat(fy["end"]) - date.fromisoformat(qs[-1]["end"])).days
                    if gaps == [1, 1] and windows.q_min <= tail <= windows.q_max:
                        ytd = [
                            f
                            for u, f in latest
                            if u == unit
                            and f.get("start") == fy["start"]
                            and f["end"] == qs[-1]["end"]
                            and f.get("accn") == fy.get("accn")
                            and f.get("filed") == fy.get("filed")
                        ]
                        total = sum(f["val"] for f in qs)
                        if not ytd or all(f["val"] == total for f in ytd):
                            item.update(
                                status="abgeleitet",
                                value=fy["val"] - total,
                                accn=fy["accn"],
                                filed=fy["filed"],
                                quarters=[f["val"] for f in qs],
                            )
                q4.append(item)
        ends = [f["end"] for _, f in entries]
        rows.append(
            dict(
                metric=metric,
                tag=tag,
                status="vorhanden" if entries else "fehlend",
                fy_count=len({(u, f["end"]) for u, f in annual}),
                quarter_count=len(quarters),
                oldest=min(ends) if ends else None,
                newest=max(ends) if ends else None,
                units=sorted(units),
                period_types=dict(kinds),
                restatements=len(examples),
                restatement_examples=examples,
                q4=q4,
            )
        )
    return rows


def report(
    folder: Path,
    out: Path,
    priorities: dict[str, list[str]] | None = None,
    *,
    windows: PeriodWindows = WINDOWS,
) -> None:
    """--out ist die Markdown-Datei; CSV erhält denselben Stamm. Kein Netzwerk."""
    manifest = json.loads(contained(folder, "manifest.json").read_text(encoding="utf-8"))
    mappings = json.loads(contained(folder, "mapping.json").read_text(encoding="utf-8"))
    records = manifest["records"]
    rows = []
    notes = []
    for mapping in mappings:
        ticker = mapping["ticker"]
        path = f"{ticker}/companyfacts.json"
        record = next(
            (r for r in reversed(records) if r.get("path") == path and not r["error"]), None
        )
        if record:
            raw = contained(folder, path).read_bytes()
            if hashlib.sha256(raw).hexdigest() != record["sha256"]:
                raise ValueError("Rohdaten-Hash stimmt nicht überein.")
            company = json.loads(decoded(raw, record["content_encoding"]))
        else:
            company = {}
            notes.append(f"{ticker}: Companyfacts nicht verfügbar.")
        current = coverage(company, priorities, windows=windows)
        for row in current:
            rows.append(dict(ticker=ticker, source=SOURCE, **row))
        missing = ", ".join(r["metric"] for r in current if r["status"] == "fehlend") or "keine"
        if ticker in ("JPM", "O", "BRK-B"):
            notes.append(
                f"{ticker} (Bank/REIT/Mischkonzern): fehlende Konzepte: {missing}; "
                "sektorales Modell separat prüfen."
            )
        notes.append(
            f"{ticker}: SEC-Ticker {mapping.get('sec_ticker', 'unbekannt')}; "
            f"CIK {mapping.get('cik', 'unbekannt')}; "
            f"Share Classes {mapping.get('share_classes', [])}."
        )
    lines = [
        "# SEC EDGAR – Abdeckungsmatrix v1",
        "",
        "Quelle: SEC EDGAR. Offline-Auswertung; keine Produktivnormalisierung.",
        "",
        f"Periodenfenster (inklusive Tage): {asdict(windows)}; FY nur 10-K/Amendment.",
        f"Tag-Prioritäten v1: {TAGS if priorities is None else priorities}",
        "Instant-Fakten: FY/Quartal nur laut fp; Jahreszahlen können bei Quartalsberichten fehlen.",
        "Q4 nur mit drei lückenlosen diskreten Quartalen derselben Filing-Version/Einheit; "
        "keine YTD-Subtraktion für fehlende Quartale. EPS wird nicht additiv abgeleitet.",
        "Abweichende Restatements je Einheit und Periode; Beispiele vollständig in CSV. "
        "Geschäftsjahre/Quartale je Einheit gezählt.",
        "",
        "|Ticker|Konzept|Tag|Status|FY|Quartale|Ältestes|Neuestes|Einheiten|Restatements|Q4|",
        "|---|---|---|---|---:|---:|---|---|---|---:|---|",
    ]
    for r in rows:
        lines.append(
            "|"
            + "|".join(
                str(r[k])
                for k in (
                    "ticker",
                    "metric",
                    "tag",
                    "status",
                    "fy_count",
                    "quarter_count",
                    "oldest",
                    "newest",
                    "units",
                    "restatements",
                    "q4",
                )
            )
            + "|"
        )
    lines.extend(
        [
            "",
            *notes,
            "",
            f"HTTP-Versuche: {len(records)}; archivierte Bytes (inkl. Fehler): "
            f"{sum(r['size'] for r in records if r.get('path'))}.",
            "10-Jahres-Ziel: ältestes/neuestes Periodenende und FY-Anzahl prüfen; "
            "Lücken bleiben sichtbar. Historische Submissions-Shards werden nicht nachgeladen.",
        ]
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.is_symlink() or out.with_suffix(".csv").is_symlink():
        raise ValueError("Ausgabe-Symlink gesperrt.")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with out.with_suffix(".csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]) if rows else ["ticker", "source"])
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
                    for k, v in row.items()
                }
            )


def main() -> None:
    parser = SafeParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--tags", type=Path, help="JSON: Metrik-ID → geordnete namespace:Tag-Liste")
    parser.add_argument(
        "--windows", type=Path, help="JSON mit überschriebenen PeriodWindows-Feldern"
    )
    args = parser.parse_args()
    failed = False
    try:
        report(
            args.folder,
            args.out,
            json.loads(args.tags.read_text(encoding="utf-8")) if args.tags else None,
            windows=PeriodWindows(**json.loads(args.windows.read_text(encoding="utf-8")))
            if args.windows
            else WINDOWS,
        )
    except Exception:
        failed = True
    if failed:
        parser.exit(1, "SEC-Analyse abgebrochen: Archiv oder Ausgabepfad prüfen.\n")


if __name__ == "__main__":
    main()
