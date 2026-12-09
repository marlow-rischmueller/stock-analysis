"""M2.11a: Streamlit app via AppTest with a fake client (no browser, no network)."""

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from streamlit.testing.v1 import AppTest

from research.ui.client import ApiClient, ApiClientError

APP = Path(__file__).resolve().parents[3] / "src" / "research" / "ui" / "app.py"
BIG = "12345678901234567890.123"


def company(cid: str, name: str) -> dict[str, Any]:
    return {
        "id": cid,
        "name": name,
        "cik": "0000320193",
        "reporting_currency": "USD",
        "lei": None,
        "sector": "Tech",
    }


def fact(concept: str, value: str | None, reason: str | None = None) -> dict[str, Any]:
    return {
        "company_id": "C1",
        "taxonomy": "us-gaap",
        "concept": concept,
        "value": value,
        "missing_reason": reason,
        "unit": "USD",
        "currency": "USD",
        "period_start": "2023-01-01",
        "period_end": "2023-12-31",
        "fiscal_year": 2023,
        "fiscal_period": "FY",
        "form": "10-K",
        "accession": "0000320193-24-000123",
        "filed_at": "2024-02-02T00:00:00+00:00",
        "provenance": {
            "snapshot_id": "snap1",
            "provider": "sec",
            "original_field": "Revenues",
            "retrieved_at": "2024-02-03T04:05:06+00:00",
            "accession": "0000320193-24-000123",
            "filed_at": "2024-02-02T00:00:00+00:00",
        },
    }


def ir(url: str, retroactive: bool) -> dict[str, Any]:
    return {
        "company_id": "C1",
        "url": url,
        "kind": "ir_page",
        "status": "verified",
        "origin": "manual",
        "origin_reference": None,
        "valid_from": "2020-01-01",
        "valid_to": None,
        "verified_at": None,
        "verified_by": None,
        "note": None,
        "recorded_at": "2024-06-01T00:00:00+00:00",
        "mode": "as_known_at",
        "retroactive": retroactive,
    }


class FakeClient:
    def __init__(
        self, *, companies: list[dict[str, Any]] | None = None, fail: bool = False
    ) -> None:
        self.companies_data = (
            [company("C1", "Alpha Corp"), company("C2", "Beta Inc")]
            if companies is None
            else companies
        )
        self.fail = fail
        self.calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    def _go(self, name: str, *args: Any, **kwargs: Any) -> None:
        self.calls.append((name, args, kwargs))
        if self.fail:
            raise ApiClientError("API nicht erreichbar.", kind="unreachable")

    def health(self) -> dict[str, Any]:
        self._go("health")
        return {"status": "ok", "contract_version": "1.0.0", "software_version": "9.8.7"}

    def companies(self) -> dict[str, Any]:
        self._go("companies")
        return {"items": self.companies_data}

    def facts(
        self, company_id: str, *, concept: str | None = None, as_of: datetime | None = None
    ) -> dict[str, Any]:
        self._go("facts", company_id, concept=concept, as_of=as_of)
        effective = (as_of or datetime(2026, 12, 9, 10, 0, tzinfo=UTC)).isoformat()
        items = [fact("Revenues", BIG), fact("Assets", None, "not_reported")]
        if concept:
            items = [i for i in items if i["concept"] == concept]
        return {"company_id": company_id, "as_of": effective, "items": items}

    def ir_sources(
        self,
        company_id: str,
        *,
        day: date | None = None,
        mode: str = "as_known_at",
        include_unverified: bool = False,
    ) -> dict[str, Any]:
        self._go(
            "ir_sources", company_id, day=day, mode=mode, include_unverified=include_unverified
        )
        return {
            "company_id": company_id,
            "day": (day or date(2026, 12, 9)).isoformat(),
            "mode": mode,
            "coverage": {
                "status": "covered",
                "source_count": 2,
                "retroactive_count": 1,
                "retroactively_removed_count": 4,
            },
            "items": [ir("https://ir.example/a", False), ir("https://ir.example/b", True)],
        }

    def jobs(self) -> dict[str, Any]:
        self._go("jobs")
        return {
            "items": [
                {
                    "id": "J1",
                    "kind": "sec_facts",
                    "key": "k1",
                    "company_id": "C1",
                    "provider": "sec",
                    "priority": 1,
                    "next_run": "2026-12-10T00:00:00+00:00",
                    "trigger": "scheduled",
                    "status": "failed",
                    "attempts": 3,
                    "last_attempt": None,
                    "last_success": None,
                    "error": "timeout",
                }
            ]
        }

    def mass_intake(self) -> dict[str, Any]:
        self._go("mass_intake")
        return {"approved": False, "changed_at": None}


