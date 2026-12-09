import json
import socket
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from research.domain import FinancialFact, Provenance
from research.normalization import normalize
from research.normalization.models import MetricResult, NormalizedValue, Period

FIXTURES = Path(__file__).parents[2] / "fixtures" / "quality"
AS_OF = datetime(2025, 3, 1, tzinfo=UTC)


@pytest.fixture(params=[b"\n", b"\r\n"], ids=["lf", "crlf"])
def fixture_directory(tmp_path, request):
    target = tmp_path / "quality-fixtures"
    target.mkdir()
    for source in sorted(FIXTURES.iterdir()):
        assert source.suffix in {".json", ".md"}
        content = request.param.join(source.read_bytes().splitlines()) + request.param
        copy = target / source.name
        copy.write_bytes(content)
        assert copy.read_bytes() == content
        if request.param == b"\r\n":
            assert b"\r\n" in content
        else:
            assert b"\r" not in content
    return target


@pytest.fixture
def cases(fixture_directory):
    return json.loads((fixture_directory / "cases.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Quality must stay offline")

    monkeypatch.setattr(socket, "socket", forbidden)


def value(metric, amount, *, year=2024, kind="FY", quarter=None, **changes):
    end = (
        date(year, 12, 31)
        if quarter is None
        else (date(year, 3, 31), date(year, 6, 30), date(year, 9, 30), date(year, 12, 31))[
            quarter - 1
        ]
    )
    start = None if kind == "instant" else date(year, 1, 1)
    if quarter:
        start = date(year, (quarter - 1) * 3 + 1, 1)
    unit = "shares" if metric == "shares_outstanding" else "USD"
    fact = FinancialFact(
        company_id="test",
        taxonomy="us-gaap",
        concept=metric,
        value=amount,
        unit=unit,
        currency=None if unit == "shares" else "USD",
        period_start=start,
        period_end=end,
        fiscal_year=year,
        fiscal_period="FY",
        form="10-K",
        accession="0000000001-25-000001",
        filed_at=AS_OF,
        provenance=Provenance(
            snapshot_id="fixture", provider="sec", original_field=metric, retrieved_at=AS_OF
        ),
    )
    data = dict(
        metric=metric,
        value=amount,
        unit=unit,
        status="reported",
        method="reported",
        period=Period(kind=kind, start=start, end=end, fiscal_year=year, quarter=quarter),
        inputs=(fact,),
        selected_tags=(f"us-gaap:{metric}",),
    )
    data.update(changes)
    return NormalizedValue(**data)


def result(*values, as_of=AS_OF):
    base = normalize((), as_of)
    metrics = []
    for metric in dict.fromkeys(v.metric for v in values):
        group = tuple(v for v in values if v.metric == metric)
        missing = NormalizedValue(
            metric=metric,
            period=Period(kind="TTM"),
            unit=group[0].unit,
            status="not_reported",
            reason="not_reported",
        )
        metrics.append(
            MetricResult(metric=metric, status=group[-1].status, values=group, ttm=missing)
        )
    return base.model_copy(update={"company_id": "test", "metrics": tuple(metrics)})
