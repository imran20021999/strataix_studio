"""Knowledge base ingestion: text extraction and chunking. Framework-free."""

from .chunk import MAX_CHUNKS, chunk_text
from .extract import ExtractionError, extract_text, supported_name

__all__ = ["MAX_CHUNKS", "ExtractionError", "chunk_text", "extract_text", "supported_name"]
