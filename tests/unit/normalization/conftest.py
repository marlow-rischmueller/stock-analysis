"""Hand-written SEC examples; no sockets or runtime configuration."""

import hashlib
import socket
from datetime import UTC, datetime
from pathlib import Path

import pytest

from research.domain import Provider, SnapshotStatus, SourceSnapshot
from research.providers.sec.companyfacts import parse_companyfacts

FIXTURES = Path(__file__).parents[2] / "fixtures" / "normalization"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Normalization must stay offline")

    monkeypatch.setattr(socket, "socket", forbidden)


@pytest.fixture
def load_facts():
    def load(name="ytd.json"):
        body = (FIXTURES / name).read_bytes()
        snapshot = SourceSnapshot(
            id="fixture",
            provider=Provider.SEC,
            endpoint="fixtures/companyfacts.json",
            fetched_at=datetime(2026, 3, 1, tzinfo=UTC),
            sha256=hashlib.sha256(body).hexdigest(),
            byte_count=len(body),
            raw_path="fixtures/companyfacts.json",
            status=SnapshotStatus.SUCCESS,
        )
        parsed = parse_companyfacts(body, "fixture-company", snapshot)
        assert parsed.skipped == {}
        # These synthetic histories represent facts captured as each filing arrived.
        return tuple(
            fact.model_copy(
                update={
                    "provenance": fact.provenance.model_copy(
                        update={"snapshot_id": fact.accession, "retrieved_at": fact.filed_at}
                    )
                }
            )
            for fact in parsed.facts
        )

    return load
