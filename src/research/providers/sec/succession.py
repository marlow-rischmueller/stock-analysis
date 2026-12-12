"""Belegte SEC-Nachfolge (M2.14b2a, E44/E63/E80): ableiten, nur auf Bestätigung verknüpfen.

``derive_succession_candidates`` ist rein und schlägt nur vor (Status ``proposed``
bzw. ``ambiguous``). ``confirm_succession`` erzeugt Domänenobjekte
(Vertrag ``research.domain.CONTRACT_VERSION``) erst auf ausdrücklichen Aufruf und
schreibt sie in genau einem Repository-Batch. Vergleichbarkeit entsteht nie
automatisch.
"""

import hashlib
import html
import json
import re
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from typing import Any, Literal, get_args

from research.domain import (
    CompanyLink,
    HistoryContinuity,
    IssuerCikLink,
    validate_issuer_cik_links,
)
from research.domain.models import StructureEventKind
from research.storage.repository import Repository, StorageModel

from .submissions import filed_timestamp
from .tickers import normalize_cik

SUCCESSION_FORMS = frozenset({"8-K12B", "8-K12G3", "8-K12B/A", "8-K12G3/A"})
# Signal (a): Berichte des Nachfolgers, deren Accession-Präfix eine bekannte CIK ist.
PREFIX_SIGNAL_FORMS = frozenset({"10-K", "10-Q", "8-K", "10-K/A", "10-Q/A", "8-K/A"})
# Signal (b): periodische Berichte des Vorgängers einschließlich Übergangsberichten
# (10-KT/10-QT bei Geschäftsjahreswechsel) und Amendments. Maßgeblich ist das
# Periodenende (reportDate): ein späteres Amendment für eine frühere Periode beendet die
# Reihe nicht, eines für eine spätere Periode zeigt, dass sie fortbesteht.
ANNUAL_FORMS = frozenset({"10-K", "10-K/A", "10-KT", "10-KT/A"})
QUARTERLY_FORMS = frozenset({"10-Q", "10-Q/A", "10-QT", "10-QT/A"})
PERIODIC_FORMS = ANNUAL_FORMS | QUARTERLY_FORMS
# 52/53-Wochen-Perioden enden bis zu sechs Tage neben dem Kalenderstichtag (vgl. M2.13);
# eine solche Periode gilt noch als vor dem Ereignis abgeschlossen.
DEFAULT_PERIOD_TOLERANCE_DAYS = 7
# Periodische Berichte erscheinen mindestens quartalsweise; liegt das letzte Periodenende
# mehr als zwei Quartale (~200 Tage) vor dem Ereignis, endete die Berichtsreihe früher
# und belegt keine Nachfolge.
DEFAULT_MAX_PREDECESSOR_GAP_DAYS = 200
# Reine Jahresberichts-Reihe (kein Quartalsbericht mit Periodenende im Jahresfenster):
# ein Geschäftsjahr (365) + längste reguläre 10-K-Frist (90 Tage, non-accelerated filer,
# Form 10-K General Instruction A) + 52/53-Wochen-Toleranz (7) = 462, aufgerundet 465.
# So fehlt ein Jahresberichts-Filer nicht systematisch, dessen Ereignis nach dem nächsten
# Geschäftsjahresende, aber vor Einreichung des nächsten 10-K liegt.
DEFAULT_MAX_ANNUAL_GAP_DAYS = 465
# Mindestlänge des wörtlichen Auszugs (ohne Leerraum), damit Allerweltswörter nicht belegen.
MIN_EXCERPT_CHARS = 20
_STRUCTURE_KINDS = frozenset(get_args(StructureEventKind))


@dataclass(frozen=True)
class SubmissionRecord:
    accession: str
    form: str
    filing_date: date
    filed_at: datetime
    report_date: date | None


@dataclass(frozen=True)
class FormerName:
    """Frühere Bezeichnung derselben CIK: belegt nur eine Namensänderung."""

    name: str
    valid_from: date | None
    valid_to: date | None


@dataclass(frozen=True)
class ParsedSubmissions:
    cik: str
    records: tuple[SubmissionRecord, ...]
    former_names: tuple[FormerName, ...] = ()
    shards: tuple[str, ...] = ()
    skipped: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class SuccessionSignal:
    kind: Literal["accession_prefix", "periodic_reports_ended"]
    predecessor_cik: str
    evidence: tuple[str, ...]


