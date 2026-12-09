"""Streamlit app: read-only data view over the local API (E06: no logic, no DB, no formulas)."""

import os
from datetime import UTC, date, datetime, time
from typing import Any, Protocol

import streamlit as st

from research.ui.client import (
    PRICE_BASES,
    ApiClient,
    ApiClientError,
    ClientConfigError,
    JsonObject,
)

API_URL_ENV = "RESEARCH_UI_API_URL"
DEFAULT_API_URL = "http://127.0.0.1:8000"
PAGES = ("Status", "Firmen", "Fakten", "IR-Quellen", "Kurse", "Datenqualität", "Jobs")
IR_MODES = ("as_known_at", "as_valid_on")
MISSING = "–"
SECURITY_NOTES = {
    "no_security": "Kein Wertpapier vorhanden",
    "multiple_securities": "Mehrere Wertpapiere vorhanden, keines eindeutig gewählt",
}
QUALITY_NOTES = {
    "no_cik_section_at_as_of": "Kein CIK-Abschnitt zum Stichtag, keine Qualitätsbewertung möglich",
}


class Client(Protocol):
    def health(self) -> JsonObject: ...
    def companies(self) -> JsonObject: ...
    def facts(
        self, company_id: str, *, concept: str | None = None, as_of: datetime | None = None
    ) -> JsonObject: ...
    def ir_sources(
        self,
        company_id: str,
        *,
        day: date | None = None,
        mode: str = "as_known_at",
        include_unverified: bool = False,
    ) -> JsonObject: ...
    def jobs(self) -> JsonObject: ...
    def mass_intake(self) -> JsonObject: ...
    def securities(self, company_id: str) -> JsonObject: ...
    def prices(
        self,
        security_id: str,
        *,
        basis: str,
        as_of: datetime | None = None,
        from_day: date | None = None,
        to_day: date | None = None,
    ) -> JsonObject: ...
    def quality(self, company_id: str, *, as_of: datetime | None = None) -> JsonObject: ...


def as_of_for(day: date, today: date) -> datetime | None:
    """Selected day -> end of that day (UTC); today means 'now' (None, the API default)."""
    if day == today:
        return None
    return datetime.combine(day, time(23, 59, 59, 999999), tzinfo=UTC)


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def fact_rows(items: list[JsonObject]) -> list[dict[str, str]]:
    rows = []
    for item in items:
        value = item.get("value")
        shown = f"fehlt ({_text(item.get('missing_reason'))})" if value is None else _text(value)
        prov = item.get("provenance") or {}
        year = _text(item.get("fiscal_year"))
        start = _text(item.get("period_start"))
        period = (
            f"{start} bis {_text(item.get('period_end'))}"
            if start
            else _text(item.get("period_end"))
        )
        rows.append(
            {
                "Konzept": _text(item.get("concept")),
                "Taxonomie": _text(item.get("taxonomy")),
                "Wert": shown,
                "Einheit": _text(item.get("unit")),
                "Währung": _text(item.get("currency")),
                "Periode": f"{period} (FY{year} {_text(item.get('fiscal_period'))})",
                "Formular": _text(item.get("form")),
                "Accession": _text(item.get("accession")),
                "Eingereicht": _text(item.get("filed_at")),
                "Quelle": _text(prov.get("provider")),
                "Abrufzeit": _text(prov.get("retrieved_at")),
                "Snapshot": _text(prov.get("snapshot_id")),
                "Originalfeld": _text(prov.get("original_field")),
                "Provenienz-Accession": _text(prov.get("accession")),
                "Provenienz-Einreichung": _text(prov.get("filed_at")),
            }
        )
    return rows


def _table(rows: list[dict[str, str]], columns: list[str], right: tuple[str, ...] = ()) -> None:
    frame = [{name: row[name] for name in columns} for row in rows]
    config = {name: st.column_config.TextColumn(name, alignment="right") for name in right}
    st.dataframe(frame, hide_index=True, width="stretch", column_config=config)


