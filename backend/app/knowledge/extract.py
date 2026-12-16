"""Turn an uploaded file or fetched page into plain text."""

import io
from html.parser import HTMLParser

FILE_TYPES = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".txt": "text",
    ".md": "text",
    ".markdown": "text",
    ".html": "html",
    ".htm": "html",
}
_SKIPPED_TAGS = {"script", "style", "noscript", "head", "svg"}
_BLOCK_TAGS = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section"}


class ExtractionError(Exception):
    """The document cannot be turned into text. The message is safe to show the user."""


def supported_name(filename: str) -> bool:
    return _kind(filename) is not None


def extract_text(data: bytes, filename: str) -> str:
    """Return the document's text, or raise ExtractionError with a user-facing reason."""
    kind = _kind(filename)
    if kind is None:
        raise ExtractionError("Use a PDF, DOCX, TXT or Markdown file.")
    try:
        text = _EXTRACTORS[kind](data)
    except ExtractionError:
        raise
    except Exception:
        raise ExtractionError(f"The {kind.upper()} file could not be read.") from None
    text = text.strip()
    if not text:
        if kind == "pdf":
            raise ExtractionError(
                "This PDF has no text layer (scanned PDFs are not supported yet)."
            )
        raise ExtractionError("The document has no text.")
    return text


def _kind(filename: str) -> str | None:
    lowered = filename.lower()
    for suffix, kind in FILE_TYPES.items():
        if lowered.endswith(suffix):
            return kind
    return None


def _pdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        raise ExtractionError("This PDF is password protected.")
    return "\n\n".join(page.extract_text() or "" for page in reader.pages)


def _docx(data: bytes) -> str:
    from docx import Document

    document = Document(io.BytesIO(data))
    parts = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text for cell in row.cells))
    return "\n\n".join(parts)


def _plain(data: bytes) -> str:
    return data.decode("utf-8", errors="replace")


class _TextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIPPED_TAGS:
            self._skip += 1
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIPPED_TAGS and self._skip:
            self._skip -= 1
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def _html(data: bytes) -> str:
    parser = _TextParser()
    parser.feed(data.decode("utf-8", errors="replace"))
    lines = ("".join(parser.parts)).split("\n")
    return "\n".join(" ".join(line.split()) for line in lines)


_EXTRACTORS = {"pdf": _pdf, "docx": _docx, "text": _plain, "html": _html}
