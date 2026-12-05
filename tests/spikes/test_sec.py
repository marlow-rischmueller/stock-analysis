"""Handgeschriebene, unabhängige SEC-Beispiele; ausschließlich Offline-HTTP."""

import gzip
import hashlib
import json
from urllib.parse import quote

import pytest

from research.config import SecAccessBlocked, Settings
from spikes.sec.analyze import coverage, report
from spikes.sec.collect import Collector, Response, collect

CONTACT = "kontakt.test@example.invalid"


class Clock:
    value = 0.0

    def now(self):
        return self.value

    def sleep(self, seconds):
        self.value += seconds


@pytest.fixture
def facts():
    def fact(start, end, val, filed="2024-02-01", accn="annual", form="10-K"):
        return dict(start=start, end=end, val=val, filed=filed, accn=accn, form=form)

    return {
        "facts": {
            "us-gaap": {
                "Revenues": {
                    "units": {
                        "USD": [
                            fact("2023-01-01", "2023-12-31", 100),
                            fact("2023-01-01", "2023-03-31", 20),
                            fact("2023-01-01", "2023-06-30", 45),
                            fact("2023-01-01", "2023-09-30", 70),
                            fact("2023-04-01", "2023-06-30", 25),
                            fact("2023-07-01", "2023-09-30", 25),
                            fact("2022-01-01", "2022-12-31", 80, "2023-02-01", "old"),
                            fact("2022-01-01", "2022-12-31", 82),
                        ]
                    }
                },
                "Assets": {"units": {"USD": []}},
            }
        }
    }


def settings(**kw):
    return Settings(_env_file=None, sec_contact_email=CONTACT, **kw)


def test_coverage(facts):
    rows = {r["metric"]: r for r in coverage(facts)}
    r = rows["revenue"]
    assert r["tag"] == "us-gaap:Revenues"
    assert r["fy_count"] == 2
    assert r["quarter_count"] == 3
    assert r["period_types"] == {"FY": 3, "Q": 3, "YTD": 2}
    assert r["oldest"] == "2022-12-31"
    assert r["newest"] == "2023-12-31"
    assert r["restatements"] == 1
    assert r["restatement_examples"][0]["values"] == [80, 82]
    assert r["q4"][0]["value"] == 30
    assert r["q4"][1]["status"] == "nicht ableitbar"
    assert rows["assets"]["status"] == "fehlend"


def test_q4_refuses_mixed_filings_units_and_incomplete(facts):
    data = facts["facts"]["us-gaap"]["Revenues"]["units"]["USD"]
    data[1]["accn"] = "different"
    assert coverage(facts)[0]["q4"][0]["status"] == "nicht ableitbar"
    data.pop(1)
    assert coverage(facts)[0]["q4"][0]["status"] == "nicht ableitbar"


def test_tag_priority(facts):
    facts["facts"]["us-gaap"]["Other"] = facts["facts"]["us-gaap"]["Revenues"]
    assert (
        coverage(facts, {"revenue": ["us-gaap:Other", "us-gaap:Revenues"]})[0]["tag"]
        == "us-gaap:Other"
    )


def test_eps_not_additive(facts):
    rows = coverage(facts, {"eps_diluted": ["us-gaap:Revenues"]})
    assert all(q["status"] == "nicht ableitbar" for q in rows[0]["q4"])


def test_units_not_mixed(facts):
    units = facts["facts"]["us-gaap"]["Revenues"]["units"]
    units["EUR"] = [units["USD"].pop(1)]
    assert coverage(facts)[0]["q4"][0]["status"] == "nicht ableitbar"


def test_period_windows_configurable(facts):
    from spikes.sec.analyze import PeriodWindows

    assert coverage(facts, windows=PeriodWindows(q_min=91))[0]["quarter_count"] == 2


def test_cache_tamper_no_refetch(tmp_path):
    c = Collector(tmp_path, settings(), http=lambda *a: Response(200, b"{}", "application/json"))
    c.fetch("https://data.sec.gov/a", "a")
    (tmp_path / "a").write_bytes(b"changed")
    with pytest.raises(ValueError, match="Integrit"):
        c.fetch("https://data.sec.gov/a", "a")


@pytest.mark.parametrize("module", ["spikes.sec.collect", "spikes.sec.analyze"])
def test_cli_argument_errors_are_private(module, monkeypatch, capsys):
    import importlib

    required = (
        ["--env-file", "unused", "--out", "unused"]
        if module.endswith("collect")
        else ["unused", "--out", "unused"]
    )
    monkeypatch.setattr("sys.argv", [module, *required, "--unknown", CONTACT.upper()])
    with pytest.raises(SystemExit):
        importlib.import_module(module).main()
    output = capsys.readouterr()
    assert CONTACT.casefold() not in (output.out + output.err).casefold()