def page_status(client: Client) -> None:
    health = client.health()
    col1, col2 = st.columns(2)
    col1.metric("Vertragsversion", _text(health.get("contract_version")))
    col2.metric("Softwareversion", _text(health.get("software_version")))
    intake = client.mass_intake()
    approved = bool(intake.get("approved"))
    st.subheader("Massenaufnahme")
    st.write("freigegeben" if approved else "nicht freigegeben")
    st.caption(f"Geändert: {_text(intake.get('changed_at')) or 'nie'} (nur Anzeige, keine Aktion)")


def page_companies(companies: list[JsonObject]) -> None:
    rows = [
        {
            "Name": _text(c.get("name")),
            "ID": _text(c.get("id")),
            "CIK": _text(c.get("cik")),
            "Währung": _text(c.get("reporting_currency")),
            "LEI": _text(c.get("lei")),
            "Sektor": _text(c.get("sector")),
        }
        for c in companies
    ]
    _table(rows, ["Name", "ID", "CIK", "Währung", "LEI", "Sektor"])


def page_facts(client: Client, company_id: str) -> None:
    left, right = st.columns(2)
    day = left.date_input("Stichtag (UTC)", value=datetime.now(UTC).date(), key="as_of_day")
    concept = right.text_input("Konzept (leer = alle)", key="concept").strip()
    data = client.facts(
        company_id,
        concept=concept or None,
        as_of=as_of_for(day, datetime.now(UTC).date()),
    )
    st.caption(f"Effektiver Stichtag laut API: {_text(data.get('as_of'))}")
    items = list(data.get("items") or [])
    if not items:
        st.info("Keine Fakten für diese Auswahl.")
        return
    columns = [
        "Konzept",
        "Taxonomie",
        "Wert",
        "Einheit",
        "Währung",
        "Periode",
        "Formular",
        "Accession",
        "Eingereicht",
        "Quelle",
        "Abrufzeit",
        "Snapshot",
        "Originalfeld",
        "Provenienz-Accession",
        "Provenienz-Einreichung",
    ]
    _table(fact_rows(items), columns, right=("Wert",))


def page_ir(client: Client, company_id: str) -> None:
    left, right = st.columns(2)
    mode = left.radio("Modus", IR_MODES, key="ir_mode", horizontal=True)
    unverified = right.checkbox("Unverifizierte einbeziehen", key="ir_unverified")
    data = client.ir_sources(company_id, mode=mode, include_unverified=unverified)
    coverage = data.get("coverage") or {}
    st.caption(
        f"Tag {_text(data.get('day'))}, Abdeckung: {_text(coverage.get('status'))}, "
        f"Quellen: {_text(coverage.get('source_count'))}, "
        f"nachträglich: {_text(coverage.get('retroactive_count'))}, "
        f"nachträglich entfernt: {_text(coverage.get('retroactively_removed_count'))}"
    )
    items = list(data.get("items") or [])
    if not items:
        st.info("Keine IR-Quellen für diese Auswahl.")
        return
    rows = [
        {
            "URL": _text(i.get("url")),
            "Art": _text(i.get("kind")),
            "Status": _text(i.get("status")),
            "Herkunft": _text(i.get("origin")),
            "Gültig von": _text(i.get("valid_from")),
            "Gültig bis": _text(i.get("valid_to")),
            "Herkunftsreferenz": _text(i.get("origin_reference")),
            "Verifiziert am": _text(i.get("verified_at")),
            "Verifiziert von": _text(i.get("verified_by")),
            "Notiz": _text(i.get("note")),
            "Erfasst": _text(i.get("recorded_at")),
            "Nachträglich": "ja" if i.get("retroactive") else "nein",
        }
        for i in items
    ]
    _table(rows, list(rows[0]))


