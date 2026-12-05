"""Okapi BM25 und sequenzielle Ollama-Embeddings mit Roharchiv."""

import argparse
import math
import re
import time
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from spikes.ollama.run import Client, http, write_json
from spikes.rag.common import ArchiveClient, Corpus, load, new_out, safe_path, sha

Vector = NDArray[np.float64]


def tokenize(text: str) -> list[str]:
    return re.findall(r"\d+(?:[.,]\d+)*|[^\W\d_]+", text.lower(), re.UNICODE)


class BM25:
    def __init__(self, documents: Sequence[str], k1: float = 1.2, b: float = 0.75):
        if not math.isfinite(k1) or k1 <= 0 or not math.isfinite(b) or not 0 <= b <= 1:
            raise ValueError("BM25-Parameter ungültig")
        self.k1, self.b = k1, b
        self.terms = [Counter(tokenize(d)) for d in documents]
        self.lengths = [sum(t.values()) for t in self.terms]
        self.avg = sum(self.lengths) / len(documents) if documents else 0
        self.df: Counter[str] = Counter()
        for terms in self.terms:
            self.df.update(terms.keys())

    def scores(self, query: str) -> list[float]:
        result = []
        for terms, length in zip(self.terms, self.lengths, strict=True):
            score = 0.0
            for term in set(tokenize(query)):
                tf = terms[term]
                if tf:
                    idf = math.log(
                        1 + (len(self.terms) - self.df[term] + 0.5) / (self.df[term] + 0.5)
                    )
                    score += (
                        idf
                        * tf
                        * (self.k1 + 1)
                        / (tf + self.k1 * (1 - self.b + self.b * length / self.avg))
                    )
            result.append(score)
        return result


def vectors(value: Any, count: int, dimension: int | None = None) -> Vector:
    items = value.get("embeddings") if isinstance(value, dict) else None
    if not isinstance(items, list) or len(items) != count or not items:
        raise ValueError("Embedding-Anzahl ungültig")
    if any(
        not isinstance(row, list) or not row or any(type(n) not in (int, float) for n in row)
        for row in items
    ):
        raise ValueError("Embedding-Werte ungültig")
    array: Vector = np.asarray(items, dtype=np.float64)
    if (
        array.ndim != 2
        or not np.isfinite(array).all()
        or (dimension is not None and array.shape[1] != dimension)
    ):
        raise ValueError("Embedding-Dimension/Werte ungültig")
    return array


def tags(api: ArchiveClient) -> dict[str, str]:
    version = api.fetch("/api/version")
    if not isinstance(version.get("version"), str):
        raise ValueError("Version fehlt")
    value = api.fetch("/api/tags")
    if not isinstance(value.get("models"), list):
        raise ValueError("Modellliste fehlt")
    result = {}
    for model in value["models"]:
        if not isinstance(model, dict):
            raise ValueError("Ungültiger Modelleintrag")
        name, digest = model.get("name", model.get("model")), model.get("digest")
        if isinstance(name, str) and isinstance(digest, str) and digest:
            result[name] = digest
            if name.endswith(":latest"):
                result.setdefault(name.removesuffix(":latest"), digest)
    return result


def build_index(
    corpus_path: Path,
    out: Path,
    models: Sequence[str],
    base_url: str,
    *,
    client: Client = http,
    batch: int = 16,
    k1: float = 1.2,
    b: float = 0.75,
    timeout: float = 300,
) -> dict[str, Any]:
    corpus = Corpus.model_validate(load(corpus_path))
    if (
        not corpus.chunks
        or batch < 1
        or len(set(models)) != len(models)
        or any(not m.strip() for m in models)
    ):
        raise ValueError("Leeres Korpus oder ungültige Modelle/Batchgröße")
    BM25([c.text for c in corpus.chunks], k1, b)
    out = new_out(out, corpus_path)
    write_json(safe_path(out, "chunks.json"), corpus.model_dump())
    manifest: dict[str, Any] = {
        "version": 1,
        "chunking_version": corpus.chunking_version,
        "chunks_sha256": sha(safe_path(out, "chunks.json").read_bytes()),
        "input_sha256": sha(safe_path(corpus_path).read_bytes()),
        "chunk_ids": [c.id for c in corpus.chunks],
        "bm25": {"k1": k1, "b": b},
        "models": {},
        "requests": [],
        "batch": batch,
    }
    api = ArchiveClient(out, base_url, client, timeout)
    available = {}
    try:
        if models:
            available = tags(api)
    except ValueError:
        manifest["discovery_error"] = "Version/Tags fehlgeschlagen"
    for number, model in enumerate(models):
        start = time.perf_counter()
        entry: dict[str, Any] = {
            "digest": available.get(model),
            "error": None,
            "path": None,
            "dimension": None,
        }
        manifest["models"][model] = entry
        try:
            if model not in available:
                raise ValueError("Modell/Digest fehlt")
            parts = []
            dimension = None
            for i in range(0, len(corpus.chunks), batch):
                value = api.fetch(
                    "/api/embed",
                    {
                        "model": model,
                        "truncate": False,
                        "input": [c.text for c in corpus.chunks[i : i + batch]],
                    },
                )
                part = vectors(value, len(corpus.chunks[i : i + batch]), dimension)
                dimension = part.shape[1]
                parts.append(part)
            array = np.concatenate(parts)
            name = f"vectors-{number:03d}.npy"
            np.save(safe_path(out, name), array, allow_pickle=False)
            entry.update(
                path=name, dimension=dimension, sha256=sha(safe_path(out, name).read_bytes())
            )
        except (ValueError, TypeError, KeyError, OSError):
            entry["error"] = "Embedding-Modell fehlgeschlagen; siehe Roharchiv"
        entry["embedding_seconds"] = time.perf_counter() - start
        manifest["requests"] = api.requests
        write_json(safe_path(out, "manifest.json"), manifest)
    manifest["requests"] = api.requests
    # Nutzindex ohne Rohantworten und Messmanifest: reproduzierbare Größenabgrenzung.
    manifest["index_bytes"] = sum(
        p.stat().st_size for p in out.iterdir() if p.name == "chunks.json" or p.suffix == ".npy"
    )
    write_json(safe_path(out, "manifest.json"), manifest)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chunks", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:11434")
    parser.add_argument("--models", nargs="*", default=[])
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--k1", type=float, default=1.2)
    parser.add_argument("--b", type=float, default=0.75)
    parser.add_argument("--timeout", type=float, default=300)
    args = parser.parse_args()
    try:
        build_index(
            args.chunks,
            args.out,
            args.models,
            args.base_url,
            batch=args.batch,
            k1=args.k1,
            b=args.b,
            timeout=args.timeout,
        )
    except Exception:
        parser.exit(1, "Indexierung fehlgeschlagen: Eingaben/Archiv/Ausgabe prüfen.\n")


if __name__ == "__main__":
    main()
