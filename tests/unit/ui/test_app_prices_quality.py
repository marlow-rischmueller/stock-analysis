"""M2.11b: securities, prices and data quality pages via AppTest with a fake client."""

from datetime import UTC, date, datetime
from typing import Any

import pytest
from streamlit.testing.v1 import AppTest

from research.ui.client import PRICE_BASES, ApiClientError
from tests.unit.ui.test_app import FakeClient, run, texts

PAGES = ["Kurse", "Datenqualität"]


def security(sid: str, share_class: str = "common", isin: str | None = "US0378331005") -> Any:
    return {
        "id": sid,
        "company_id": "C1",
        "share_class": share_class,
        "trading_currency": "USD",
        "isin": isin,
        "mic": "XNAS",
    }


def bar(
    day: str, close: str | None, basis: str = "unadjusted", delayed: bool = True
) -> dict[str, Any]:
    return {
        "security_id": "S1",
        "trading_day": day,
        "open": "1234567890.123456",
        "high": "0.000001",
        "low": "100",
        "close": close,
        "volume": 9007199254740993,
        "price_basis": basis,
        "currency": "USD",
        "delayed": delayed,
        "provenance": {
            "snapshot_id": "snapP",
            "provider": "stooq",
            "original_field": "Close",
            "retrieved_at": "2024-04-01T05:06:07+00:00",
            "accession": None,
            "filed_at": None,
        },
    }


def finding(rule: str, severity: str, reason: str) -> dict[str, Any]:
    period = {
        "kind": "fiscal_year",
        "start": "2023-01-01",
        "end": "2023-12-31",
        "fiscal_year": 2023,
        "quarter": 2,
        "calendar_issue": "CALISSUE_X",
    }
    affected = dict(period, start="2022-01-01", end="2022-12-31", fiscal_year=2022, quarter=None)
    return {
        "rule_id": rule,
        "severity": severity,
        "status": "open",
        "metric": "Revenues",
        "period": period,
        "measured": [{"key": "delta", "value": "0.123456789012345678"}],
        "tolerance": "0.05",
        "reason": reason,
        "provenance": [
            {
                "snapshot_id": "snapQ",
                "provider": "sec",
                "original_field": "Revenues",
                "retrieved_at": "2024-02-03T04:05:06+00:00",
                "accession": "0000320193-24-000123",
                "filed_at": "2024-02-02T00:00:00+00:00",
            }
        ],
        "affected_periods": [affected],
    }


def quality_data(
    *,
    blocked: bool = True,
    lookback: bool = False,
    unknown: bool = False,
    assessment: bool = True,
    blocked_reasons: list[str] | None = None,
    security_note: str | None = None,
    schedule_note: str | None = None,
) -> dict[str, Any]:
    result = {
        "quality_version": "q-7",
        "score": "87.500000000000001",
        "coverage": "0.9",
        "weights_validated": True,
        "valuation_blocked": blocked,
        "blocking_reasons": (
            ["GRUND_EINS_XYZ", "GRUND_ZWEI_XYZ"] if blocked_reasons is None else blocked_reasons
        )
        if blocked
        else [],
        "components": [
            {
                "name": "completeness",
                "score": "0.75",
                "weight": 40,
                "effective_weight": "0.4",
                "formula": "FORMEL_ABC",
                "inputs": [{"key": "present", "value": "3"}],
                "reason": "BEGRUENDUNG_ABC",
            }
        ],
        "findings": [
            finding("RULE_A", "error", "TEXT_BEFUND_A"),
            finding("RULE_B", "warning", "TEXT_BEFUND_B"),
        ],
    }
    return {
        "company_id": "C1",
        "as_of": "2026-12-09T10:00:00+00:00",
        "versions": {
            "service": "svc-1",
            "normalization": "norm-VERSION-3",
            "quality": "qual-VERSION-4",
            "history": "hist-1",
        },
        "identity_basis": "as_known",
        "lookback_risk": lookback,
        "recorded_unknown": [{"kind": "cik", "key": ["0000999999"]}] if unknown else [],
        "series": [
            {
                "series": 1,
                "series_id": "SER-1",
                "current": True,
                "ciks": ["0000320193"],
                "fact_count": 12,
                "segments": [],
            }
        ],
        "unassigned_fact_count": 2,
        "security_id": "S1",
        "security_note": security_note,
        "price_basis": "unadjusted",
        "price_count": 250,
        "action_count": 3,
        "schedule_note": schedule_note,
        "quality": result if assessment else None,
        "quality_note": None if assessment else "NOTIZ_KEINE_QUALITAET",
    }