def page_jobs(client: Client) -> None:
    items = list(client.jobs().get("items") or [])
    if not items:
        st.info("Keine Jobs vorhanden.")
        return
    rows = [
        {
            "ID": _text(j.get("id")),
            "Art": _text(j.get("kind")),
            "Schlüssel": _text(j.get("key")),
            "Firma": _text(j.get("company_id")),
            "Anbieter": _text(j.get("provider")),
            "Priorität": _text(j.get("priority")),
            "Auslöser": _text(j.get("trigger")),
            "Status": _text(j.get("status")),
            "Versuche": _text(j.get("attempts")),
            "Letzter Versuch": _text(j.get("last_attempt")),
            "Letzter Erfolg": _text(j.get("last_success")),
            "Nächster Lauf": _text(j.get("next_run")),
            "Fehler": _text(j.get("error")),
        }
        for j in items
    ]
    _table(rows, list(rows[0]))


def _shown(value: Any) -> str:
    return MISSING if value is None else str(value)


def price_rows(items: list[JsonObject]) -> list[dict[str, str]]:
    rows = []
    for item in items:
        prov = item.get("provenance") or {}
        rows.append(
            {
                "Datum": _text(item.get("trading_day")),
                "Open": _shown(item.get("open")),
                "High": _shown(item.get("high")),
                "Low": _shown(item.get("low")),
                "Close": _shown(item.get("close")),
                "Volume": _shown(item.get("volume")),
                "Basis": _text(item.get("price_basis")),
                "Währung": _text(item.get("currency")),
                "Verzögert": "ja" if item.get("delayed") else "nein",
                "Quelle": _text(prov.get("provider")),
                "Abrufzeit": _text(prov.get("retrieved_at")),
                "Snapshot": _text(prov.get("snapshot_id")),
                "Originalfeld": _text(prov.get("original_field")),
            }
        )
    return rows


def page_prices(client: Client, company_id: str) -> None:
    securities = list(client.securities(company_id).get("items") or [])
    if not securities:
        st.info("Keine Wertpapiere für diese Firma vorhanden.")
        return
    labels = {
        _text(s.get("id")): (
            f"{_text(s.get('share_class'))} / {_text(s.get('trading_currency'))}"
            f" / ISIN {_text(s.get('isin')) or MISSING} / MIC {_text(s.get('mic')) or MISSING}"
            f" ({_text(s.get('id'))})"
        )
        for s in securities
    }
    if len(securities) > 1:
        st.info("Die Firma hat mehrere Wertpapiere; bitte eines auswählen.")
    security_id = st.selectbox(
        "Wertpapier", list(labels), format_func=lambda i: labels[i], key="security_id"
    )
    today = datetime.now(UTC).date()
    left, mid, right = st.columns(3)
    day = left.date_input("Stichtag (UTC)", value=today, max_value=today, key="price_as_of_day")
    from_day = mid.date_input("Von (optional)", value=None, key="price_from")
    to_day = right.date_input("Bis (optional)", value=None, key="price_to")
    basis = st.radio("Kursbasis", PRICE_BASES, key="price_basis", horizontal=True)
    if from_day is not None and to_day is not None and from_day > to_day:
        st.warning("Das Von-Datum liegt nach dem Bis-Datum; bitte den Bereich korrigieren.")
        return
    data = client.prices(
        security_id, basis=basis, as_of=as_of_for(day, today), from_day=from_day, to_day=to_day
    )
    st.caption(
        f"Basis: {_text(data.get('basis'))} (Kurse nie gemischt), "
        f"effektiver Stichtag laut API: {_text(data.get('as_of'))}"
    )
    items = list(data.get("items") or [])
    if not items:
        st.info("Keine Kurse für diese Auswahl.")
        return
    rows = price_rows(items)
    _table(rows, list(rows[0]), right=("Open", "High", "Low", "Close", "Volume"))
    st.caption("Zahlen bleiben exakte Texte (kein Diagramm, keine Umwandlung in Gleitkommazahlen).")


