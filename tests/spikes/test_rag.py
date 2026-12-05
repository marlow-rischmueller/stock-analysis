"""M1.6: synthetische, unabhängig berechnete Offline-Erwartungen."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from spikes.ollama.run import Response
from spikes.rag.chunk import chunk_archive, split_markdown
from spikes.rag.common import Anchor, Chunk, Question, safe_path
from spikes.rag.eval import dense, evaluate, metrics, rrf
from spikes.rag.index import BM25, build_index, tokenize

MD = (
    "<!-- page 1 -->\nalpha beta gamma delta epsilon zeta\n"
    "<!-- page 2 -->\neta theta\n<!-- page 3 -->\n"
    "<!-- section Risiko -->\niota kappa lambda\n"
)


def dump(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


@pytest.fixture
def archive(tmp_path):
    source = tmp_path / "run-fixture"
    source.mkdir()
    raw = MD.encode()
    (source / "one.md").write_bytes(raw)
    dump(
        source / "manifest.json",
        {
            "records": [
                {
                    "document": "synthetisch.pdf",
                    "source_sha256": "a" * 64,
                    "engine": "pypdf",
                    "attempt": 1,
                    "output": "one.md",
                    "sha256": hashlib.sha256(raw).hexdigest(),
                    "error": None,
                }
            ]
        },
    )
    return source


def test_chunk_hand_calculated():
    # Seite 1: [0,4), [3,6); Seite 2: [6,8); Seite 3: [8,11).
    chunks = split_markdown(MD, "a" * 64, "doc", size=4, overlap=1)
    assert [c.text for c in chunks] == [
        "alpha beta gamma delta",
        "delta epsilon zeta",
        "eta theta",
        "iota kappa lambda",
    ]
    assert [c.page for c in chunks] == [1, 1, 2, 3]
    assert [c.section for c in chunks] == [None, None, None, "Risiko"]
    assert [(c.word_start, c.word_end) for c in chunks] == [(0, 4), (3, 6), (6, 8), (8, 11)]
    assert all(MD[c.char_start : c.char_end] == c.text for c in chunks)
    assert len({c.id for c in chunks}) == 4
    assert chunks == split_markdown(MD, "a" * 64, "doc", size=4, overlap=1)
    assert split_markdown("ohne Marker", "b" * 64, "x")[0].page is None


def test_paragraph_and_section_boundaries():
    chunks = split_markdown("eins zwei\n\ndrei vier fünf sechs", "a" * 64, "x", size=4, overlap=0)
    assert [c.text for c in chunks] == ["eins zwei", "drei vier fünf sechs"]
    chunks = split_markdown("vorher\n<!-- section X -->\nnachher", "a" * 64, "x")
    assert [c.section for c in chunks] == [None, "X"]


def test_section_continues_across_page_marker():
    chunks = split_markdown(
        "<!-- section Risiko -->\n<!-- page 1 -->\nAnfang\n<!-- page 2 -->\nFortsetzung",
        "a" * 64,
        "doc",
    )
    assert [(c.page, c.section) for c in chunks] == [(1, "Risiko"), (2, "Risiko")]


def test_offline_cli_pipeline(archive, tmp_path, monkeypatch):
    import sys

    from spikes.rag import chunk, eval, index

    chunks, idx, ev = [tmp_path / name for name in ("chunks", "index", "eval")]
    questions = dump(
        tmp_path / "questions.json",
        {
            "version": 1,
            "questions": [
                {
                    "id": "synthetisch",
                    "frage": "alpha",
                    "fehlt": False,
                    "relevante_anker": [{"document": "synthetisch.pdf", "page": 1}],
                }
            ],
        },
    )
    thresholds = dump(tmp_path / "thresholds.json", {"bm25": 0.1, "dense": 0.1, "hybrid": 0.01})
    calls = [
        (chunk.main, ["--archive", str(archive), "--engine", "pdf=pypdf", "--out", str(chunks)]),
        (index.main, ["--chunks", str(chunks / "chunks.json"), "--out", str(idx)]),
        (
            eval.main,
            [
                "--index",
                str(idx),
                "--questions",
                str(questions),
                "--thresholds",
                str(thresholds),
                "--out",
                str(ev),
            ],
        ),
    ]
    for main, args in calls:
        monkeypatch.setattr(sys, "argv", ["rag", *args])
        main()
    assert json.loads((ev / "manifest.json").read_bytes())["rows"][0]["mrr"] == 1
    assert "Query-Latenz" in (ev / "report.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("size,overlap", [(0, 0), (3, 3), (3, -1)])
def test_invalid_chunk_options(size, overlap):
    with pytest.raises(ValueError):
        split_markdown(MD, "a" * 64, "d", size=size, overlap=overlap)


def test_archive_and_metadata(archive, tmp_path):
    meta = dump(
        tmp_path / "meta.json",
        {"synthetisch.pdf": {"firma": "Beispiel", "dokumenttyp": "10-K", "datum": "2025-01-01"}},
    )
    before = (archive / "manifest.json").read_bytes()
    out = tmp_path / "chunks"
    result = chunk_archive(archive, out, {"pdf": "pypdf"}, meta=meta, size=4, overlap=1)
    assert len(result.chunks) == 4
    assert result.chunks[0].firma == "Beispiel"
    assert result.chunking_version
    assert (archive / "manifest.json").read_bytes() == before
    with pytest.raises((ValueError, FileExistsError)):
        chunk_archive(archive, out, {"pdf": "pypdf"})


def test_archive_rejects_escape_and_hash_mismatch(archive, tmp_path):
    manifest = json.loads((archive / "manifest.json").read_bytes())
    manifest["records"][0]["output"] = "../outside.md"
    dump(archive / "manifest.json", manifest)
    with pytest.raises(ValueError):
        chunk_archive(archive, tmp_path / "out", {"pdf": "pypdf"})
    manifest["records"][0]["output"] = "one.md"
    dump(archive / "manifest.json", manifest)
    (archive / "one.md").write_text("verändert")
    with pytest.raises(ValueError):
        chunk_archive(archive, tmp_path / "other", {"pdf": "pypdf"})


def test_safe_paths(tmp_path, monkeypatch):
    with pytest.raises(ValueError):
        safe_path(tmp_path, "../escape")
    with pytest.raises(ValueError):
        safe_path(tmp_path, str(tmp_path / "absolute"))
    link = tmp_path / "link"
    # Ohne Windows-Symlinkprivileg: die Erkennung am konkreten Pfad simulieren.
    monkeypatch.setattr(Path, "is_symlink", lambda p: p == link)
    with pytest.raises(ValueError):
        safe_path(link, "x")


def test_bm25_hand_scores_and_numbers():
    # N=3, df(alpha)=2, IDF=ln(1+1.5/2.5)=0.4700036292;
    # avgdl=2. D0: tf=2, dl=3 -> Faktor 4.4/3.65; D1: Faktor=1.
    bm = BM25(["alpha alpha beta", "alpha gamma", "delta"])
    assert bm.scores("alpha") == pytest.approx([0.5665797174, 0.4700036292, 0], abs=1e-6)
    assert tokenize("UMSATZ 1.234,56 12.5 7,2") == ["umsatz", "1.234,56", "12.5", "7,2"]
    assert BM25(["", "alpha"]).scores("unbekannt") == [0, 0]


def test_rrf_and_dense_hand_examples():
    scores = rrf([["a", "b"], ["b", "c"]], k=60)
    assert scores == pytest.approx({"a": 1 / 61, "b": 1 / 62 + 1 / 61, "c": 1 / 62})
    assert dense(np.array([[1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]), [1.0, 0.0]) == pytest.approx(
        [1, 2**-0.5, 0]
    )


def test_metrics_hand_example():
    values = metrics(["x", "a", "b"], {"a", "b", "c", "d"})
    assert values == {"recall@3": 0.5, "recall@5": 0.5, "recall@10": 0.5, "mrr": 0.5}


class FakeEmbed:
    def __init__(self):
        self.calls = []

    def __call__(self, base, endpoint, payload, timeout):
        self.calls.append((endpoint, payload))
        assert endpoint in {"/api/version", "/api/tags", "/api/embed"}
        if endpoint == "/api/version":
            value = {"version": "fixture"}
        elif endpoint == "/api/tags":
            value = {"models": [{"name": m, "digest": m + "-digest"} for m in ["bad", "good"]]}
        elif payload["model"] == "bad":
            return Response(200, b'{"partial":', read_error=True)
        else:
            vectors = {
                "alpha": [1, 0],
                "beta": [0, 1],
                "gamma": [-1, 0],
                "Frage": [0, 1],
                "fehlt": [0, 0],
            }
            value = {"embeddings": [vectors[s] for s in payload["input"]]}
        return Response(200, json.dumps(value).encode())


@pytest.fixture
def corpus(tmp_path):
    from spikes.rag.common import Corpus

    chunks = [
        Chunk(
            id=str(i),
            document="doc",
            document_hash="a" * 64,
            text=t,
            page=i + 1,
            char_start=0,
            char_end=len(t),
            word_start=i,
            word_end=i + 1,
        )
        for i, t in enumerate(["alpha", "beta", "gamma"])
    ]
    value = Corpus(chunks=chunks, size=600, overlap=80)
    path = tmp_path / "corpus.json"
    path.write_text(value.model_dump_json(), encoding="utf-8")
    return path


def test_index_eval_end_to_end_and_model_isolation(corpus, tmp_path):
    fake = FakeEmbed()
    index = tmp_path / "index"
    manifest = build_index(corpus, index, ["bad", "good"], "http://fixture", client=fake, batch=2)
    assert manifest["models"]["bad"]["error"]
    assert manifest["models"]["good"]["dimension"] == 2
    assert manifest["models"]["good"]["digest"] == "good-digest"
    assert sum(p["model"] == "bad" for e, p in fake.calls if e == "/api/embed") == 2
    for r in manifest["requests"]:
        if r["path"]:
            assert hashlib.sha256((index / r["path"]).read_bytes()).hexdigest() == r["sha256"]
    questions = dump(
        tmp_path / "questions.json",
        {
            "version": 1,
            "questions": [
                {
                    "id": "q",
                    "frage": "Frage",
                    "relevante_anker": [{"document": "doc", "page": 2}],
                    "fehlt": False,
                },
                {"id": "f", "frage": "fehlt", "relevante_anker": [], "fehlt": True},
            ],
        },
    )
    report = evaluate(
        index,
        questions,
        tmp_path / "eval",
        "http://fixture",
        client=fake,
        thresholds={"bm25": 0.1, "dense": 0.1, "hybrid": 0.1},
    )
    row = next(r for r in report if r["question"] == "q" and r["method"] == "dense:good")
    assert row["ranking"] == ["1", "0", "2"]
    assert row["recall@3"] == 1 and row["mrr"] == 1
    assert all(r["abstained"] for r in report if r["question"] == "f")
    assert (tmp_path / "eval/report.md").exists()
    assert (tmp_path / "eval/report.csv").exists()
    assert list((tmp_path / "eval/raw").glob("*.bin"))


def test_gold_phrase_and_validation():
    with pytest.raises(ValueError):
        Question(id="x", frage="?", fehlt=False, relevante_anker=[])
    with pytest.raises(ValueError):
        Anchor(document="x")


def question_file(tmp_path, *, filter_value=None):
    return dump(
        tmp_path / "questions.json",
        {
            "version": 1,
            "questions": [
                {
                    "id": "phrase",
                    "frage": "Frage",
                    "filter": filter_value or {},
                    "relevante_anker": [{"phrase": "beta"}],
                    "fehlt": False,
                }
            ],
        },
    )


def test_model_alias_latest_and_malformed_tags(corpus, tmp_path):
    fake = FakeEmbed()

    def alias(base, endpoint, payload, timeout):
        if endpoint == "/api/tags":
            return Response(200, b'{"models":[{"name":"good:latest","digest":"fixed"}]}')
        return fake(base, endpoint, payload, timeout)

    value = build_index(corpus, tmp_path / "idx", ["good"], "http://fixture", client=alias)
    assert value["models"]["good"]["error"] is None
    assert value["models"]["good"]["digest"] == "fixed"

    def broken_tags(base, endpoint, payload, timeout):
        if endpoint == "/api/tags":
            return Response(200, b'{"models":["invalid"]}')
        return fake(base, endpoint, payload, timeout)

    value = build_index(
        corpus, tmp_path / "bad-tags", ["good"], "http://fixture", client=broken_tags
    )
    assert value["models"]["good"]["error"]


def test_phrase_filter_and_query_failure(corpus, tmp_path):
    fake = FakeEmbed()
    index = tmp_path / "idx"
    build_index(corpus, index, ["good"], "http://fixture", client=fake)
    questions = question_file(tmp_path)
    rows = evaluate(
        index,
        questions,
        tmp_path / "ev",
        "http://fixture",
        client=fake,
        thresholds={"bm25": 0.1, "dense": 0.1, "hybrid": 0.01},
    )
    assert next(r for r in rows if r["method"] == "dense:good")["mrr"] == 1
    assert next(r for r in rows if r["method"] == "bm25")["embedding_seconds"] == 0

    def failed_query(base, endpoint, payload, timeout):
        if endpoint == "/api/embed":
            raise OSError("synthetischer Lesefehler")
        return fake(base, endpoint, payload, timeout)

    rows = evaluate(
        index,
        questions,
        tmp_path / "fail",
        "http://fixture",
        client=failed_query,
        thresholds={"bm25": 0.1, "dense": 0.1, "hybrid": 0.01},
    )
    assert [r["method"] for r in rows] == ["bm25"]
    assert json.loads((tmp_path / "fail/manifest.json").read_bytes())["errors"]["good:phrase"]

    questions = question_file(tmp_path, filter_value={"firma": "Andere"})
    rows = evaluate(
        index,
        questions,
        tmp_path / "filtered",
        "http://fixture",
        client=fake,
        thresholds={"bm25": 0.1, "dense": 0.1, "hybrid": 0.01},
    )
    assert all(r["abstained"] and r["ranking"] == [] and r["mrr"] == 0 for r in rows)


@pytest.mark.parametrize("bad", [[[1, 0]], [[1, 0], [1]], [[True, 0], [0, 1], [1, 0]]])
def test_malformed_embeddings_are_model_errors(corpus, tmp_path, bad):
    fake = FakeEmbed()

    def broken(base, endpoint, payload, timeout):
        if endpoint == "/api/embed" and payload["model"] == "bad":
            return Response(200, json.dumps({"embeddings": bad}).encode())
        return fake(base, endpoint, payload, timeout)

    value = build_index(corpus, tmp_path / "idx", ["bad", "good"], "http://fixture", client=broken)
    assert value["models"]["bad"]["error"]
    assert value["models"]["good"]["error"] is None


def test_digest_and_vector_integrity(corpus, tmp_path):
    fake = FakeEmbed()
    index = tmp_path / "idx"
    value = build_index(corpus, index, ["good"], "http://fixture", client=fake)
    (index / value["models"]["good"]["path"]).write_bytes(b"corrupt")
    rows = evaluate(
        index,
        question_file(tmp_path),
        tmp_path / "ev",
        "http://fixture",
        client=fake,
        thresholds={"bm25": 0.1, "dense": 0.1, "hybrid": 0.01},
    )
    assert [r["method"] for r in rows] == ["bm25"]


def test_forbidden_endpoint_and_env_are_never_read(tmp_path, monkeypatch):
    from spikes.rag.common import ArchiveClient, load

    api = ArchiveClient(tmp_path, "http://fixture", FakeEmbed())
    with pytest.raises(ValueError):
        api.fetch("/api/chat")
    monkeypatch.setattr(Path, "read_bytes", lambda p: pytest.fail("Verbotener Dateizugriff"))
    with pytest.raises(ValueError):
        load(tmp_path / ".env")
