"""Document decoding and visible-text excerpt check (E80 evidence rule)."""

import html
import re
from html.parser import HTMLParser

MIN_EXCERPT_CHARS = 20

# Not displayed: ix:header (incl. ix:hidden, Inline XBRL 1.1) and non-rendered HTML elements.
_INVISIBLE_TAGS = frozenset(
    {"ix:header", "head", "title", "script", "style", "template", "noscript"}
)
_VOID_TAGS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)
_DISPLAY_NONE = re.compile(r"(?:^|;)\s*display\s*:\s*none\s*(?:!important\s*)?(?:;|$)", re.I)


def decode_document(document: bytes | str) -> str:
    if isinstance(document, str):
        return document
    try:
        return document.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError("Dokument ist kein UTF-8/ASCII-Text") from error


def normalize_whitespace(text: str) -> str:
    return " ".join(text.split())


class _VisibleText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.stack: list[tuple[str, bool]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.parts.append(" ")
        if tag in _VOID_TAGS:
            return
        values = dict(attrs)
        hidden = (
            tag in _INVISIBLE_TAGS
            or "hidden" in values
            or bool(_DISPLAY_NONE.search(values.get("style") or ""))
        )
        self.stack.append((tag, hidden))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        self.parts.append(" ")
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                return

    def handle_data(self, data: str) -> None:
        if not any(hidden for _, hidden in self.stack):
            self.parts.append(data)


def visible_text(text: str) -> str:
    parser = _VisibleText()
    parser.feed(text)
    parser.close()
    return normalize_whitespace("".join(parser.parts))


def check_excerpt(text: str, excerpt: str) -> str:
    """Normalized excerpt if it occurs verbatim in the visible text; otherwise ValueError."""
    if re.search(r"<[^>]*>", excerpt):
        raise ValueError("Auszug enthält Markup; nur sichtbarer Text belegt")
    needle = normalize_whitespace(html.unescape(excerpt))
    if len(needle.replace(" ", "")) < MIN_EXCERPT_CHARS:
        raise ValueError(f"Auszug zu kurz (mindestens {MIN_EXCERPT_CHARS} sichtbare Zeichen)")
    if needle not in visible_text(text):
        raise ValueError("Auszug kommt im sichtbaren Dokumenttext nicht vor")
    return needle
