"""Handgeschriebene Archiv-Fixtures, unabhängig vom Collector erzeugt."""

import json

from spikes.yfinance.matrix import build_matrix


def archive(path, target, consensus):
    path.mkdir()
    (path / "targets.json").write_text(target, encoding="utf-8")
    (path / "consensus.csv").write_text(consensus, encoding="utf-8")
    (path / "manifest.json").write_text(
        json.dumps(
            {
                "started_at": "2026-12-05T12:00:00+00:00",
                "duration_seconds": 17,
                "error_rate": 0.25,
                "records": [
                    {
                        "ticker": "MSFT",
                        "endpoint": "analyst_price_targets",
                        "columns": ["mean", "high"],
                        "fields": {"mean": "vorhanden", "high": "vorhanden"},
                        "status": "vorhanden",
                        "newest_date": None,
                        "duration_seconds": 2,
                        "raw_path": "targets.json",
                    },
                    {
                        "ticker": "MSFT",
                        "endpoint": "recommendations",
                        "columns": ["period", "buy"],
                        "fields": {"period": "vorhanden", "buy": "vorhanden"},
                        "status": "vorhanden",
                        "newest_date": None,
                        "duration_seconds": 3,
                        "raw_path": "consensus.csv",
                    },
                    {
                        "ticker": "MSFT",
                        "endpoint": "history",
                        "columns": ["Close"],
                        "fields": {"Close": "vorhanden"},
                        "status": "vorhanden",
                        "fetched_at": "2026-12-05T12:00:00+00:00",
                        "newest_date": "2026-11-25T12:00:00+00:00",
                        "duration_seconds": 1,
                    },
                    {
                        "ticker": "MSFT",
                        "endpoint": "info",
                        "columns": [],
                        "fields": {},
                        "status": "fehlend",
                        "fehler": True,
                        "exception_type": "ValueError",
                        "newest_date": None,
                        "duration_seconds": 1,
                    },
                ],
            }
        ),
        encoding="utf-8",
    )


def test_archive_statuses_and_changes_are_independent_of_collector(tmp_path):
    first, second = tmp_path / "one", tmp_path / "two"
    archive(first, '{"mean": 400, "high": 450}', ",period,buy\n0,0m,10\n")
    archive(second, '{"mean": 420, "high": 450}', ",period,buy\n0,0m,12\n")
    rows = build_matrix([first, second])
    latest = {r["feld"]: r for r in rows if r["lauf"] == str(second)}
    assert latest["history"]["status"] == "veraltet"
    assert latest["history"]["alter_tage"] == 10
    assert latest["info"]["status"] == "fehlend"
    assert latest["info"]["exceptiontyp"] == "ValueError"
    assert latest["analyst_price_targets"]["wertänderung"] is True
    assert latest["recommendations"]["wertänderung"] is True
    assert latest["analyst_price_targets.current"]["status"] == "fehlend"
    assert latest["analyst_price_targets"]["zeitbezug"] == "unbekannt"
    assert latest["history"]["laufzeit_s"] == 17
    assert latest["history"]["fehlerquote"] == 0.25


def test_key_or_column_order_is_not_a_value_change(tmp_path):
    first, second = tmp_path / "one", tmp_path / "two"
    archive(first, '{"mean": 400, "high": 450}', ",period,buy\n0,0m,10\n")
    archive(second, '{"high": 450, "mean": 400}', ",buy,period\n0,10,0m\n")
    latest = [r for r in build_matrix([first, second]) if r["lauf"] == str(second)]
    assert all(r["wertänderung"] is False for r in latest)
    assert all(r["schemaänderung"] is False for r in latest)