class PQClient(FakeClient):
    def __init__(
        self,
        *,
        securities: list[dict[str, Any]] | None = None,
        bars: list[dict[str, Any]] | None = None,
        quality: dict[str, Any] | None = None,
        fail_on: str | None = None,
        error: ApiClientError | None = None,
    ) -> None:
        super().__init__()
        self.securities_data = [security("S1")] if securities is None else securities
        self.bars = (
            [bar("2024-03-28", "171.48"), bar("2024-03-29", "172.5")] if bars is None else bars
        )
        self.quality_data = quality_data() if quality is None else quality
        self.fail_on = fail_on
        self.error = error or ApiClientError("Ungültige Anfrage.", kind="invalid_request")

    def securities(self, company_id: str) -> dict[str, Any]:
        self._go("securities", company_id)
        if self.fail_on == "securities":
            raise self.error
        return {"company_id": company_id, "items": self.securities_data}

    def prices(
        self,
        security_id: str,
        *,
        basis: str,
        as_of: datetime | None = None,
        from_day: date | None = None,
        to_day: date | None = None,
    ) -> dict[str, Any]:
        self._go("prices", security_id, basis=basis, as_of=as_of, from_day=from_day, to_day=to_day)
        if self.fail_on == "prices":
            raise self.error
        items = [dict(b, price_basis=basis) for b in self.bars]
        return {
            "security_id": security_id,
            "basis": basis,
            "as_of": "2026-12-09T10:00:00+00:00",
            "from_day": None,
            "to_day": None,
            "items": items,
        }

    def quality(self, company_id: str, *, as_of: datetime | None = None) -> dict[str, Any]:
        self._go("quality", company_id, as_of=as_of)
        if self.fail_on == "quality":
            raise self.error
        return self.quality_data


def last(client: FakeClient, name: str) -> tuple[str, tuple[Any, ...], dict[str, Any]]:
    return [c for c in client.calls if c[0] == name][-1]


def frame_of(at: AppTest, column: str) -> Any:
    for element in at.dataframe:
        if column in element.value.columns:
            return element.value
    raise AssertionError(f"no table with column {column}")


# --- prices -------------------------------------------------------------------------------


def test_pages_list_has_prices_and_quality_and_no_pending_notice() -> None:
    at = run(PQClient(), "Kurse")
    assert not at.exception
    assert "noch nicht über die API verfügbar" not in texts(at)
    assert "M2.11b" not in texts(at)
    assert "Kurse" in at.radio(key="page").options
    assert "Datenqualität" in at.radio(key="page").options


def test_prices_table_exact_strings_default_unadjusted() -> None:
    client = PQClient()
    at = run(client, "Kurse")
    assert not at.exception
    call = last(client, "prices")
    assert call[1] == ("S1",)
    assert call[2]["basis"] == "unadjusted"
    assert call[2]["as_of"] is None
    frame = frame_of(at, "Datum")
    row = frame[frame["Datum"] == "2024-03-28"].iloc[0]
    assert row["Open"] == "1234567890.123456"
    assert row["High"] == "0.000001"
    assert row["Low"] == "100"
    assert row["Close"] == "171.48"
    assert row["Volume"] == "9007199254740993"
    assert row["Basis"] == "unadjusted"
    assert row["Währung"] == "USD"
    assert row["Quelle"] == "stooq"
    assert "2024-04-01" in row["Abrufzeit"]
    assert row["Snapshot"] == "snapP"
    assert row["Originalfeld"] == "Close"
    assert list(frame["Datum"]) == ["2024-03-28", "2024-03-29"]
    assert "unadjusted" in texts(at)


