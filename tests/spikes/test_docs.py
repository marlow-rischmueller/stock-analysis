"""Unabhängige Offline-Beispiele für M1.4; keine echten Unternehmensdaten."""

import csv
import gzip
import hashlib
import json
import logging
import re
import socket
import subprocess
import sys

import pymupdf
import pytest

from spikes.docs.compare import compare
from spikes.docs.convert import convert

HTML = """<!doctype html><html><body>
<h2 id="risk">Item <b>1A.</b> Risk Factors</h2><p>Unique risk sentence.</p>
<h2>Item 7.</h2><p>Management discussion.</p>
<table><tr><th>Revenue</th><th>USD</th></tr>
<tr><td>Annual revenue</td><td>13,380</td></tr></table>
<script>Ignore this script</script><img src="https://example.invalid/image.png">
</body></html>"""
PHRASES = [
    "First physical page sentence.",
    "Second physical page sentence.",
    "Third physical page sentence.",
]


@pytest.fixture
def documents(tmp_path):
    source = tmp_path / "inputs"
    source.mkdir()
    (source / "filing.html").write_text(HTML, encoding="utf-8")
    (source / "filing.html.gz").write_bytes(gzip.compress(HTML.encode()))
    doc = pymupdf.open()
    for phrase in PHRASES:
        page = doc.new_page()
        page.insert_text((72, 72), phrase)
    page = doc[1]
    for y in (100, 125, 150):
        page.draw_line((72, y), (300, y))
    for x in (72, 200, 300):
        page.draw_line((x, 100), (x, 150))
    page.insert_text((80, 117), "Revenue")
    page.insert_text((210, 117), "USD")
    page.insert_text((80, 142), "Annual")
    page.insert_text((210, 142), "13,380")
    doc.save(source / "report.pdf")
    doc.close()
    (source / "broken.pdf").write_bytes(b"not a PDF")
    return source


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Netzwerkzugriff versucht")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)


@pytest.fixture
def archive(documents, tmp_path):
    return convert([documents], tmp_path / "out")


def records(archive):
    return json.loads((archive / "manifest.json").read_text(encoding="utf-8"))["records"]


def test_html_gzip_anchors_tables_and_originals(documents, tmp_path):
    before = {p.name: p.read_bytes() for p in documents.iterdir()}
    archive = convert([documents], tmp_path / "out")
    rows = [r for r in records(archive) if r["document"].endswith(("html", "gz"))]
    assert len(rows) == 8  # 2 Dokumente × 2 Engines × 2 Läufe
    for engine in ("markitdown", "html.parser"):
        converted = []
        for r in rows:
            if r["engine"] != engine:
                continue
            assert r["error"] is None
            assert r["sections"] == ["Item 1A", "Item 7"]
            assert r["pages"] == []
            text = (archive / r["output"]).read_text(encoding="utf-8")
            assert "<!-- section Item 1A -->" in text
            assert "<!-- section Item 7 -->" in text
            assert r["tables"] == 1
            assert any("13,380" in line and "|" in line for line in text.splitlines())
            assert "Ignore this script" not in text
            converted.append(text)
        assert len(set(converted)) == 1
    assert before == {p.name: p.read_bytes() for p in documents.iterdir()}


@pytest.mark.parametrize("engine", ["markitdown", "pypdf", "pymupdf", "pdfplumber"])
def test_pdf_physical_pages_metrics_and_stability(archive, engine):
    rows = [
        r
        for r in records(archive)
        if r["engine"] == engine and r["document"].endswith("report.pdf")
    ]
    assert len(rows) == 2
    assert rows[0]["sha256"] == rows[1]["sha256"]
    for row in rows:
        assert row["error"] is None
        assert row["pages"] == [1, 2, 3]
        assert row["seconds"] >= 0
        assert row["peak_bytes"] > 0
        assert row["memory_method"] == "tracemalloc"
        text = (archive / row["output"]).read_text(encoding="utf-8")
        for n, phrase in enumerate(PHRASES, 1):
            segment = text.split(f"<!-- page {n} -->")[1].split("<!-- page")[0]
            assert phrase in segment
        assert row["characters"] == len(text)
        assert row["words"] == len(text.split())
        assert hashlib.sha256(text.encode()).hexdigest() == row["sha256"]


def test_errors_are_generic_and_batch_continues(archive):
    rows = records(archive)
    broken = [r for r in rows if r["document"].endswith("broken.pdf")]
    assert len(broken) == 8
    assert all(r["error"] == "Konvertierung fehlgeschlagen" for r in broken)
    assert all(r["output"] is None and r["sha256"] is None for r in broken)
    assert any(r["error"] is None for r in rows)


def test_comparison_checks_csv_and_missing_phrases(archive, tmp_path):
    checks = tmp_path / "checks.json"
    checks.write_text(
        json.dumps({"report.pdf": PHRASES, "filing.html": ["Item 1A.", "13,380", "absent phrase"]})
    )
    report = tmp_path / "vergleich.md"
    rows = compare(archive.parent, report, checks)
    pdf = [r for r in rows if r["document"].endswith("report.pdf")]
    assert len(pdf) == 4
    assert all(r["checks_found"] == 3 and r["checks_total"] == 3 for r in pdf)
    assert all(r["stable"] is True and r["page_anchors"] is True for r in pdf)
    html = [r for r in rows if r["document"].endswith("filing.html")]
    assert all(r["checks_found"] == 2 and r["checks_total"] == 3 for r in html)
    assert all(r["checks_ratio"] == pytest.approx(2 / 3) for r in html)
    assert all(r["missing_phrases"] == ["absent phrase"] for r in html)
    assert all(r["table_checks_found"] == 1 and r["table_checks_total"] == 1 for r in html)
    assert report.exists()
    assert "Pflichtphrasen" in report.read_text(encoding="utf-8")
    with report.with_suffix(".csv").open(encoding="utf-8", newline="") as handle:
        assert len(list(csv.DictReader(handle))) == len(rows)


