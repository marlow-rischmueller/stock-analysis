"""Streamlit app: read-only data view over the local API (E06: no logic, no DB, no formulas)."""

import os
from datetime import UTC, date, datetime, time
from typing import Any, Protocol

import streamlit as st

from research.ui.client import ApiClient, ApiClientError, ClientConfigError, JsonObject

API_URL_ENV = "RESEARCH_UI_API_URL"
DEFAULT_API_URL = "http://127.0.0.1:8000"
PAGES = ("Status", "Firmen", "Fakten", "IR-Quellen", "Jobs", "Kurse und Datenqualität")
IR_MODES = ("as_known_at", "as_valid_on")
PENDING_NOTICE = "noch nicht über die API verfügbar (folgt M2.19/M2.11b)."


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


def page_pending() -> None:
    st.info(f"Kurse sind {PENDING_NOTICE}")
    st.info(f"Datenqualität ist {PENDING_NOTICE}")


def render(client: Client) -> None:
    st.set_page_config(page_title="Aktienanalyse", layout="wide")
    st.title("Aktienanalyse – Datenansicht (nur lesen)")
    page = st.sidebar.radio("Bereich", PAGES, key="page")
    try:
        if page == "Status":
            page_status(client)
        elif page == "Kurse und Datenqualität":
            page_pending()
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