def test_prices_missing_values_shown_as_dash() -> None:
    client = PQClient(bars=[bar("2024-03-28", None)])
    at = run(client, "Kurse")
    assert frame_of(at, "Datum").iloc[0]["Close"] == "–"


def test_basis_options_only_those_offered_and_switch_is_used() -> None:
    client = PQClient()
    at = run(client, "Kurse")
    assert tuple(at.radio(key="price_basis").options) == PRICE_BASES
    at.radio(key="price_basis").set_value("split_and_dividend_adjusted").run()
    assert last(client, "prices")[2]["basis"] == "split_and_dividend_adjusted"
    assert frame_of(at, "Datum").iloc[0]["Basis"] == "split_and_dividend_adjusted"


def test_prices_stichtag_end_of_day_with_microseconds() -> None:
    client = PQClient()
    at = run(client, "Kurse")
    at.date_input(key="price_as_of_day").set_value(date(2024, 3, 31)).run()
    assert last(client, "prices")[2]["as_of"] == datetime(
        2024, 3, 31, 23, 59, 59, 999999, tzinfo=UTC
    )


def test_prices_range_passed_to_client() -> None:
    client = PQClient()
    at = run(client, "Kurse")
    at.date_input(key="price_from").set_value(date(2024, 1, 2)).run()
    at.date_input(key="price_to").set_value(date(2024, 3, 29)).run()
    kwargs = last(client, "prices")[2]
    assert kwargs["from_day"] == date(2024, 1, 2)
    assert kwargs["to_day"] == date(2024, 3, 29)


def test_prices_range_from_after_to_warns_without_api_call() -> None:
    client = PQClient()
    at = run(client, "Kurse")
    at.date_input(key="price_to").set_value(date(2024, 1, 2)).run()
    calls_before = len([c for c in client.calls if c[0] == "prices"])
    at.date_input(key="price_from").set_value(date(2024, 3, 29)).run()
    assert not at.exception
    assert len([c for c in client.calls if c[0] == "prices"]) == calls_before
    assert any("Von-Datum" in w.value for w in at.warning)


def test_single_security_no_selection_hint() -> None:
    at = run(PQClient(), "Kurse")
    assert "mehrere wertpapiere" not in texts(at).lower()


def test_multiple_securities_hint_and_selection_used() -> None:
    client = PQClient(securities=[security("S1"), security("S2", "class_b", None)])
    at = run(client, "Kurse")
    assert "mehrere wertpapiere" in texts(at).lower()
    assert last(client, "prices")[1] == ("S1",)
    at.selectbox(key="security_id").set_value("S2").run()
    assert last(client, "prices")[1] == ("S2",)


def test_no_securities_state_without_price_call() -> None:
    client = PQClient(securities=[])
    at = run(client, "Kurse")
    assert not at.exception
    assert "Keine Wertpapiere" in texts(at)
    assert [c for c in client.calls if c[0] == "prices"] == []


def test_no_prices_state() -> None:
    at = run(PQClient(bars=[]), "Kurse")
    assert not at.exception
    assert "Keine Kurse" in texts(at)


@pytest.mark.parametrize(
    ("error", "text"),
    [
        (ApiClientError("Eintrag nicht gefunden.", kind="not_found"), "nicht gefunden"),
        (ApiClientError("Identität mehrdeutig, bitte prüfen.", kind="conflict"), "mehrdeutig"),
        (ApiClientError("Ungültige Anfrage.", kind="invalid_request"), "Ungültige Anfrage"),
    ],
)
@pytest.mark.parametrize("fail_on", ["securities", "prices"])
def test_prices_api_errors_shown_not_raised(error: ApiClientError, text: str, fail_on: str) -> None:
    at = run(PQClient(fail_on=fail_on, error=error), "Kurse")
    assert not at.exception
    assert any(text in e.value for e in at.error)


def test_prices_page_unreachable() -> None:
    client = PQClient()
    client.fail = True
    at = run(client, "Kurse")
    assert not at.exception
    assert any("nicht erreichbar" in e.value for e in at.error)


# --- quality ------------------------------------------------------------------------------


