"""Unabhängige synthetische Erwartungen; kein Yahoo-Zugriff, keine echten Pausen."""

import json
from datetime import UTC, datetime

import pandas as pd
import pytest

from spikes.yfinance.collect import collect
from spikes.yfinance.matrix import build_matrix, write_matrix

NOW = datetime(2026, 12, 5, 12, tzinfo=UTC)
FIELDS = (
    "history splits dividends info income_stmt quarterly_income_stmt balance_sheet "
    "quarterly_balance_sheet cashflow quarterly_cashflow recommendations "
    "recommendations_summary upgrades_downgrades analyst_price_targets "
    "earnings_estimate revenue_estimate"
).split()


class Clock:
    def __init__(self):
        self.seconds = 0.0
        self.pauses = []

    def monotonic(self):
        return self.seconds

    def sleep(self, seconds):
        self.pauses.append(seconds)
        self.seconds += seconds


class FakeTicker:
    def __init__(self, changes=None):
        self.values = dict.fromkeys(FIELDS, None)
        self.values.update(
            history=pd.DataFrame({"Close": [100.0]}, index=pd.to_datetime(["2026-11-25"])),
            info={"currency": "USD", "symbol": "MSFT"},
            analyst_price_targets={"current": 390, "mean": 400, "high": 450, "low": 350},
            recommendations=pd.DataFrame({"period": ["0m"], "buy": [10]}),
            quarterly_income_stmt=pd.DataFrame(
                {pd.Timestamp("2026-06-30"): [25]}, index=["Revenue"]
            ),
            dividends=pd.Series([0.75], index=pd.to_datetime(["2026-10-01"]), name="Dividends"),
            splits=pd.Series(dtype=float),
        )
        self.values.update(changes or {})
        self.calls = []
        self.history_args = None

    def history(self, **kwargs):
        self.history_args = kwargs
        return self._get("history")

    def _get(self, name):
        self.calls.append(name)
        value = self.values[name]
        if isinstance(value, Exception):
            raise value
        return value

    def __getattr__(self, name):
        return self._get(name)


def run(path, fake=None, clock=None):
    fake = fake or FakeTicker()
    clock = clock or Clock()
    collect(
        path,
        ["MSFT"],
        ticker_factory=lambda _: fake,
        version="fixture-1",
        now=lambda: NOW,
        monotonic=clock.monotonic,
        sleep=clock.sleep,
    )
    return json.loads((path / "manifest.json").read_text(encoding="utf-8"))


def row(rows, field):
    return next(r for r in rows if r["feld"] == field)


def test_raw_payload_metadata_and_all_endpoints(tmp_path):
    fake = FakeTicker()
    manifest = run(tmp_path / "run", fake)
    assert fake.calls == FIELDS
    assert fake.history_args == {
        "period": "1y",
        "interval": "1d",
        "auto_adjust": False,
        "raise_errors": True,
    }
    assert len(manifest["records"]) == 16
    history = manifest["records"][0]
    assert history["source"] == "Yahoo via yfinance (inoffiziell)"
    assert history["yfinance_version"] == "fixture-1"
    assert history["fetched_at"] == "2026-12-05T12:00:00+00:00"
    assert history["rows"] == 1 and history["columns"] == ["Close"]
    assert history["oldest_date"] == history["newest_date"] == "2026-11-25T00:00:00+00:00"
    assert (tmp_path / "run" / history["raw_path"]).read_bytes() == fake.values[
        "history"
    ].to_csv().encode("utf-8")
    info = next(r for r in manifest["records"] if r["endpoint"] == "info")
    assert json.loads((tmp_path / "run" / info["raw_path"]).read_text()) == fake.values["info"]


def test_exception_is_recorded_and_other_endpoints_continue(tmp_path):
    fake = FakeTicker({"info": ValueError("synthetic failure")})
    records = run(tmp_path / "run", fake)["records"]
    info = next(r for r in records if r["endpoint"] == "info")
    assert info["fehler"] is True and info["exception_type"] == "ValueError"
    assert fake.calls == FIELDS
    assert row(build_matrix([tmp_path / "run"]), "info")["status"] == "fehlend"