def run(client: FakeClient, page: str | None = None) -> AppTest:
    at = AppTest.from_file(str(APP), default_timeout=20)
    at.session_state["client"] = client
    at.run()
    if page is not None:
        at.radio(key="page").set_value(page).run()
    return at


def texts(at: AppTest) -> str:
    parts = [e.value for e in at.markdown] + [e.value for e in at.caption]
    parts += (
        [e.value for e in at.info] + [e.value for e in at.warning] + [e.value for e in at.error]
    )
    parts += (
        [e.value for e in at.text] + [e.value for e in at.subheader] + [e.value for e in at.header]
    )
    parts += [str(m.value) for m in at.metric] + [str(m.label) for m in at.metric]
    return "\n".join(str(p) for p in parts)


def test_status_page_shows_versions_and_mass_intake() -> None:
    at = run(FakeClient())
    assert not at.exception
    content = texts(at)
    assert "1.0.0" in content and "9.8.7" in content
    assert "nicht freigegeben" in content


def test_companies_page_lists_and_selection_is_used() -> None:
    client = FakeClient()
    at = run(client, "Firmen")
    frame = at.dataframe[0].value
    assert list(frame["Name"]) == ["Alpha Corp", "Beta Inc"]
    at.selectbox(key="company_id").set_value("C2").run()
    at.radio(key="page").set_value("Fakten").run()
    assert [c for c in client.calls if c[0] == "facts"][-1][1] == ("C2",)


def test_facts_table_shows_exact_strings_and_provenance() -> None:
    at = run(FakeClient(), "Fakten")
    assert not at.exception
    frame = at.dataframe[0].value
    row = frame[frame["Konzept"] == "Revenues"].iloc[0]
    assert row["Wert"] == BIG
    assert row["Einheit"] == "USD"
    assert (
        "2023-01-01" in row["Periode"]
        and "2023-12-31" in row["Periode"]
        and "FY2023" in row["Periode"]
    )
    assert row["Accession"] == "0000320193-24-000123"
    assert row["Formular"] == "10-K"
    assert "2024-02-02" in row["Eingereicht"]
    assert "2024-02-03" in row["Abrufzeit"]
    missing = frame[frame["Konzept"] == "Assets"].iloc[0]
    assert row["Taxonomie"] == "us-gaap"
    assert row["Währung"] == "USD"
    assert row["Snapshot"] == "snap1"
    assert row["Originalfeld"] == "Revenues"
    assert row["Provenienz-Accession"] == "0000320193-24-000123"
    assert "2024-02-02" in row["Provenienz-Einreichung"]
    assert "fehlt" in missing["Wert"] and "not_reported" in missing["Wert"]


def test_facts_default_uses_now_and_shows_effective_as_of() -> None:
    client = FakeClient()
    at = run(client, "Fakten")
    call = [c for c in client.calls if c[0] == "facts"][-1]
    assert call[1] == ("C1",)
    assert call[2]["as_of"] is None and call[2]["concept"] is None
    assert "2026-12-09" in texts(at)


def test_facts_stichtag_end_of_day_utc() -> None:
    client = FakeClient()
    at = run(client, "Fakten")
    at.date_input(key="as_of_day").set_value(date(2024, 3, 31)).run()
    call = [c for c in client.calls if c[0] == "facts"][-1]
    assert call[2]["as_of"] == datetime(2024, 3, 31, 23, 59, 59, 999999, tzinfo=UTC)
    assert "2024-03-31T23:59:59" in texts(at)