def _period(period: JsonObject) -> str:
    start, end = _text(period.get("start")), _text(period.get("end"))
    span = f"{start} bis {end}" if start else end
    extras = []
    if period.get("fiscal_year") is not None:
        extras.append(f"GJ {_text(period.get('fiscal_year'))}")
    if period.get("quarter") is not None:
        extras.append(f"Q{_text(period.get('quarter'))}")
    if period.get("calendar_issue"):
        extras.append(f"Kalender: {_text(period.get('calendar_issue'))}")
    suffix = f" ({', '.join(extras)})" if extras else ""
    return f"{_text(period.get('kind'))} {span}{suffix}".strip()


def _measured(values: list[JsonObject]) -> str:
    return "; ".join(f"{_text(m.get('key'))}={_shown(m.get('value'))}" for m in values)


def _evidence(items: list[JsonObject]) -> str:
    return "; ".join(
        f"{_text(p.get('provider'))}:{_text(p.get('snapshot_id'))}/{_text(p.get('original_field'))}"
        f" ({_text(p.get('retrieved_at'))}, {_text(p.get('accession')) or MISSING})"
        for p in items
    )


def finding_rows(findings: list[JsonObject]) -> list[dict[str, str]]:
    return [
        {
            "Regel": _text(f.get("rule_id")),
            "Schwere": _text(f.get("severity")),
            "Status": _text(f.get("status")),
            "Metrik": _text(f.get("metric")),
            "Periode": _period(f.get("period") or {}),
            "Betroffene Perioden": "; ".join(_period(p) for p in f.get("affected_periods") or []),
            "Messwerte": _measured(list(f.get("measured") or [])),
            "Toleranz": _shown(f.get("tolerance")),
            "Text": _text(f.get("reason")),
            "Belege": _evidence(list(f.get("provenance") or [])),
        }
        for f in findings
    ]