@dataclass(frozen=True)
class SuccessionCandidate:
    successor_cik: str
    form: str
    accession: str
    filing_date: date
    filed_at: datetime
    status: Literal["proposed", "ambiguous"]
    predecessor_cik: str | None
    predecessor_options: tuple[str, ...]
    signals: tuple[SuccessionSignal, ...]
    amendments: tuple[str, ...] = ()


@dataclass(frozen=True)
class SuccessionResult:
    candidates: tuple[SuccessionCandidate, ...]
    name_history: tuple[FormerName, ...]


@dataclass(frozen=True)
class DocumentEvidence:
    """Nachfolger-Dokument und ungeprüftes Zitat; keine Sichtbarkeitsprüfung (E132)."""

    accession: str
    excerpt: str
    document_text: str


@dataclass(frozen=True)
class ContinuityCriteria:
    same_reporting_entity: bool
    no_structural_break: bool
    reason: str
    evidence: str


def _date(value: object) -> date | None:
    if not value:
        return None
    if not isinstance(value, str):
        raise ValueError
    return date.fromisoformat(value[:10])


def parse_succession_submissions(body: bytes, cik: str) -> ParsedSubmissions:
    """Submissions-Hauptdatei oder Shard: alle Formulare, Filing-Tag und formerNames.

    Zeitstempel wie ``submissions.py``: acceptanceDateTime, sonst filingDate 00:00 UTC.
    """
    try:
        data = json.loads(body)
        if not isinstance(data, dict):
            raise ValueError
        if "cik" in data and normalize_cik(str(data["cik"])) != normalize_cik(cik):
            raise ValueError
        filings = data.get("filings", {})
        recent = filings.get("recent", data)
        accessions = recent.get("accessionNumber", [])
        shards = tuple(
            f["name"]
            for f in filings.get("files", [])
            if re.fullmatch(r"CIK[0-9]{10}-submissions-[0-9]+\.json", f.get("name", ""))
        )
        former = tuple(
            FormerName(str(item["name"]), _date(item.get("from")), _date(item.get("to")))
            for item in data.get("formerNames", [])
        )
    except (ValueError, TypeError, AttributeError, KeyError) as error:
        raise ValueError("Ungültige SEC submissions") from error
    records: list[SubmissionRecord] = []
    skipped = 0
    for i, accession in enumerate(accessions):
        try:
            if not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", accession):
                raise ValueError
            filing_date = date.fromisoformat(recent["filingDate"][i])
            accepted = recent.get("acceptanceDateTime", [])
            stamp = accepted[i] if i < len(accepted) and accepted[i] else recent["filingDate"][i]
            reports = recent.get("reportDate", [])
            records.append(
                SubmissionRecord(
                    accession,
                    str(recent["form"][i]),
                    filing_date,
                    filed_timestamp(stamp),
                    _date(reports[i]) if i < len(reports) else None,
                )
            )
        except (ValueError, KeyError, IndexError, TypeError):
            skipped += 1
    return ParsedSubmissions(
        normalize_cik(cik),
        tuple(records),
        former,
        shards,
        {"invalid_filing": skipped} if skipped else {},
    )


def _merge(
    parts: Iterable[ParsedSubmissions],
) -> dict[str, tuple[list[SubmissionRecord], list[FormerName]]]:
    """Je CIK alle Datensätze (Accession-dedupliziert, chronologisch) und formerNames."""
    merged: dict[str, tuple[dict[str, SubmissionRecord], list[FormerName]]] = {}
    for part in parts:
        records, names = merged.setdefault(part.cik, ({}, []))
        for record in part.records:
            records.setdefault(record.accession, record)
        names.extend(name for name in part.former_names if name not in names)
    return {
        cik: (
            sorted(records.values(), key=lambda r: (r.filing_date, r.filed_at, r.accession)),
            names,
        )
        for cik, (records, names) in merged.items()
    }


def _successor_records(
    successor: Iterable[ParsedSubmissions],
) -> tuple[str, list[SubmissionRecord], list[FormerName]]:
    merged = _merge(successor)
    if len(merged) != 1:
        raise ValueError("Nachfolger-submissions müssen genau eine CIK betreffen")
    ((cik, (records, names)),) = merged.items()
    return cik, records, names


