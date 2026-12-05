"""Hand-computed SEC parser expectations; no source normalisation."""

from datetime import UTC, date, datetime
from decimal import Decimal

from research.domain import Provider, SnapshotStatus, SourceSnapshot
from research.providers.sec.companyfacts import parse_companyfacts
from research.providers.sec.submissions import parse_submissions
from research.providers.sec.tickers import parse_tickers


def snapshot():
    return SourceSnapshot(
        id="facts",
        provider=Provider.SEC,
        endpoint="companyfacts",
        fetched_at=datetime(2025, 3, 2, tzinfo=UTC),
        sha256="a" * 64,
        byte_count=0,
        raw_path="raw/example",
        status=SnapshotStatus.SUCCESS,
    )


def test_mapping_classes(fixture_bytes):
    mapping = parse_tickers(fixture_bytes("tickers.json"))
    assert mapping.resolve("brk.b") == "0000000042"
    assert mapping.resolve("BRK-A") == "0000000042"
    assert mapping.tickers_for("42") == ("BRK-B", "BRK-A")
    assert mapping.resolve("UNKNOWN") is None


def test_submissions_dates_amendments_and_shards(fixture_bytes):
    result = parse_submissions(fixture_bytes("submissions.json"), "1")
    assert len(result.filings) == 2
    assert result.skipped == {"invalid_filing": 1}
    first, amendment = result.filings
    assert first.filed_at == datetime(2025, 2, 1, 14, 30, tzinfo=UTC)
    assert amendment.filed_at == datetime(2025, 3, 1, tzinfo=UTC)
    assert amendment.form == "10-K/A"
    assert first.period_end == date(2024, 12, 31)
    assert first.url == "https://www.sec.gov/Archives/edgar/data/1/000000000125000001/annual.htm"
    assert result.shards == ("CIK0000000001-submissions-001.json",)
    shard = parse_submissions(fixture_bytes("shard.json"), "1", forms={"10-Q"})
    assert len(shard.filings) == 1
    assert not parse_submissions(fixture_bytes("submissions.json"), "1", forms=set()).filings


def test_facts_exact_values_revisions_and_skip_statistics(fixture_bytes):
    result = parse_companyfacts(fixture_bytes("companyfacts.json"), "sec:0000000001", snapshot())
    assert len(result.facts) == 5
    assert result.skipped == {"missing_fy": 1, "unsupported_fp": 1}
    first, revision, eps, shares, ratio = result.facts
    assert first.value == Decimal("9007199254740993")
    assert revision.value == Decimal("9007199254740994")
    assert revision.accession == "0000000001-25-000002"
    assert eps.value.as_tuple() == Decimal("1.2300").as_tuple()
    assert eps.currency == "USD"
    assert shares.currency is None and ratio.currency is None
    assert first.provenance.original_field == "us-gaap:Revenues/USD"
    assert first.provenance.snapshot_id == "facts"
    assert first.filed_at == datetime(2025, 2, 1, tzinfo=UTC)


def test_supported_forms_and_invalid_required_fields(fixture_bytes):
    import json

    data = json.loads(fixture_bytes("submissions.json"))
    recent = data["filings"]["recent"]
    for form in ("10-Q", "8-K", "20-F", "6-K", "20-F/A", "6-K/A"):
        recent["form"][0] = form
        result = parse_submissions(json.dumps(data).encode(), "1", forms={form})
        assert result.filings[0].form == form
    recent["primaryDocument"][0] = "../escape.htm"
    result = parse_submissions(json.dumps(data).encode(), "1", forms={"6-K/A"})
    assert not result.filings
    assert result.skipped == {"invalid_filing": 1}


def test_invalid_facts_are_counted_without_guessing(fixture_bytes):
    import json

    data = json.loads(fixture_bytes("companyfacts.json"), parse_int=Decimal, parse_float=Decimal)
    # Separate hand-built invalid rows: missing fp, fractional fy, reversed period.
    data = {
        "facts": {
            "us-gaap": {
                "Test": {
                    "units": {
                        "USD": [
                            {"fy": 2024},
                            {"fy": "2024.5", "fp": "FY"},
                            {
                                "fy": 2024,
                                "fp": "FY",
                                "start": "2025-01-01",
                                "end": "2024-12-31",
                                "val": 1,
                                "form": "10-K",
                                "accn": "0000000001-25-000001",
                                "filed": "2025-02-01",
                            },
                        ]
                    }
                }
            }
        }
    }
    result = parse_companyfacts(json.dumps(data).encode(), "company", snapshot())
    assert not result.facts
    assert result.skipped == {"missing_fp": 1, "invalid_fact": 2}
