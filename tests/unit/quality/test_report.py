import gzip
import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from research.quality.report import main


@pytest.mark.parametrize("compressed", [False, True])
@pytest.mark.parametrize("line_ending", [b"\n", b"\r\n"], ids=["lf", "crlf"])
def test_cli_readonly_new_file_and_sic(tmp_path, compressed, line_ending):
    folder = tmp_path / "companies" / "BANK"
    folder.mkdir(parents=True)
    body = (Path(__file__).parents[2] / "fixtures/normalization/ytd.json").read_bytes()
    body = line_ending.join(body.splitlines()) + line_ending
    source = folder / ("companyfacts.json.gz" if compressed else "companyfacts.json")
    source.write_bytes(gzip.compress(body) if compressed else body)
    captured = datetime(2025, 3, 1, tzinfo=UTC).timestamp()
    os.utime(source, (captured, captured))
    original = source.read_bytes()
    sic = tmp_path / "sic.json"
    sic.write_bytes(line_ending.join(json.dumps({"BANK": 6020}, indent=2).encode().splitlines()))
    out = tmp_path / "quality.md"
    args = [
        "--companyfacts",
        str(folder.parent),
        "--sic",
        str(sic),
        "--as-of",
        "2025-03-01",
        "--out",
        str(out),
    ]
    assert main(args) == 0
    rendered = out.read_text(encoding="utf-8")
    for term in (
        "BANK",
        "unvalidiert",
        "Abdeckung",
        "Vollständigkeit",
        "Bewertungssperre",
        "sector_model",
        "nicht bewertbar",
        "Herkunft",
        "Formel",
    ):
        assert term in rendered
    assert main(args) == 2
    assert out.read_text(encoding="utf-8") == rendered
    assert source.read_bytes() == original


def test_cli_empty_and_invalid_sic(tmp_path):
    folder = tmp_path / "empty"
    folder.mkdir()
    out = tmp_path / "new.md"
    args = ["--companyfacts", str(folder), "--as-of", "2025-03-01", "--out", str(out)]
    assert main(args) == 2
    assert not out.exists()
    sic = tmp_path / "sic.json"
    sic.write_text('{"BANK": true}')
    assert main([*args, "--sic", str(sic)]) == 2
