"""M2.9 IR-Registry: Vertrag und URL-Validierung (Handerwartungen, synthetisch)."""

from datetime import UTC, date, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from research.ir import IR_REGISTRY_VERSION, IrSource, normalize_ir_url

AT = datetime(2026, 1, 5, 9, 30, tzinfo=UTC)


def make(**changes):
    return IrSource.model_validate(
        dict(
            company_id="company-1",
            url="https://investor.example.com/rss",
            kind="rss",
            status="unverified",
            origin="manual",
            valid_from=date(2025, 1, 1),
            recorded_at=AT,
        )
        | changes
    )


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://Investor.Example.COM", "https://investor.example.com/"),
        ("HTTPS://investor.example.com:443/News/", "https://investor.example.com/News/"),
        ("https://investor.example.com/rss#top", "https://investor.example.com/rss"),
        ("https://investor.example.com.:8443/a?b=1", "https://investor.example.com:8443/a?b=1"),
        ("  https://investor.example.com/feed.xml  ", "https://investor.example.com/feed.xml"),
    ],
)
def test_url_normalization(raw, expected):
    assert normalize_ir_url(raw) == expected
    assert make(url=raw).url == expected


@pytest.mark.parametrize(
    "raw",
    [
        "http://investor.example.com/",
        "ftp://investor.example.com/",
        "investor.example.com/rss",
        "https:///rss",
        "https://user:pw@investor.example.com/",
        "https://user@investor.example.com/",
        "https://investor.example.com/feed?token=abc",
        "https://investor.example.com/feed?api_key=abc",
        "https://investor.example.com/feed?X-Amz-Signature=abc",
        "https://investor.example.com/feed?a=1&Password=x",
        "https://inv estor.example.com/",
        "",
    ],
)
def test_invalid_urls_rejected(raw):
    with pytest.raises(ValueError):
        normalize_ir_url(raw)
    with pytest.raises(ValidationError):
        make(url=raw)


def test_contract_defaults_version_and_frozen():
    source = make()
    assert source.version == IR_REGISTRY_VERSION == "1.1"
    assert source.verified_at is None and source.verified_by is None
    with pytest.raises(ValidationError):
        source.status = "verified"  # type: ignore[misc]
    with pytest.raises(ValidationError):
        make(extra_field=1)
    assert IrSource.model_validate_json(source.model_dump_json()) == source


def test_verified_requires_time_note_and_manual():
    with pytest.raises(ValidationError):
        make(status="verified", verified_at=AT, verified_by="manual")
    with pytest.raises(ValidationError):
        make(status="verified", verified_at=AT, verified_by="manual", note="   ")
    with pytest.raises(ValidationError):
        make(status="verified", verified_by="manual", note="geprüft")
    with pytest.raises(ValidationError):
        make(status="verified", verified_at=AT, verified_by="crawler", note="geprüft")
    ok = make(
        status="verified",
        verified_at=datetime(2026, 1, 5, 10, 30, tzinfo=timezone(timedelta(hours=1))),
        verified_by="manual",
        note="IR-Seite manuell geöffnet",
    )
    assert ok.verified_at == AT


def test_origin_reference_and_interval_rules():
    with pytest.raises(ValidationError):
        make(origin="sec_filing")  # Verweis fehlt
    assert make(origin="sec_filing", origin_reference="0000000001-25-000001").origin_reference
    with pytest.raises(ValidationError):
        make(valid_to=date(2025, 1, 1))
    with pytest.raises(ValidationError):
        make(recorded_at=datetime(2026, 1, 5, 9, 30))
    with pytest.raises(ValidationError):
        make(kind="html_scraper")
    with pytest.raises(ValidationError):
        make(status="unknown")