def _prefix(accession: str) -> str:
    return accession[:10]


def _ended_signal(
    cik: str,
    records: list[SubmissionRecord],
    event: date,
    tolerance: int,
    max_gap: int,
    max_annual_gap: int,
    earlier_event: date | None,
) -> SuccessionSignal | None:
    """Signal (b): periodische Berichte vor dem Ereignis, keiner für eine spätere Periode.

    Das letzte Periodenende liegt höchstens ``max_gap`` Tage (reine Jahresberichts-Reihe:
    ``max_annual_gap``) vor dem Ereignis und nicht vor einem früheren Nachfolgeereignis
    desselben Nachfolgers.
    """
    limit = event + timedelta(days=tolerance)
    periodic = [r for r in records if r.form in PERIODIC_FORMS]

    def after(record: SubmissionRecord) -> bool:
        if record.report_date is None:
            return record.filing_date >= event
        return record.report_date > limit

    if any(after(r) for r in periodic):
        return None
    if not any(r.filing_date < event for r in periodic):
        return None
    last = periodic[-1]
    last_end = max(r.report_date or r.filing_date for r in periodic)
    window_start = event - timedelta(days=max_annual_gap)
    quarterly = any(
        r.form in QUARTERLY_FORMS and (r.report_date or r.filing_date) >= window_start
        for r in periodic
    )
    if (event - last_end).days > (max_gap if quarterly else max_annual_gap):
        return None
    if earlier_event is not None and last_end < earlier_event:
        return None
    return SuccessionSignal(
        "periodic_reports_ended",
        cik,
        (
            f"Letzter {last.form} {last.accession} vom {last.filing_date.isoformat()} "
            f"(Periode bis {last.report_date.isoformat() if last.report_date else 'unbekannt'}); "
            f"kein 10-K/10-Q mit Periodenende nach {limit.isoformat()}",
        ),
    )


def derive_succession_candidates(
    successor: Iterable[ParsedSubmissions],
    *,
    known_ciks: Collection[str | int] = (),
    predecessors: Iterable[ParsedSubmissions] = (),
    period_tolerance_days: int = DEFAULT_PERIOD_TOLERANCE_DAYS,
    max_predecessor_gap_days: int = DEFAULT_MAX_PREDECESSOR_GAP_DAYS,
    max_annual_gap_days: int = DEFAULT_MAX_ANNUAL_GAP_DAYS,
) -> SuccessionResult:
    """Nachfolgeereignisse (8-K12B/8-K12G3) als Vorschläge, Vorgänger nur aus Signalen.

    (a) Accession-Präfix einer übergebenen bekannten Emittenten-CIK bei 10-K/10-Q/8-K
    (inkl. /A) des Nachfolgers ab dem Ereignistag bis vor das nächste Ereignis;
    unbekannte Präfixe (Filing-Agenten) werden nie Vorgänger. (b) übergebene
    Vorgänger-submissions: periodischer Bericht (10-K/10-Q/10-KT/10-QT inkl. /A) vor dem
    Ereignis, keiner für eine Periode nach Ereignis + Toleranz, letztes Periodenende
    höchstens ``max_predecessor_gap_days`` (reine Jahresberichts-Reihe:
    ``max_annual_gap_days``) vor dem Ereignis und nicht vor einem früheren Ereignis.
    Mehrere Vorgänger → ``ambiguous`` ohne Auswahl.
    ``formerNames`` erscheinen nur als ``name_history`` (Namensänderung derselben CIK).
    """
    if min(period_tolerance_days, max_predecessor_gap_days, max_annual_gap_days) < 0:
        raise ValueError("Toleranzen dürfen nicht negativ sein")
    successor_cik, records, names = _successor_records(successor)
    known = {normalize_cik(str(cik)) for cik in known_ciks} - {successor_cik}
    previous_side = {
        cik: data for cik, data in _merge(predecessors).items() if cik != successor_cik
    }
    events: list[tuple[SubmissionRecord, list[str]]] = []
    for record in records:
        if record.form not in SUCCESSION_FORMS:
            continue
        if record.form.endswith("/A") and events:
            events[-1][1].append(record.accession)
        else:
            events.append((record, []))
    candidates = []
    for index, (event, amendments) in enumerate(events):
        start = event.filing_date
        end = events[index + 1][0].filing_date if index + 1 < len(events) else None
        signals: list[SuccessionSignal] = []
        by_prefix: dict[str, list[str]] = {}
        for record in records:
            prefix = _prefix(record.accession)
            if (
                record.form in PREFIX_SIGNAL_FORMS
                and prefix in known
                and record.filing_date >= start
                and (end is None or record.filing_date < end)
            ):
                by_prefix.setdefault(prefix, []).append(
                    f"{record.form} {record.accession} vom {record.filing_date.isoformat()}"
                )
        for cik in sorted(by_prefix):
            signals.append(SuccessionSignal("accession_prefix", cik, tuple(by_prefix[cik])))
        for cik in sorted(previous_side):
            signal = _ended_signal(
                cik,
                previous_side[cik][0],
                start,
                period_tolerance_days,
                max_predecessor_gap_days,
                max_annual_gap_days,
                events[index - 1][0].filing_date if index else None,
            )
            if signal is not None:
                signals.append(signal)
        options = tuple(sorted({signal.predecessor_cik for signal in signals}))
        candidates.append(
            SuccessionCandidate(
                successor_cik=successor_cik,
                form=event.form,
                accession=event.accession,
                filing_date=event.filing_date,
                filed_at=event.filed_at,
                status="ambiguous" if len(options) > 1 else "proposed",
                predecessor_cik=options[0] if len(options) == 1 else None,
                predecessor_options=options,
                signals=tuple(signals),
                amendments=tuple(amendments),
            )
        )
    return SuccessionResult(tuple(candidates), tuple(names))


