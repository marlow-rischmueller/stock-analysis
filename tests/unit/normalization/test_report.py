import csv
import gzip
import json
import os
import shutil
from datetime import UTC, date, datetime

import pytest

from research.normalization.report import main, write_report

from .conftest import FIXTURES

CAPTURED = datetime(2025, 12, 31, tzinfo=UTC).timestamp()


@pytest.mark.parametrize("suffix", [".md", ".csv"])
@pytest.mark.parametrize("compressed", [False, True])
def test_offline_report_and_no_overwrite(tmp_path, suffix, compressed):
    root = tmp_path / "companies"
    company = root / "SYNTH"
    company.mkdir(parents=True)
    body = (FIXTURES / "ytd.json").read_bytes()
    path = company / ("companyfacts.json.gz" if compressed else "companyfacts.json")
    path.write_bytes(gzip.compress(body) if compressed else body)
    os.utime(path, (CAPTURED, CAPTURED))
    original = path.read_bytes()
    out = tmp_path / ("coverage" + suffix)
    write_report(root, date(2025, 12, 31), out, sic={"SYNTH": 6020})
    text = out.read_text(encoding="utf-8")
    assert "not_applicable" in text
    assert "SalesRevenueNet" in text
    assert "RevenueFromContractWithCustomerExcludingAssessedTax" in text
    assert "2023" in text and "2024" in text
    if suffix == ".csv":
        with out.open(encoding="utf-8", newline="") as stream:
            rows = list(csv.DictReader(stream))
        revenue = next(r for r in rows if r["metric"] == "revenue")
        assert revenue["fy_count"] == "2"
        assert revenue["tag_changes"] == "1"
    with pytest.raises(FileExistsError):
        write_report(root, date(2025, 12, 31), out)
    assert out.read_text(encoding="utf-8") == text
    assert path.read_bytes() == original


def test_report_cli_uses_sic_and_reports_empty_input(tmp_path):
    root = tmp_path / "companies"
    company = root / "SYNTH"
    company.mkdir(parents=True)
    source = company / "companyfacts.json"
    shutil.copyfile(FIXTURES / "ytd.json", source)
    os.utime(source, (CAPTURED, CAPTURED))
    sic = tmp_path / "sic.json"
    sic.write_text(json.dumps({"SYNTH": 6331}), encoding="utf-8")
    out = tmp_path / "report.md"
    assert (
        main(
            [
                "--companyfacts",
                str(root),
                "--sic",
                str(sic),
                "--as-of",
                "2025-12-31",
                "--out",
                str(out),
            ]
        )
        == 0
    )
    assert "not_applicable" in out.read_text(encoding="utf-8")
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(ValueError):
        write_report(empty, date(2025, 12, 31), tmp_path / "empty.md")
