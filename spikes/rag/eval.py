"""Retrieval ohne Antwortgenerierung: Goldanker, Enthaltung und Messbericht."""

import argparse
import csv
import io
import math
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

from spikes.ollama.run import Client, http, write_json
from spikes.rag.common import (
    ArchiveClient,
    Chunk,
    Corpus,
    Question,
    Questions,
    load,
    new_out,
    safe_path,
    sha,
)
from spikes.rag.index import BM25, Vector, tags, vectors


def dense(matrix: Vector, query: Sequence[float]) -> list[float]:
    q = np.asarray(query, dtype=np.float64)
    denominator = np.linalg.norm(matrix, axis=1) * np.linalg.norm(q)
    result = np.divide(matrix @ q, denominator, out=np.zeros(len(matrix)), where=denominator != 0)
    return [float(v) for v in result]


def rrf(rankings: Sequence[Sequence[str]], k: float = 60) -> dict[str, float]:
    if not math.isfinite(k) or k <= 0:
        raise ValueError("RRF-k muss positiv sein")
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(dict.fromkeys(ranking), 1):
            scores[item] = scores.get(item, 0) + 1 / (k + rank)
    return scores


def metrics(ranking: Sequence[str], relevant: set[str]) -> dict[str, float]:
    return {
        **{
            f"recall@{k}": len(set(ranking[:k]) & relevant) / len(relevant) if relevant else 0.0
            for k in (3, 5, 10)
        },
        "mrr": next((1 / i for i, item in enumerate(ranking, 1) if item in relevant), 0.0),
    }


def ranked(ids: Sequence[str], scores: Sequence[float], *, positive: bool = False) -> list[str]:
    # Stabile Reihenfolge bei Gleichstand. Fusion erhält nur positive Evidenz.
    return [
        ids[i]
        for i in sorted(range(len(ids)), key=lambda i: (-scores[i], i))
        if not positive or scores[i] > 0
    ]