def page_quality(client: Client, company_id: str) -> None:
    today = datetime.now(UTC).date()
    day = st.date_input("Stichtag (UTC)", value=today, max_value=today, key="quality_as_of_day")
    data = client.quality(company_id, as_of=as_of_for(day, today))
    st.caption(f"Effektiver Stichtag laut API: {_text(data.get('as_of'))}")
    versions = data.get("versions") or {}
    cols = st.columns(4)
    cols[0].metric("Dienst", _text(versions.get("service")))
    cols[1].metric("Normalisierung", _text(versions.get("normalization")))
    cols[2].metric("Qualität", _text(versions.get("quality")))
    cols[3].metric("Historie", _text(versions.get("history")))
    st.write(f"Identitätsbasis: {_text(data.get('identity_basis'))}")
    if data.get("lookback_risk"):
        st.warning(
            "Lookback-Risiko: Verwendete Identitätseinträge ohne Erfassungszeit wurden über "
            "ihre fachliche Gültigkeit genähert; das Ergebnis ist zum Stichtag nicht sicher "
            "reproduzierbar."
        )
    unknown = list(data.get("recorded_unknown") or [])
    if unknown:
        refs = ", ".join(
            f"{_text(u.get('kind'))}:{'/'.join(str(k) for k in u.get('key') or [])}"
            for u in unknown
        )
        st.warning(
            "Verwendet, Erfassungszeit unbekannt (Näherung über fachliche Gültigkeit; "
            f"evtl. erst nach dem Stichtag erfasst): {refs}"
        )
    series = list(data.get("series") or [])
    if series:
        _table(
            [
                {
                    "Reihe": _text(s.get("series_id")),
                    "Aktuell": "ja" if s.get("current") else "nein",
                    "CIKs": ", ".join(str(c) for c in s.get("ciks") or []),
                    "Fakten": _text(s.get("fact_count")),
                    "Segmente": _text(len(s.get("segments") or [])),
                }
                for s in series
            ],
            ["Reihe", "Aktuell", "CIKs", "Fakten", "Segmente"],
        )
    st.caption(
        f"Nicht zugeordnete Fakten: {_text(data.get('unassigned_fact_count'))}; "
        f"Wertpapier: {_text(data.get('security_id')) or MISSING}, "
        f"Kursbasis {_text(data.get('price_basis'))}, Kurse {_text(data.get('price_count'))}, "
        f"Kursereignisse {_text(data.get('action_count'))}"
    )
    security_note = data.get("security_note")
    if security_note:
        code = _text(security_note)
        st.info(f"{SECURITY_NOTES.get(code, 'Hinweis zum Wertpapier')} ({code})")
    schedule_note = data.get("schedule_note")
    if schedule_note:
        st.info(f"Einreichungsplan nicht bewertbar ({_text(schedule_note)})")
    quality = data.get("quality")
    if not quality:
        code = _text(data.get("quality_note"))
        if code:
            st.info(f"{QUALITY_NOTES.get(code, 'Keine Qualitätsbewertung verfügbar')} ({code})")
        else:
            st.info("Keine Qualitätsbewertung verfügbar.")
        return
    st.subheader("Bewertungssperre")
    if quality.get("valuation_blocked"):
        reasons = "; ".join(str(r) for r in quality.get("blocking_reasons") or []) or (
            "keine angegeben"
        )
        st.error(f"Bewertungssperre aktiv. Gründe: {reasons}")
    else:
        st.success("Keine Bewertungssperre.")
    st.write(
        f"Qualitätsscore: {_shown(quality.get('score'))}, Abdeckung: "
        f"{_text(quality.get('coverage'))}, Gewichte validiert: "
        f"{'ja' if quality.get('weights_validated') else 'nein'}, "
        f"Version: {_text(quality.get('quality_version'))}"
    )
    components = list(quality.get("components") or [])
    if components:
        st.subheader("Komponenten")
        _table(
            [
                {
                    "Komponente": _text(c.get("name")),
                    "Score": _shown(c.get("score")),
                    "Gewicht": _text(c.get("weight")),
                    "Effektives Gewicht": _text(c.get("effective_weight")),
                    "Formel": _text(c.get("formula")),
                    "Eingaben": _measured(list(c.get("inputs") or [])),
                    "Begründung": _text(c.get("reason")),
                }
                for c in components
            ],
            [
                "Komponente",
                "Score",
                "Gewicht",
                "Effektives Gewicht",
                "Formel",
                "Eingaben",
                "Begründung",
            ],
        )
    st.subheader("Befunde")
    findings = list(quality.get("findings") or [])
    if not findings:
        st.info("Keine Befunde.")
        return
    rows = finding_rows(findings)
    _table(rows, list(rows[0]))


def render(client: Client) -> None:
    st.set_page_config(page_title="Aktienanalyse", layout="wide")
    st.title("Aktienanalyse – Datenansicht (nur lesen)")
    page = st.sidebar.radio("Bereich", PAGES, key="page")
    try:
        if page == "Status":
            page_status(client)
        elif page == "Jobs":
            page_jobs(client)
        else:
            companies = list(client.companies().get("items") or [])
            if not companies:
                st.info("Keine Firmen vorhanden.")
                return
            names = {_text(c.get("id")): _text(c.get("name")) for c in companies}
            company_id = st.sidebar.selectbox(
                "Firma", list(names), format_func=lambda i: f"{names[i]} ({i})", key="company_id"
            )
            if page == "Firmen":
                page_companies(companies)
            elif page == "Fakten":
                page_facts(client, company_id)
            elif page == "Kurse":
                page_prices(client, company_id)
            elif page == "Datenqualität":
                page_quality(client, company_id)
            else:
                page_ir(client, company_id)
    except ApiClientError as exc:
        st.error(str(exc))


def _client() -> Client:
    if "client" not in st.session_state:
        try:
            st.session_state["client"] = ApiClient(os.environ.get(API_URL_ENV, DEFAULT_API_URL))
        except ClientConfigError as exc:
            st.error(str(exc))
            st.stop()
    return st.session_state["client"]  # type: ignore[no-any-return]


if __name__ == "__main__":
    render(_client())