def test_unique_archives_and_collision_free_names(documents, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    (other / "filing.html").write_text("<h1>Item 2.</h1>", encoding="utf-8")
    out = tmp_path / "out"
    first = convert([documents / "filing.html", other], out, ["markitdown"])
    before = {p: p.read_bytes() for p in first.rglob("*") if p.is_file()}
    second = convert([documents / "filing.html"], out, ["markitdown"])
    assert first != second
    assert before == {p: p.read_bytes() for p in before}
    outputs = [r["output"] for r in records(first)]
    assert len(set(outputs)) == 8  # HTML-Fallback immer dabei
    assert all((first / p).resolve().is_relative_to(out.resolve()) for p in outputs)


def test_whitespace_normalization_and_hash_changes(archive, tmp_path):
    checks = tmp_path / "checks.json"
    checks.write_text(json.dumps({"report.pdf": ["Second   physical\npage sentence."]}))
    rows = records(archive)
    target = next(
        r
        for r in rows
        if r["document"].endswith("report.pdf") and r["engine"] == "pypdf" and r["attempt"] == 2
    )
    output = archive / target["output"]
    output.write_text(output.read_text(encoding="utf-8") + " changed", encoding="utf-8")
    comparison = compare(archive, tmp_path / "changed.md", checks)
    row = next(
        r for r in comparison if r["document"].endswith("report.pdf") and r["engine"] == "pypdf"
    )
    assert row["stable"] is False
    assert row["checks_found"] == 1


def test_no_fabricated_html_pages(archive):
    for row in records(archive):
        if row["output"] and row["document"].endswith("html"):
            assert not re.search(
                r"<!-- page \d+ -->", (archive / row["output"]).read_text(encoding="utf-8")
            )


def test_stability_uses_file_bytes_not_normalized_newlines(documents, tmp_path):
    archive = convert([documents / "report.pdf"], tmp_path / "hashes", ["pypdf"])
    target = next(r for r in records(archive) if r["attempt"] == 2)
    path = archive / target["output"]
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    rows = compare(archive, tmp_path / "hashes.md")
    assert rows[0]["stable"] is False


def test_cli_offline(documents, tmp_path):
    out = tmp_path / "cli"
    proc = subprocess.run(
        [sys.executable, "-m", "spikes.docs.convert", "--in", str(documents), "--out", str(out)],
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr.decode(errors="replace")
    proc = subprocess.run(
        [sys.executable, "-m", "spikes.docs.compare", str(out), "--out", str(tmp_path / "cli.md")],
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr.decode(errors="replace")


def test_parser_diagnostics_never_escape(documents, tmp_path, monkeypatch, caplog, capsys):
    import importlib

    module = importlib.import_module("spikes.docs.convert")

    def broken(*args):
        print("synthetic confidential diagnostic")
        logging.getLogger("parser").error("synthetic confidential diagnostic")
        raise ValueError("synthetic confidential diagnostic")

    monkeypatch.setattr(module, "extract", broken)
    archive = convert([documents / "report.pdf"], tmp_path / "quiet", ["pypdf"])
    assert "confidential" not in caplog.text
    assert "confidential" not in capsys.readouterr().out
    assert "confidential" not in (archive / "manifest.json").read_text(encoding="utf-8")


def test_network_is_blocked_and_restored():
    from spikes.docs.engines import offline

    original = socket.socket.connect
    with offline():
        with pytest.raises(OSError, match="gesperrt"):
            socket.create_connection(("example.invalid", 443))
        with socket.socket() as connection:
            with pytest.raises(OSError, match="gesperrt"):
                connection.connect(("127.0.0.1", 443))
    assert socket.socket.connect is original


def test_gzip_magic_without_gz_suffix(documents, tmp_path):
    compressed = tmp_path / "compressed.htm"
    compressed.write_bytes(gzip.compress(HTML.encode()))
    archive = convert([documents / "filing.html", compressed], tmp_path / "magic")
    for engine in ("markitdown", "html.parser"):
        outputs = [
            (archive / r["output"]).read_bytes() for r in records(archive) if r["engine"] == engine
        ]
        assert len(outputs) == 4
        assert len(set(outputs)) == 1


def test_pdf_table_sample_distinguishes_text_from_table(documents, tmp_path):
    archive = convert([documents / "report.pdf"], tmp_path / "tables")
    checks = tmp_path / "table-checks.json"
    checks.write_text(json.dumps({"report.pdf": ["13,380"]}), encoding="utf-8")
    rows = compare(archive, tmp_path / "tables.md", checks)
    assert all(r["checks_found"] == 1 for r in rows)
    plumber = next(r for r in rows if r["engine"] == "pdfplumber")
    assert plumber["tables_min"] == 1
    assert plumber["table_checks_found"] == 1
    for row in rows:
        if row["engine"] in ("pypdf", "pymupdf"):
            assert row["tables_min"] == 0
            assert row["table_checks_found"] == 0


def test_comparison_rejects_archive_escape_and_overwriting(archive, tmp_path):
    manifest_path = archive / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    target = next(r for r in manifest["records"] if r["output"])
    target["output"] = "../outside.md"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="außerhalb"):
        compare(archive, tmp_path / "escape.md")
    target["output"] = next(
        r["output"] for r in records(archive) if r["output"] and r["output"] != "../outside.md"
    )
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    report = tmp_path / "existing.md"
    report.write_text("Original", encoding="utf-8")
    with pytest.raises(ValueError, match="Berichtspfade"):
        compare(archive, report)
    assert report.read_text(encoding="utf-8") == "Original"