def test_placeholder_no_request(tmp_path):
    calls = []
    with pytest.raises(SecAccessBlocked):
        collect(
            tmp_path,
            ["MSFT"],
            Settings(_env_file=None, sec_contact_email="<kontakt-email>"),
            http=lambda *a: calls.append(a),
        )
    assert calls == []
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("status", [403, 429, 500, 503])
def test_backoff_rate_archive_cache(tmp_path, status):
    clock = Clock()
    calls = []
    payload = gzip.compress(b'{"ok":true}')

    def http(req, timeout):
        calls.append(clock.now())
        assert req.get_header("User-agent") == settings().sec_user_agent()
        return Response(status if len(calls) == 1 else 200, payload, "application/json", "gzip")

    client = Collector(tmp_path, settings(), http=http, monotonic=clock.now, sleep=clock.sleep)
    assert client.fetch("https://data.sec.gov/a", "a.json") == {"ok": True}
    assert calls == [0, 10]
    client.fetch("https://data.sec.gov/b", "b.json")
    assert calls[-1] == 10.5
    client.fetch("https://data.sec.gov/a", "a.json")
    assert len(calls) == 3
    raw = tmp_path / "a.json"
    assert raw.read_bytes() == payload
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["records"][1]["sha256"] == hashlib.sha256(payload).hexdigest()
    assert manifest["records"][0]["status"] == status
    assert manifest["records"][1]["size"] == len(payload)
    assert CONTACT.casefold() not in (tmp_path / "manifest.json").read_text().casefold()


def test_retry_budget_and_exception_privacy(tmp_path, capsys):
    clock = Clock()
    calls = []

    def http(req, timeout):
        calls.append(1)
        return Response(429, b"busy", CONTACT.upper(), "")

    c = Collector(tmp_path, settings(), http=http, monotonic=clock.now, sleep=clock.sleep)
    assert c.fetch("https://data.sec.gov/a", "a") is None
    assert len(calls) == 3

    def broken(req, timeout):
        raise RuntimeError(quote(CONTACT.upper(), safe=""))

    c.http = broken
    assert c.fetch("https://data.sec.gov/b", "b") is None
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert CONTACT.casefold() not in path.read_text().casefold()
            assert quote(CONTACT, safe="").casefold() not in path.read_text().casefold()
    assert capsys.readouterr() == ("", "")


def test_block_and_rate_boundaries(tmp_path):
    with pytest.raises(SecAccessBlocked):
        Collector(tmp_path, Settings(_env_file=None, sec_contact_email="<kontakt-email>"))
    for rate in [11, float("nan"), 0]:
        with pytest.raises(ValueError):
            Collector(tmp_path, settings(), rate=rate)


def test_response_echo_not_archived(tmp_path):
    c = Collector(
        tmp_path,
        settings(),
        http=lambda *a: Response(200, quote(CONTACT).upper().encode(), "text/plain", ""),
    )
    assert c.fetch("https://data.sec.gov/a", "a") is None
    assert not (tmp_path / "a").exists()


def test_mapping_filings_and_report(tmp_path, facts):
    calls = []
    mapping = {
        "0": {"ticker": "BRK-B", "cik_str": 1067983},
        "1": {"ticker": "BRK-A", "cik_str": 1067983},
    }
    submissions = {
        "filings": {
            "recent": {
                "form": ["8-K", "10-Q", "10-K"],
                "accessionNumber": ["a", "0001067983-24-000002", "0001067983-24-000001"],
                "primaryDocument": ["a.htm", "quarter.htm", "annual.htm"],
                "filingDate": ["2024-05-01", "2024-04-01", "2024-02-01"],
            }
        }
    }

    def http(req, timeout):
        calls.append(req.full_url)
        value = (
            mapping
            if "company_tickers" in req.full_url
            else facts
            if "companyfacts" in req.full_url
            else submissions
        )
        return Response(
            200,
            b"<html/>" if req.full_url.endswith("htm") else json.dumps(value).encode(),
            "text/html" if req.full_url.endswith("htm") else "application/json",
            "",
        )

    clock = Clock()
    collect(tmp_path, ["BRK-B"], settings(), http=http, monotonic=clock.now, sleep=clock.sleep)
    assert len(calls) == 5
    assert any("CIK0001067983.json" in url for url in calls)
    assert any("000106798324000002/quarter.htm" in url for url in calls)
    collect(tmp_path, ["BRK-B"], settings(), http=http, monotonic=clock.now, sleep=clock.sleep)
    assert len(calls) == 5
    report(tmp_path, tmp_path / "report.md")
    assert "BRK-A" in (tmp_path / "mapping.json").read_text()
    assert "BRK-B" in (tmp_path / "report.md").read_text()
    assert "fehlend" in (tmp_path / "report.md").read_text()
    assert "SEC EDGAR" in (tmp_path / "report.csv").read_text()


def test_output_traversal(tmp_path):
    c = Collector(tmp_path, settings())
    with pytest.raises(ValueError):
        c.fetch("https://data.sec.gov/a", "../escape")
    with pytest.raises(ValueError):
        collect(tmp_path, ["../escape"], settings())