def test_facts_concept_filter_passed_to_client() -> None:
    client = FakeClient()
    at = run(client, "Fakten")
    at.text_input(key="concept").set_value("Revenues").run()
    call = [c for c in client.calls if c[0] == "facts"][-1]
    assert call[2]["concept"] == "Revenues"
    assert list(at.dataframe[0].value["Konzept"]) == ["Revenues"]


def test_ir_sources_modes_and_retroactive_flag() -> None:
    client = FakeClient()
    at = run(client, "IR-Quellen")
    frame = at.dataframe[0].value
    flags = dict(zip(frame["URL"], frame["Nachträglich"], strict=True))
    assert flags["https://ir.example/a"] == "nein"
    assert flags["https://ir.example/b"] == "ja"
    assert "nachträglich entfernt: 4" in texts(at)
    for column in ("Herkunftsreferenz", "Verifiziert am", "Verifiziert von", "Notiz"):
        assert column in frame.columns
    assert [c for c in client.calls if c[0] == "ir_sources"][-1][2]["mode"] == "as_known_at"
    at.radio(key="ir_mode").set_value("as_valid_on").run()
    assert [c for c in client.calls if c[0] == "ir_sources"][-1][2]["mode"] == "as_valid_on"


def test_jobs_page_lists_status() -> None:
    at = run(FakeClient(), "Jobs")
    frame = at.dataframe[0].value
    assert list(frame["Status"]) == ["failed"]
    assert list(frame["Art"]) == ["sec_facts"]
    assert list(frame["Priorität"]) == ["1"]
    assert list(frame["Auslöser"]) == ["scheduled"]


def test_prices_and_quality_notice_without_api_calls() -> None:
    client = FakeClient()
    at = run(client, "Kurse und Datenqualität")
    content = texts(at)
    assert "noch nicht über die API verfügbar" in content
    assert "M2.19/M2.11b" in content
    assert not at.exception


def test_api_unreachable_shows_message_not_exception() -> None:
    at = run(FakeClient(fail=True))
    assert not at.exception
    assert any("nicht erreichbar" in e.value for e in at.error)


@pytest.mark.parametrize("page", ["Firmen", "Fakten", "IR-Quellen", "Jobs"])
def test_api_unreachable_on_every_page(page: str) -> None:
    at = run(FakeClient(fail=True), page)
    assert not at.exception
    assert any("nicht erreichbar" in e.value for e in at.error)


def test_empty_companies_state() -> None:
    at = run(FakeClient(companies=[]), "Fakten")
    assert not at.exception
    assert "Keine Firmen" in texts(at)


def test_client_from_env_invalid_url_stops_with_message(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RESEARCH_UI_API_URL", "http://example.com:8000")
    at = AppTest.from_file(str(APP), default_timeout=20)
    at.run()
    assert not at.exception
    assert any("API-Adresse" in e.value for e in at.error)
    assert "client" not in at.session_state


def test_client_from_env_valid_url_is_used(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []

    def fake_get(
        self: ApiClient, path: str, params: dict[str, str] | None = None
    ) -> dict[str, Any]:
        seen.append(self._base_url + path)
        if path == "/health":
            return {"contract_version": "1.0.0", "software_version": "1.2.3"}
        return {"approved": True, "changed_at": None}

    monkeypatch.setattr(ApiClient, "_get", fake_get)
    monkeypatch.setenv("RESEARCH_UI_API_URL", "http://localhost:9123")
    at = AppTest.from_file(str(APP), default_timeout=20)
    at.run()
    assert not at.exception
    assert seen[0] == "http://localhost:9123/health"
    assert "1.2.3" in texts(at)


def test_no_write_actions() -> None:
    at = run(FakeClient(), "Status")
    assert len(at.button) == 0