def test_empty_stale_and_unknown_dates(tmp_path):
    run(tmp_path / "run", FakeTicker({"earnings_estimate": pd.DataFrame()}))
    rows = build_matrix([tmp_path / "run"])
    assert row(rows, "earnings_estimate")["status"] == "leer"
    assert row(rows, "splits")["status"] == "leer"
    assert row(rows, "history")["status"] == "veraltet"
    assert row(rows, "quarterly_income_stmt")["status"] == "veraltet"
    assert row(rows, "analyst_price_targets")["zeitbezug"] == "unbekannt"
    assert row(rows, "analyst_price_targets.mean")["status"] == "vorhanden"
    assert all(r["verifiziert"] == "unverifiziert" for r in rows)
    assert row(build_matrix([tmp_path / "run"], prices_days=15), "history")["status"] == "vorhanden"


def test_schema_and_value_changes_between_runs(tmp_path):
    run(tmp_path / "one")
    run(
        tmp_path / "two",
        FakeTicker(
            {
                "history": pd.DataFrame(
                    {"Close": [100], "Volume": [2]}, index=pd.to_datetime(["2026-12-04"])
                ),
                "analyst_price_targets": {"current": 390, "mean": 420, "high": 450, "low": 350},
                "recommendations": pd.DataFrame({"period": ["0m"], "buy": [12]}),
            }
        ),
    )
    rows = build_matrix([tmp_path / "one", tmp_path / "two"])
    latest = [r for r in rows if r["lauf"] == str(tmp_path / "two")]
    assert row(latest, "history")["schemaänderung"] is True
    assert row(latest, "analyst_price_targets")["wertänderung"] is True
    assert row(latest, "recommendations")["wertänderung"] is True
    assert row(latest, "history.Volume")["status"] == "vorhanden"
    assert row(rows, "history.Volume")["status"] == "fehlend"
    write_matrix(rows, tmp_path / "report")
    assert "unverifiziert" in (tmp_path / "report/matrix.md").read_text(encoding="utf-8")
    assert "fehlerquote" in (tmp_path / "report/matrix.csv").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "error", [TimeoutError(), ConnectionError(), type("YFRateLimitError", (Exception,), {})()]
)
def test_bounded_retry_and_injected_pauses(tmp_path, error):
    clock = Clock()
    fake = FakeTicker({"info": error})
    manifest = run(tmp_path / "run", fake, clock)
    assert fake.calls.count("info") == 2
    assert clock.pauses == [1.0] * 3 + [30.0] + [1.0] * 12
    assert manifest["duration_seconds"] == 45
    assert manifest["error_rate"] == 1 / 16
    assert manifest["records"][3]["attempts"] == 2


def test_successful_retry_keeps_first_failure(tmp_path):
    fake = FakeTicker()
    original = fake._get

    def get(name):
        if name == "info" and "info" not in fake.calls:
            fake.calls.append(name)
            raise TimeoutError()
        return original(name)

    fake._get = get
    record = run(tmp_path / "run", fake)["records"][3]
    assert record["fehler"] is False
    assert record["attempt_errors"] == ["TimeoutError"]


def test_no_overwrites_or_ticker_path_escape(tmp_path):
    out = tmp_path / "run"
    with pytest.raises(ValueError):
        collect(out, ["../escape"], ticker_factory=lambda _: FakeTicker(), version="fake")
    assert not out.exists()
    run(out)
    with pytest.raises(FileExistsError):
        run(out)


def test_rating_dates_and_threshold(tmp_path):
    run(
        tmp_path / "run",
        FakeTicker(
            {
                "upgrades_downgrades": pd.DataFrame(
                    {"Firm": ["Test Bank"], "FromGrade": ["Hold"], "ToGrade": ["Buy"]},
                    index=pd.to_datetime(["2026-05-01"]),
                )
            }
        ),
    )
    assert row(build_matrix([tmp_path / "run"]), "upgrades_downgrades")["status"] == "veraltet"
    assert (
        row(build_matrix([tmp_path / "run"], analyst_days=300), "upgrades_downgrades")["status"]
        == "vorhanden"
    )


def test_requires_runs_and_nonnegative_thresholds():
    with pytest.raises(ValueError):
        build_matrix([])
    with pytest.raises(ValueError):
        build_matrix([], prices_days=-1)