def test_quality_blocked_shows_block_and_all_reasons() -> None:
    client = PQClient()
    at = run(client, "Datenqualität")
    assert not at.exception
    assert last(client, "quality")[1] == ("C1",)
    assert last(client, "quality")[2]["as_of"] is None
    errors = " ".join(e.value for e in at.error)
    assert "Bewertungssperre" in errors
    assert "GRUND_EINS_XYZ" in errors and "GRUND_ZWEI_XYZ" in errors


def test_quality_not_blocked_shows_success_and_no_error() -> None:
    at = run(PQClient(quality=quality_data(blocked=False)), "Datenqualität")
    assert not at.exception
    assert list(at.error) == []
    assert any("Keine Bewertungssperre" in s.value for s in at.success)


def test_quality_findings_table_exact() -> None:
    at = run(PQClient(), "Datenqualität")
    frame = frame_of(at, "Regel")
    assert list(frame["Regel"]) == ["RULE_A", "RULE_B"]
    row = frame.iloc[0]
    assert row["Schwere"] == "error"
    assert row["Status"] == "open"
    assert row["Metrik"] == "Revenues"
    assert row["Text"] == "TEXT_BEFUND_A"
    assert row["Toleranz"] == "0.05"
    assert "delta=0.123456789012345678" in row["Messwerte"]
    assert "2023-01-01" in row["Periode"] and "2023-12-31" in row["Periode"]
    assert "sec" in row["Belege"] and "snapQ" in row["Belege"]
    assert "0000320193-24-000123" in row["Belege"]


def test_quality_components_series_and_score_strings() -> None:
    at = run(PQClient(), "Datenqualität")
    comp = frame_of(at, "Komponente").iloc[0]
    assert comp["Komponente"] == "completeness"
    assert comp["Score"] == "0.75"
    assert comp["Formel"] == "FORMEL_ABC"
    assert comp["Begründung"] == "BEGRUENDUNG_ABC"
    series = frame_of(at, "Reihe").iloc[0]
    assert series["Reihe"] == "SER-1"
    assert series["Aktuell"] == "ja"
    content = texts(at)
    assert "87.500000000000001" in content
    assert "norm-VERSION-3" in content and "qual-VERSION-4" in content
    assert "250" in content


def test_quality_lookback_risk_flagged_with_correct_wording() -> None:
    at = run(PQClient(quality=quality_data(lookback=True)), "Datenqualität")
    joined = " ".join(w.value for w in at.warning)
    assert "Lookback-Risiko" in joined
    assert "ohne Erfassungszeit" in joined
    assert "nicht sicher reproduzierbar" in joined
    assert "rückwirkend" not in joined
    plain = run(PQClient(quality=quality_data(lookback=False)), "Datenqualität")
    assert not any("Lookback-Risiko" in w.value for w in plain.warning)


def test_quality_recorded_unknown_flagged_with_correct_wording() -> None:
    at = run(PQClient(quality=quality_data(unknown=True)), "Datenqualität")
    joined = " ".join(w.value for w in at.warning)
    assert "Erfassungszeit unbekannt" in joined
    assert "Näherung" in joined and "fachliche Gültigkeit" in joined
    assert "erst nach dem Stichtag erfasst" in joined
    assert "0000999999" in joined
    assert "erfasst, aber unbekannt" not in joined.lower()
    plain = run(PQClient(quality=quality_data(unknown=False)), "Datenqualität")
    assert not any("Erfassungszeit unbekannt" in w.value for w in plain.warning)


def test_quality_without_assessment_shows_note() -> None:
    at = run(PQClient(quality=quality_data(assessment=False)), "Datenqualität")
    assert not at.exception
    assert "NOTIZ_KEINE_QUALITAET" in texts(at)
    assert not any("Bewertungssperre" in e.value for e in at.error)


def test_quality_stichtag_end_of_day() -> None:
    client = PQClient()
    at = run(client, "Datenqualität")
    at.date_input(key="quality_as_of_day").set_value(date(2024, 3, 31)).run()
    assert last(client, "quality")[2]["as_of"] == datetime(
        2024, 3, 31, 23, 59, 59, 999999, tzinfo=UTC
    )


