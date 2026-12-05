"""M1.4-Markdown mit echten Quellenankern in Wortfenster zerlegen."""

import argparse
import re
from pathlib import Path

from spikes.ollama.run import write_json
from spikes.rag.common import Chunk, Corpus, Metadata, load, new_out, safe_path, sha

MARKER = re.compile(r"<!--\s*(?:page\s+([1-9]\d*)|section\s+(.+?))\s*-->")


def split_markdown(
    text: str,
    document_hash: str,
    document: str,
    *,
    size: int = 600,
    overlap: int = 80,
    metadata: Metadata | None = None,
) -> list[Chunk]:
    if size < 1 or not 0 <= overlap < size:
        raise ValueError("Größe/Überlappung ungültig")
    meta = metadata or Metadata()
    page, section = None, None
    chunks: list[Chunk] = []
    offset = 0
    word_base = 0

    def emit(start: int, end: int) -> None:
        nonlocal word_base
        words = list(re.finditer(r"\S+", text[start:end]))
        i = 0
        while i < len(words):
            j = min(i + size, len(words))
            # Vorzugsweise letzte Absatzgrenze innerhalb des Fensters.
            if j < len(words):
                boundaries = [
                    n
                    for n in range(i + 1, j + 1)
                    if "\n\n" in text[start + words[n - 1].end() : start + words[n].start()]
                ]
                if boundaries and boundaries[-1] - i > overlap:
                    j = boundaries[-1]
            a, b = start + words[i].start(), start + words[j - 1].end()
            chunks.append(
                Chunk(
                    id=f"{document_hash}:{a}:{b}",
                    document=document,
                    document_hash=document_hash,
                    text=text[a:b],
                    page=page,
                    section=section,
                    char_start=a,
                    char_end=b,
                    word_start=word_base + i,
                    word_end=word_base + j,
                    **meta.model_dump(),
                )
            )
            if j == len(words):
                break
            i = j - overlap
        word_base += len(words)

    for marker in MARKER.finditer(text):
        emit(offset, marker.start())
        if marker[1]:
            page = int(marker[1])
        else:
            section = marker[2].strip()
        offset = marker.end()
    emit(offset, len(text))
    return chunks


def chunk_archive(
    archive: Path,
    out: Path,
    engines: dict[str, str],
    *,
    meta: Path | None = None,
    size: int = 600,
    overlap: int = 80,
) -> Corpus:
    archive = safe_path(archive)
    manifest = load(safe_path(archive, "manifest.json"))
    metadata = {k: Metadata.model_validate(v) for k, v in load(meta).items()} if meta else {}
    chunks: list[Chunk] = []
    sources = []
    seen: set[str] = set()
    documents = sorted({r["document"] for r in manifest["records"]})
    for document in documents:
        kind = Path(document).name.lower().removesuffix(".gz").rsplit(".", 1)[-1]
        kind = "html" if kind in {"htm", "html"} else kind
        engine = engines.get(kind)
        if not engine:
            raise ValueError("Engine je Dokumenttyp erforderlich")
        records = [
            r
            for r in manifest["records"]
            if r["document"] == document
            and r["engine"] == engine
            and not r["error"]
            and r["output"]
        ]
        if not records:
            raise ValueError("Keine erfolgreiche Konvertierung mit gewählter Engine")
        record = min(records, key=lambda r: r["attempt"])
        path = safe_path(archive, record["output"])
        if path.name == ".env":
            raise ValueError("Keine Umgebungsdateien")
        raw = path.read_bytes()
        if sha(raw) != record["sha256"] or not re.fullmatch(
            r"[0-9a-f]{64}", record["source_sha256"] or ""
        ):
            raise ValueError("Archivhash ungültig")
        if record["source_sha256"] in seen:
            raise ValueError("Doppelte Quelldokumente: eindeutiges Archiv erforderlich")
        seen.add(record["source_sha256"])
        chunks.extend(
            split_markdown(
                raw.decode("utf-8"),
                record["source_sha256"],
                document,
                size=size,
                overlap=overlap,
                metadata=metadata.get(document),
            )
        )
        sources.append(
            {
                k: record[k]
                for k in ("document", "source_sha256", "engine", "output", "sha256", "attempt")
            }
        )
    result = Corpus(size=size, overlap=overlap, chunks=chunks, sources=sources)
    if not chunks:
        raise ValueError("Leeres Korpus")
    out = new_out(out, archive, *([meta] if meta else []))
    write_json(safe_path(out, "chunks.json"), result.model_dump())
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--engine", action="append", required=True, help="pdf=pypdf / html=html.parser"
    )
    parser.add_argument("--meta", type=Path)
    parser.add_argument("--size", type=int, default=600)
    parser.add_argument("--overlap", type=int, default=80)
    args = parser.parse_args()
    try:
        chunk_archive(
            args.archive,
            args.out,
            dict(v.split("=", 1) for v in args.engine),
            meta=args.meta,
            size=args.size,
            overlap=args.overlap,
        )
    except Exception:
        parser.exit(1, "Chunking fehlgeschlagen: Eingaben/Archiv/Ausgabe prüfen.\n")


if __name__ == "__main__":
    main()
