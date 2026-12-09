"""M2.18a fix-1: error paths never carry the rejected input (synthetic secrets only)."""

import traceback
from datetime import UTC, date, datetime

import pytest

from research.ir import IrInputError, IrRegistry, IrRegistryError, IrSource, normalize_ir_url
from research.storage import WriterService

from .conftest import seed_companies

SECRET = "Sup3rS3cretValue"
AT = datetime(2026, 1, 5, 9, 30, tzinfo=UTC)


def data(**changes):
    return (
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


def assert_no_leak(error: BaseException) -> None:
    assert error.__cause__ is None
    assert error.__context__ is None
    texts = (
        str(error),
        repr(error),
        repr(error.args),
        "".join(traceback.format_exception(error)),
    )
    for text in texts:
        assert SECRET not in text


@pytest.mark.parametrize(
    "url",
    [
        f"https://investor.example.com:{SECRET}/rss",
        f"https://investor.example.com:{SECRET}",
        f"https://[{SECRET}/rss",
        f"https://investor.example.com/rss?token={SECRET}",
        f"https://investor.example.com/rss;jsessionid={SECRET}",
        f"https://{SECRET}@investor.example.com/rss",
    ],
)
def test_normalize_ir_url_errors_do_not_leak(url):
    with pytest.raises(ValueError) as caught:
        normalize_ir_url(url)
    assert_no_leak(caught.value)


@pytest.mark.parametrize(
    "changes",
    [
        {"url": f"https://investor.example.com:{SECRET}/rss"},
        {"url": f"https://investor.example.com/rss?client_secret={SECRET}"},
        {"url": f"https://investor.example.com/rss#access_token={SECRET}"},
        {"note": SECRET, "status": "verified"},  # verification incomplete
        {"note": SECRET, "valid_to": date(2024, 1, 1)},
        {SECRET: "extra field"},
    ],
)
def test_from_input_raises_generic_error_without_input(changes):
    with pytest.raises(IrInputError) as caught:
        IrSource.from_input(data(**changes))
    assert_no_leak(caught.value)
    assert isinstance(caught.value, ValueError)


def test_from_input_names_only_known_fields():
    with pytest.raises(IrInputError) as caught:
        IrSource.from_input(data(url=f"https://investor.example.com/rss?token={SECRET}"))
    assert "url" in str(caught.value)


def test_from_input_accepts_valid_data():
    assert IrSource.from_input(data()) == IrSource.model_validate(data())


def test_registry_status_change_error_does_not_leak(tmp_path):
    with WriterService(tmp_path / "db.duckdb") as writer:
        seed_companies(writer)
        registry = IrRegistry(writer)
        source = IrSource.from_input(data())
        registry.add(source)
        with pytest.raises(IrRegistryError) as caught:
            registry.update_status(
                source.company_id,
                source.url,
                "verified",
                at=datetime(2026, 1, 6, tzinfo=UTC),
                note=SECRET,
                valid_to=date(2024, 1, 1),
            )
        assert_no_leak(caught.value)
        with pytest.raises(ValueError) as invalid_url:
            registry.update_status(
                source.company_id,
                f"https://investor.example.com:{SECRET}/rss",
                "broken",
                at=datetime(2026, 1, 6, tzinfo=UTC),
            )
        assert_no_leak(invalid_url.value)