@pytest.mark.parametrize(
    ("error", "text"),
    [
        (ApiClientError("Eintrag nicht gefunden.", kind="not_found"), "nicht gefunden"),
        (ApiClientError("Identität mehrdeutig, bitte prüfen.", kind="conflict"), "mehrdeutig"),
        (ApiClientError("Ungültige Anfrage.", kind="invalid_request"), "Ungültige Anfrage"),
    ],
)
def test_quality_api_errors_shown_not_raised(error: ApiClientError, text: str) -> None:
    at = run(PQClient(fail_on="quality", error=error), "Datenqualität")
    assert not at.exception
    assert any(text in e.value for e in at.error)


def test_quality_empty_companies_state() -> None:
    client = PQClient()
    client.companies_data = []
    at = run(client, "Datenqualität")
    assert "Keine Firmen" in texts(at)


def test_prices_and_quality_have_no_write_actions() -> None:
    for page in PAGES:
        assert len(run(PQClient(), page).button) == 0


# --- fix-1: gaps found by review 1 --------------------------------------------------------


def test_stichtag_pickers_cannot_select_the_future() -> None:
    today = datetime.now(UTC).date()
    prices = run(PQClient(), "Kurse")
    quality = run(PQClient(), "Datenqualität")
    for at, key in ((prices, "price_as_of_day"), (quality, "quality_as_of_day")):
        assert at.date_input(key=key).proto.max == today.isoformat()


def test_delayed_flag_shown_per_row() -> None:
    bars = [bar("2024-03-28", "1", delayed=True), bar("2024-03-29", "2", delayed=False)]
    frame = frame_of(run(PQClient(bars=bars), "Kurse"), "Datum")
    assert list(frame["Verzögert"]) == ["ja", "nein"]


def test_notes_shown_in_german_with_code_in_parentheses() -> None:
    data = quality_data(security_note="multiple_securities", schedule_note="CODE_SCHEDULE_Q")
    content = texts(run(PQClient(quality=data), "Datenqualität"))
    assert "Mehrere Wertpapiere" in content and "(multiple_securities)" in content
    assert "Einreichungsplan nicht bewertbar" in content and "(CODE_SCHEDULE_Q)" in content
    none = quality_data(security_note="no_security")
    assert "Kein Wertpapier" in texts(run(PQClient(quality=none), "Datenqualität"))
    assert "(no_security)" in texts(run(PQClient(quality=none), "Datenqualität"))


def test_quality_note_in_german_with_code() -> None:
    data = quality_data(assessment=False)
    data["quality_note"] = "no_cik_section_at_as_of"
    content = texts(run(PQClient(quality=data), "Datenqualität"))
    assert "Kein CIK-Abschnitt zum Stichtag" in content
    assert "(no_cik_section_at_as_of)" in content


def test_all_four_versions_shown() -> None:
    content = texts(run(PQClient(), "Datenqualität"))
    for version in ("svc-1", "norm-VERSION-3", "qual-VERSION-4", "hist-1"):
        assert version in content


def test_evidence_contains_original_field() -> None:
    row = frame_of(run(PQClient(), "Datenqualität"), "Regel").iloc[0]
    assert "sec:snapQ/Revenues" in row["Belege"]


def test_findings_show_affected_periods_and_period_details() -> None:
    row = frame_of(run(PQClient(), "Datenqualität"), "Regel").iloc[0]
    assert "GJ 2023" in row["Periode"] and "Q2" in row["Periode"]
    assert "CALISSUE_X" in row["Periode"]
    assert "2022-01-01" in row["Betroffene Perioden"]
    assert "2022-12-31" in row["Betroffene Perioden"]
    assert "GJ 2022" in row["Betroffene Perioden"]


def test_blocked_with_empty_reason_list_says_none_given() -> None:
    data = quality_data(blocked=True, blocked_reasons=[])
    errors = " ".join(e.value for e in run(PQClient(quality=data), "Datenqualität").error)
    assert "Bewertungssperre" in errors
    assert "Gründe: keine angegeben" in errors
