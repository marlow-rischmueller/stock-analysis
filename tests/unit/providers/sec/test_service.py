"""One company ingest is atomic, repeatable and never downloads documents implicitly."""

from datetime import date

import pytest

from research.domain import Company, Security, TickerAssignment
from research.providers.sec.client import SecError
from research.providers.sec.service import SecIngestService
from research.providers.sec.transport import HttpResponse
from research.storage import StorageError


def test_ingest_idempotent_and_explicit_shards(harness, fixture_bytes):
    client, transport = harness[0](
        *[
            HttpResponse(200, {}, fixture_bytes(n))
            for n in ("tickers.json", "submissions.json", "companyfacts.json", "shard.json")
        ]
    )
    service = SecIngestService(client)
    result = service.ingest("MSFT")
    assert len(result.facts.facts) == 5
    assert len(harness[1].facts("sec:0000000001")) == 5
    assert len(transport.calls) == 3
    assert result.gaps
    service.ingest("1")
    assert len(transport.calls) == 3
    assert len(harness[1].facts("sec:0000000001")) == 5
    service.ingest("MSFT", include_historical=True)
    assert len(transport.calls) == 4
    assert len(harness[1].filings("0000000001")) == 3
    assert not harness[1].companies()


def test_failure_writes_no_database_records(harness, fixture_bytes):
    client, _ = harness[0](
        HttpResponse(200, {}, fixture_bytes("tickers.json")),
        HttpResponse(200, {}, fixture_bytes("submissions.json")),
        HttpResponse(404, {}, b"gone"),
    )
    with pytest.raises(SecError):
        SecIngestService(client).ingest("MSFT")
    assert not harness[1].snapshots()
    assert not harness[1].filings("0000000001")
    assert not harness[1].facts("sec:0000000001")


def test_writer_conflict_rolls_back_whole_batch(harness, fixture_bytes):
    client, _ = harness[0](
        *[
            HttpResponse(200, {}, fixture_bytes(n))
            for n in ("tickers.json", "submissions.json", "companyfacts.json")
        ]
    )
    company = Company(id="sec:0000000001", name="Original", cik="1", reporting_currency="USD")
    harness[1].put(company)
    with pytest.raises(StorageError):
        SecIngestService(client).ingest("MSFT", company=company.model_copy(update={"name": "New"}))
    assert harness[1].companies() == (company,)
    assert not harness[1].snapshots()
    assert not harness[1].filings("0000000001")


def test_supplied_stammdaten_and_download_membership(harness, fixture_bytes):
    client, transport = harness[0](
        *[
            HttpResponse(200, {}, fixture_bytes(n))
            for n in ("tickers.json", "submissions.json", "companyfacts.json")
        ],
        HttpResponse(200, {}, b"<html/>"),
    )
    service = SecIngestService(client)
    company = Company(
        id="sec:0000000001", name="Example Company", cik="1", reporting_currency="USD"
    )
    security = Security(
        id="share", company_id=company.id, share_class="Common", trading_currency="USD"
    )
    assignment = TickerAssignment(
        security_id="share", ticker="MSFT", exchange="Nasdaq", valid_from=date(2020, 1, 1)
    )
    result = service.ingest(
        "MSFT", company=company, securities=[security], assignments=[assignment]
    )
    assert harness[1].companies() == (company,)
    with pytest.raises(SecError):
        service.download_document(result.filings[0], ticker="MSFT", test_list=set())
    assert len(transport.calls) == 3
    document = service.download_document(result.filings[0], ticker="MSFT", test_list={"MSFT"})
    assert document.body == b"<html/>"
    assert len(transport.calls) == 4


def test_download_rejects_unrelated_ticker(harness, fixture_bytes):
    client, transport = harness[0](
        *[
            HttpResponse(200, {}, fixture_bytes(n))
            for n in ("tickers.json", "submissions.json", "companyfacts.json")
        ]
    )
    service = SecIngestService(client)
    result = service.ingest("MSFT")
    with pytest.raises(SecError):
        service.download_document(result.filings[0], ticker="BRK-B", test_list={"BRK-B"})
    assert len(transport.calls) == 3


def test_ingest_rejects_mismatched_response_company(harness, fixture_bytes):
    wrong = fixture_bytes("submissions.json").replace(b'"cik":"1"', b'"cik":"42"')
    client, _ = harness[0](
        HttpResponse(200, {}, fixture_bytes("tickers.json")),
        HttpResponse(200, {}, wrong),
        HttpResponse(200, {}, fixture_bytes("companyfacts.json")),
    )
    with pytest.raises(SecError):
        SecIngestService(client).ingest("MSFT")
    assert not harness[1].snapshots()
