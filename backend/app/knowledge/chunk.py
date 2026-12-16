"""Split text into overlapping passages sized for embedding."""

import re

from .extract import ExtractionError

CHUNK_WORDS = 1000
OVERLAP_WORDS = 150
MAX_CHUNKS = 2000


def chunk_text(text: str, max_words: int = CHUNK_WORDS, overlap: int = OVERLAP_WORDS) -> list[str]:
    """Pack paragraphs into chunks of at most `max_words`, overlapping by `overlap` words."""
    units = _units(text, max(1, max_words - overlap))
    chunks: list[str] = []
    current: list[str] = []
    count = 0
    for unit in units:
        size = len(unit.split())
        if current and count + size > max_words:
            chunks.append("\n\n".join(current))
            current, count = _carry(current, overlap)
        current.append(unit)
        count += size
    if current:
        chunks.append("\n\n".join(current))
    if len(chunks) > MAX_CHUNKS:
        raise ExtractionError(f"The document is too long (more than {MAX_CHUNKS} passages).")
    return chunks


def _units(text: str, max_words: int) -> list[str]:
    units: list[str] = []
    for paragraph in re.split(r"\n\s*\n", text):
        words = paragraph.split()
        if not words:
            continue
        if len(words) <= max_words:
            units.append(paragraph.strip())
            continue
        units.extend(" ".join(words[i : i + max_words]) for i in range(0, len(words), max_words))
    return units


def _carry(current: list[str], overlap: int) -> tuple[list[str], int]:
    """The tail of the finished chunk that opens the next one."""
    if overlap <= 0:
        return [], 0
    tail = " ".join("\n\n".join(current).split()[-overlap:])
    return [tail], len(tail.split())