def _normalize(text: str) -> str:
    return " ".join(text.split())


# Inhalte dieser Elemente werden nicht angezeigt (ix:header/ix:hidden laut Inline XBRL 1.1).
_INVISIBLE_TAGS = frozenset(
    {"head", "title", "script", "style", "template", "ix:header", "ix:hidden"}
)
_VOID_TAGS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "source",
        "track",
        "wbr",
    }
)
_DISPLAY_NONE = re.compile(r"(?:^|;)\s*display\s*:\s*none\s*(?:!important\s*)?(?:;|$)", re.I)


class _VisibleText(HTMLParser):
    """Sammelt nur angezeigten Text; Kommentare, Deklarationen und unsichtbare Teilbäume
    (siehe ``_INVISIBLE_TAGS``, ``style="display:none"``, Attribut ``hidden``) entfallen."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.stack: list[tuple[str, bool]] = []

    def _hidden(self) -> bool:
        return any(hidden for _, hidden in self.stack)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.parts.append(" ")
        if tag in _VOID_TAGS:
            return
        values = dict(attrs)
        hidden = (
            tag in _INVISIBLE_TAGS
            or "hidden" in values
            or bool(_DISPLAY_NONE.search(values.get("style") or ""))
        )
        self.stack.append((tag, hidden))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        self.parts.append(" ")
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                return

    def handle_data(self, data: str) -> None:
        if not self._hidden():
            self.parts.append(data)


def _visible(text: str) -> str:
    """Textauszug mit einfacher Filterung; kein Sichtbarkeitsnachweis (E132)."""
    parser = _VisibleText()
    parser.feed(text)
    parser.close()
    return _normalize("".join(parser.parts))


def _check_document(
    candidate: SuccessionCandidate, records: list[SubmissionRecord], document: DocumentEvidence
) -> str:
    if document.accession not in {record.accession for record in records}:
        raise ValueError("Accession gehört nicht zu den submissions des Nachfolgers")
    if re.search(r"<[^>]*>", document.excerpt):
        raise ValueError("Auszug enthält Markup; nur sichtbarer Text belegt")
    needle = _normalize(html.unescape(document.excerpt))
    if len(needle.replace(" ", "")) < MIN_EXCERPT_CHARS:
        raise ValueError(f"Auszug zu kurz (mindestens {MIN_EXCERPT_CHARS} sichtbare Zeichen)")
    if needle not in _visible(document.document_text):
        raise ValueError("Auszug kommt im sichtbaren Dokumenttext nicht vor")
    digest = hashlib.sha256(document.document_text.encode("utf-8")).hexdigest()
    return (
        f"ungeprüftes Zitat (Sichtbarkeit ungeprüft), Accession {document.accession}, "
        f"SHA-256 {digest}: „{needle}“"
    )


def _choose_predecessor(candidate: SuccessionCandidate, chosen: str | None) -> str:
    if chosen is None:
        if candidate.predecessor_cik is None:
            raise ValueError("Vorgänger-CIK nicht eindeutig belegt; ausdrücklich angeben")
        return candidate.predecessor_cik
    chosen = normalize_cik(chosen)
    if candidate.predecessor_options and chosen not in candidate.predecessor_options:
        raise ValueError("Vorgänger-CIK nicht unter den belegten Kandidaten")
    if chosen == candidate.successor_cik:
        raise ValueError("Vorgänger-CIK gleich Nachfolger-CIK")
    return chosen


def _existing_conflict(
    new: StorageModel, existing: Iterable[Any], key: Callable[[Any], object]
) -> bool:
    """True = identisch vorhanden (idempotent); Fehler bei gleichem Schlüssel, anderem Inhalt."""
    for model in existing:
        if key(model) == key(new):
            if model != new:
                raise ValueError("Bestehender Eintrag mit anderem Inhalt (unveränderlich)")
            return True
    return False


def confirm_succession(
    candidate: SuccessionCandidate,
    repository: Repository,
    *,
    kind: Literal["cik_change", "successor_company"],
    issuer_id: str,
    link_kind: StructureEventKind | None = None,
    successor: Iterable[ParsedSubmissions],
    predecessors: Iterable[ParsedSubmissions] = (),
    predecessor_issuer_id: str | None = None,
    predecessor_cik: str | None = None,
    effective_date: date | None = None,
    effective_date_reason: str | None = None,
    document: DocumentEvidence | None = None,
    note: str | None = None,
    continuity: ContinuityCriteria | None = None,
) -> tuple[StorageModel, ...]:
    """Ausdrückliche Bestätigung → Verknüpfungen; alles oder nichts, idempotent.

    ``cik_change``: gleicher Emittent ``issuer_id``, alte CIK endet am Stichtag, neue
    beginnt. ``successor_company``: Vorgänger ``predecessor_issuer_id`` endet, Nachfolger
    ``issuer_id`` beginnt, dazu ``CompanyLink`` mit der vom Aufrufer ausdrücklich
    angegebenen Art ``link_kind`` (Pflicht, kein Standard) und ``effective_on`` =
    Stichtag; bei ``cik_change`` ist ``link_kind`` unzulässig. Stichtag = Filing-Tag des 8-K12B/G3,
    überschreibbar nur mit Begründung. Immer ``manual_confirmed`` mit Pflichtnotiz;
    ein optionales Dokument liefert nur ein ungeprüftes Zitat (E132), ein ungültiger
    Beleg ist ein Fehler. Fehlt eine alte Verknüpfung, beginnt sie am frühesten belegten
    Filing-Tag der übergebenen Vorgänger-submissions (belegte Untergrenze). Eine
    bestehende offene alte Verknüpfung kann append-only nicht beendet werden (Fehler).
    Rückgabe: die bestätigten Objekte (neu oder bereits identisch vorhanden).
    """
    if kind == "successor_company":
        if not predecessor_issuer_id or predecessor_issuer_id == issuer_id:
            raise ValueError("successor_company benötigt einen anderen Vorgänger-Emittenten")
        if link_kind not in _STRUCTURE_KINDS:
            raise ValueError(
                "successor_company benötigt eine ausdrückliche Art (link_kind): "
                + ", ".join(sorted(_STRUCTURE_KINDS))
            )
        old_issuer = predecessor_issuer_id
    elif kind == "cik_change":
        if link_kind is not None:
            raise ValueError("cik_change erzeugt keinen CompanyLink; keine Art (link_kind) angeben")
        if predecessor_issuer_id not in (None, issuer_id):
            raise ValueError("cik_change betrifft genau einen Emittenten")
        old_issuer = issuer_id
    else:
        raise ValueError("Unbekannte Art der Nachfolge")
    successor_cik, records, _ = _successor_records(successor)
    if successor_cik != candidate.successor_cik:
        raise ValueError("submissions gehören nicht zum Nachfolger des Kandidaten")
    old_cik = _choose_predecessor(candidate, predecessor_cik)

    event = f"{candidate.form} {candidate.accession} vom {candidate.filing_date.isoformat()}"
    if note is None or not note.strip():
        raise ValueError("Eine Notiz ist Pflicht (manual_confirmed)")
    origin: Literal["manual_confirmed"] = "manual_confirmed"
    proof = f"Manuell bestätigt: {note.strip()}"
    if document is not None:
        proof += f"; {_check_document(candidate, records, document)}"
    cutover = candidate.filing_date
    evidence = f"Nachfolge {event}; {proof}"
    if effective_date is not None and effective_date != candidate.filing_date:
        if effective_date_reason is None or not effective_date_reason.strip():
            raise ValueError("Abweichender Stichtag benötigt eine Begründung")
        cutover = effective_date
        evidence += f"; Stichtag {cutover.isoformat()}: {effective_date_reason.strip()}"

    existing_links = {
        *repository.issuer_cik_links(issuer_id),
        *repository.issuer_cik_links(old_issuer),
        *repository.issuer_cik_links_for_cik(old_cik),
        *repository.issuer_cik_links_for_cik(successor_cik),
    }
    old_links = sorted(
        (link for link in existing_links if link.issuer_id == old_issuer and link.cik == old_cik),
        key=lambda link: link.valid_from,
    )
    models: list[StorageModel] = []
    if old_links:
        last = old_links[-1]
        if last.valid_to is None:
            raise ValueError(
                "Bestehende offene Vorgänger-Verknüpfung kann append-only nicht beendet werden"
            )
        if last.valid_to != cutover:
            raise ValueError(
                f"Bestehende Vorgänger-Verknüpfung endet am {last.valid_to.isoformat()}, "
                f"nicht am Stichtag {cutover.isoformat()} (keine stille Lücke/Überlappung)"
            )
        old_link = last
    else:
        history = _merge(predecessors).get(old_cik)
        if not history or not history[0]:
            raise ValueError("Keine Vorgänger-submissions für den Beginn der alten Verknüpfung")
        first = history[0][0]
        if first.filing_date >= cutover:
            raise ValueError("Vorgänger-submissions belegen keinen Zeitraum vor dem Stichtag")
        old_link = IssuerCikLink(
            issuer_id=old_issuer,
            cik=old_cik,
            valid_from=first.filing_date,
            valid_to=cutover,
            origin=origin,
            evidence=f"{evidence}; Beginn {first.filing_date.isoformat()} = frühester belegter "
            f"Filing-Tag ({first.form} {first.accession}) in Vorgänger-submissions "
            "(belegte Untergrenze, kein tatsächlicher Beginn)",
        )
    models.append(old_link)
    models.append(
        IssuerCikLink(
            issuer_id=issuer_id,
            cik=successor_cik,
            valid_from=cutover,
            valid_to=None,
            origin=origin,
            evidence=evidence,
        )
    )
    if kind == "successor_company":
        link = CompanyLink(
            predecessor_id=old_issuer,
            successor_id=issuer_id,
            reason=evidence,
            origin=origin,
            kind=link_kind,
            effective_on=cutover,
        )
        _existing_conflict(
            link,
            repository.company_links(issuer_id),
            lambda m: (m.predecessor_id, m.successor_id),
        )
        models.append(link)
    if continuity is not None:
        record = HistoryContinuity(
            from_issuer_id=old_issuer,
            from_cik=old_cik,
            to_issuer_id=issuer_id,
            to_cik=successor_cik,
            comparable=continuity.same_reporting_entity and continuity.no_structural_break,
            same_reporting_entity=continuity.same_reporting_entity,
            no_structural_break=continuity.no_structural_break,
            reason=continuity.reason,
            evidence=continuity.evidence,
        )
        _existing_conflict(
            record,
            repository.history_continuity(issuer_id),
            lambda m: (m.from_issuer_id, m.from_cik, m.to_issuer_id, m.to_cik),
        )
        models.append(record)

    fresh: list[IssuerCikLink] = []
    for model in models:
        if isinstance(model, IssuerCikLink) and not _existing_conflict(
            model, existing_links, lambda m: (m.issuer_id, m.valid_from)
        ):
            fresh.append(model)
    validate_issuer_cik_links([*existing_links, *fresh])
    repository.write_batch(models)
    return tuple(models)