def evaluate(
    index: Path,
    questions_path: Path,
    out: Path,
    base_url: str,
    *,
    thresholds: dict[str, float],
    client: Client = http,
    rrf_k: float = 60,
    timeout: float = 300,
) -> list[dict[str, Any]]:
    rrf([], rrf_k)
    if any(name not in thresholds for name in ("bm25", "dense", "hybrid")) or any(
        not math.isfinite(value) for value in thresholds.values()
    ):
        raise ValueError("Explizite endliche Schwelle je Verfahren erforderlich")
    index = safe_path(index)
    manifest = load(safe_path(index, "manifest.json"))
    corpus_path = safe_path(index, "chunks.json")
    if sha(corpus_path.read_bytes()) != manifest["chunks_sha256"]:
        raise ValueError("Korpus-Hash stimmt nicht")
    corpus = Corpus.model_validate(load(corpus_path))
    if (
        manifest["chunk_ids"] != [c.id for c in corpus.chunks]
        or manifest["chunking_version"] != corpus.chunking_version
    ):
        raise ValueError("Indexzuordnung stimmt nicht")
    questions = Questions.model_validate(load(questions_path))
    out = new_out(out, index, questions_path)
    api = ArchiveClient(out, base_url, client, timeout)
    bm = BM25([c.text for c in corpus.chunks], **manifest["bm25"])
    matrices: dict[str, Vector] = {}
    errors = {m: e["error"] for m, e in manifest["models"].items() if e["error"]}
    available: dict[str, str] = {}
    try:
        if any(not e["error"] for e in manifest["models"].values()):
            available = tags(api)
    except ValueError:
        pass
    for model, entry in manifest["models"].items():
        if entry["error"]:
            continue
        try:
            if available.get(model) != entry["digest"]:
                raise ValueError("Modellwechsel")
            path = safe_path(index, entry["path"])
            if path.suffix != ".npy":
                raise ValueError("Nur NPY-Vektordateien")
            if sha(path.read_bytes()) != entry["sha256"]:
                raise ValueError("Vektorhash stimmt nicht")
            array = np.load(path, allow_pickle=False)
            if (
                array.shape != (len(corpus.chunks), entry["dimension"])
                or not np.isfinite(array).all()
            ):
                raise ValueError("Vektoren ungültig")
            matrices[model] = array
        except (ValueError, OSError, TypeError):
            errors[model] = "Index/Modellprüfung fehlgeschlagen"
    rows: list[dict[str, Any]] = []
    for question in questions.questions:
        selected = [i for i, c in enumerate(corpus.chunks) if question.filter.matches(c)]
        chunks = [corpus.chunks[i] for i in selected]
        ids = [c.id for c in chunks]

        def append(
            method: str,
            scores: list[float],
            seconds: float,
            *,
            ids: list[str] = ids,
            chunks: list[Chunk] = chunks,
            question: Question = question,
        ) -> None:
            ranking = ranked(ids, scores)
            threshold = thresholds.get(method, thresholds[method.split(":")[0]])
            abstained = not ranking or max(scores, default=0) < threshold
            # Recall über Goldanker statt über die Zahl überlappender Chunks.
            hits = [{c.id for c in chunks if a.matches(c)} for a in question.relevante_anker]
            relevant = set().union(*hits)
            values: dict[str, float | None] = {k: v for k, v in metrics(ranking, relevant).items()}
            for k in (3, 5, 10):
                values[f"recall@{k}"] = (
                    sum(bool(set(ranking[:k]) & h) for h in hits) / len(hits) if hits else None
                )
            if question.fehlt:
                values["mrr"] = None
            rows.append(
                {
                    "question": question.id,
                    "method": method,
                    "ranking": ranking,
                    "top_score": max(scores, default=0),
                    "threshold": threshold,
                    "fehlt": question.fehlt,
                    "abstained": abstained,
                    "abstention_correct": abstained if question.fehlt else None,
                    "query_seconds": seconds,
                    "index_bytes": manifest["index_bytes"],
                    "embedding_seconds": (
                        manifest["models"][method.split(":", 1)[1]]["embedding_seconds"]
                        if ":" in method
                        else 0.0
                    ),
                    **values,
                }
            )

        start = time.perf_counter()
        bm_scores = bm.scores(question.frage)
        filtered_bm = [bm_scores[i] for i in selected]
        bm_seconds = time.perf_counter() - start
        append("bm25", filtered_bm, bm_seconds)
        for model, matrix in matrices.items():
            start = time.perf_counter()
            try:
                value = api.fetch(
                    "/api/embed", {"model": model, "truncate": False, "input": [question.frage]}
                )
                query = vectors(value, 1, matrix.shape[1])[0]
                scores = dense(matrix[selected], query.tolist())
                elapsed = time.perf_counter() - start
                append(f"dense:{model}", scores, elapsed)
                fusion_start = time.perf_counter()
                fused = rrf(
                    [ranked(ids, filtered_bm, positive=True), ranked(ids, scores, positive=True)],
                    rrf_k,
                )
                append(
                    f"hybrid:{model}",
                    [fused.get(i, 0.0) for i in ids],
                    elapsed + bm_seconds + time.perf_counter() - fusion_start,
                )
            except (ValueError, TypeError, KeyError, OSError):
                errors[f"{model}:{question.id}"] = "Query-Embedding fehlgeschlagen"
    write_json(
        safe_path(out, "manifest.json"),
        {
            "version": 1,
            "rows": rows,
            "errors": errors,
            "thresholds": thresholds,
            "rrf_k": rrf_k,
            "requests": api.requests,
            "index_manifest_sha256": sha(safe_path(index, "manifest.json").read_bytes()),
            "questions": questions.model_dump(),
            "questions_sha256": sha(safe_path(questions_path).read_bytes()),
        },
    )
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    safe_path(out, "report.csv").write_text(buffer.getvalue(), encoding="utf-8")
    lines = [
        "# RAG-Auswertung",
        "",
        "Schwellen vorgegeben; nicht kalibriert. Recall/MRR vor Enthaltung.",
        "Goldanker werden einzeln gezählt; fehlt-Fragen gehen nur in die Enthaltung ein.",
        "",
        "| Verfahren | Fragen | Recall@3 | Recall@5 | Recall@10 | MRR | Enthaltung (fehlt) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for method in dict.fromkeys(r["method"] for r in rows):
        group = [r for r in rows if r["method"] == method]
        gold = [r for r in group if not r["fehlt"]]
        missing = [r for r in group if r["fehlt"]]
        averages = [
            sum(r[key] for r in gold) / len(gold) if gold else 0
            for key in ("recall@3", "recall@5", "recall@10", "mrr")
        ]
        rate = sum(r["abstained"] for r in missing) / len(missing) if missing else None
        lines.append(
            f"| {method} | {len(group)} | "
            + " | ".join(f"{v:.4f}" for v in averages)
            + f" | {rate} |"
        )
    lines.extend(
        [
            "",
            f"Index: {manifest['index_bytes']} Bytes (Korpus und Vektoren).",
            "Query-Latenzen, Top-Scores, Schwellen und Embedding-Dauer: report.csv.",
            f"Fehler: {len(errors)}; Einzelheiten in manifest.json.",
            "Offen: echte Fragen, Schwellenwahl, DE/EN-Qualität und Live-Messung.",
        ]
    )
    lines.extend(
        [
            "",
            "| Verfahren | Query-Latenz Mittel (s) | Embedding-Dauer Index (s) |",
            "|---|---:|---:|",
        ]
    )
    for method in dict.fromkeys(r["method"] for r in rows):
        group = [r for r in rows if r["method"] == method]
        latency = sum(r["query_seconds"] for r in group) / len(group)
        lines.append(f"| {method} | {latency:.6f} | {group[0]['embedding_seconds']:.6f} |")
    safe_path(out, "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--questions", type=Path, required=True)
    parser.add_argument("--thresholds", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:11434")
    parser.add_argument("--rrf-k", type=float, default=60)
    parser.add_argument("--timeout", type=float, default=300)
    args = parser.parse_args()
    try:
        evaluate(
            args.index,
            args.questions,
            args.out,
            args.base_url,
            thresholds=load(args.thresholds),
            rrf_k=args.rrf_k,
            timeout=args.timeout,
        )
    except Exception:
        parser.exit(1, "Auswertung fehlgeschlagen: Eingaben/Archiv/Ausgabe prüfen.\n")


if __name__ == "__main__":
    main()
