"""Lokale Extraktoren; nur echte PDF-Seiten erhalten Seitenmarker."""

import io
import re
import socket
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from html.parser import HTMLParser
from unittest.mock import patch

PDF_ENGINES = ("markitdown", "pypdf", "pymupdf", "pdfplumber")


def _blocked(*args: object, **kwargs: object) -> None:
    raise OSError("Netzwerk im Dokument-Spike gesperrt")


@contextmanager
def offline() -> Iterator[None]:
    """Zusätzliche prozessweite Python-Netzsperre, nur für sequentielle CLI-Läufe."""
    with ExitStack() as stack:
        for name in ("connect", "connect_ex", "sendto", "sendmsg"):
            if hasattr(socket.socket, name):
                stack.enter_context(patch.object(socket.socket, name, _blocked))
        for name in ("create_connection", "getaddrinfo", "gethostbyname", "gethostbyname_ex"):
            stack.enter_context(patch.object(socket, name, _blocked))
        yield


def markdown_table(rows: list[list[str]]) -> str:
    if not rows:
        return ""
    width = max(map(len, rows))
    normalized = [
        [re.sub(r"\s+", " ", cell).replace("|", r"\|") for cell in row] + [""] * (width - len(row))
        for row in rows
    ]
    normalized.insert(1, ["---"] * width)
    return "\n".join("| " + " | ".join(row) + " |" for row in normalized)


class HTMLText(HTMLParser):
    """Kleiner stdlib-Fallback: Blöcke, Überschriften, Tabellen; kein Renderer."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.rows: list[list[str]] = []
        self.cell: list[str] | None = None
        self.in_table = False
        self.hidden = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self.hidden += 1
        if self.hidden:
            return
        if tag == "table":
            self.in_table = True
            self.rows = []
        elif tag == "tr" and self.in_table:
            self.rows.append([])
        elif tag in ("td", "th") and self.in_table:
            self.cell = []
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.parts.append("\n\n" + "#" * int(tag[1]) + " ")
        elif tag in ("p", "div", "br", "li"):
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self.hidden = max(0, self.hidden - 1)
            return
        if self.hidden:
            return
        if tag in ("td", "th") and self.cell is not None:
            if not self.rows:
                self.rows.append([])
            self.rows[-1].append("".join(self.cell).strip())
            self.cell = None
        elif tag == "table":
            self.parts.append("\n\n" + markdown_table(self.rows) + "\n\n")
            self.in_table = False
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6", "p", "div", "li"):
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            if self.cell is not None:
                self.cell.append(data)
            elif not self.in_table:
                self.parts.append(data)


def _markitdown(data: bytes, kind: str) -> str:
    # Direkte lokale Konverter: keine Magika-Erkennung, Plugin-/Cloud-/LLM-Registrierung,
    # URL-Konvertierung oder Konfiguration aus Umgebungsvariablen.
    from markitdown import StreamInfo
    from markitdown.converters import HtmlConverter, PdfConverter

    converter = HtmlConverter() if kind == "html" else PdfConverter()
    return str(converter.convert(io.BytesIO(data), StreamInfo(extension=f".{kind}")).markdown)


def extract(data: bytes, kind: str, engine: str) -> tuple[str, list[int], list[str]]:
    if kind == "html":
        if engine == "markitdown":
            text = _markitdown(data, kind)
        elif engine == "html.parser":
            parser = HTMLText()
            parser.feed(data.decode("utf-8-sig", errors="replace"))
            parser.close()
            text = "".join(parser.parts).strip()
        else:
            raise ValueError("Ungeeignete HTML-Engine")
        # Eingebettete Kommentare dürfen nie als gemessene Seitenanker zählen.
        text = re.sub(r"<!--\s*(?:page|section)\b.*?-->", "", text, flags=re.I | re.S)
        sections: list[str] = []
        lines = []
        for line in text.splitlines():
            plain = re.sub(r"[*_#]", "", line).strip()
            match = re.match(r"Item\s+(\d{1,2}[A-C]?)\s*\.", plain, re.I)
            if match:
                # Inline-Fettdruck innerhalb der Item-Nummer nicht in wörtliche Belege tragen.
                line = re.sub(r"[*_]", "", line)
                section = "Item " + match[1].upper()
                lines.append(f"<!-- section {section} -->")
                if section not in sections:
                    sections.append(section)
            lines.append(line)
        return "\n".join(lines).strip() + "\n", [], sections

    pages: list[str] = []
    if engine in ("pypdf", "markitdown"):
        from pypdf import PdfReader, PdfWriter

        reader = PdfReader(io.BytesIO(data))
        for page in reader.pages:
            if engine == "pypdf":
                pages.append(page.extract_text() or "")
            else:
                writer = PdfWriter()
                writer.add_page(page)
                stream = io.BytesIO()
                writer.write(stream)
                pages.append(_markitdown(stream.getvalue(), "pdf"))
                writer.close()
    elif engine == "pymupdf":
        import pymupdf

        with pymupdf.open(stream=data, filetype="pdf") as document:  # type: ignore[no-untyped-call]
            pages = [page.get_text() for page in document]
    elif engine == "pdfplumber":
        import pdfplumber

        with pdfplumber.open(io.BytesIO(data)) as document:
            for plumber_page in document.pages:
                text = plumber_page.extract_text() or ""
                for table in plumber_page.extract_tables():
                    text += "\n\n" + markdown_table(
                        [[str(cell or "") for cell in row] for row in table]
                    )
                pages.append(text)
    else:
        raise ValueError("Unbekannte Engine")
    text = "\n\n".join(f"<!-- page {n} -->\n{page.strip()}" for n, page in enumerate(pages, 1))
    return text + "\n", list(range(1, len(pages) + 1)), []
