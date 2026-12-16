"""Background indexing: extract, chunk, embed and store one document."""

import logging
from collections.abc import Callable
from uuid import UUID

from sqlalchemy.orm import Session

from ..knowledge.chunk import chunk_text
from ..knowledge.extract import ExtractionError, extract_text
from ..llm import Embedder, ModelError
from ..repositories import knowledge as knowledge_repo
from .common import transaction

logger = logging.getLogger(__name__)

SessionFactory = Callable[[], Session]


def index_document(session_factory: SessionFactory, embedder: Embedder, doc_id: UUID) -> None:
    """Index one document with its own database session; never raises."""
    db = session_factory()
    try:
        document = knowledge_repo.get_by_id(db, doc_id)
        if document is None:
            return
        try:
            filename = document.name if document.source == "file" else "page.html"
            passages = chunk_text(extract_text(document.original, filename))
            if not passages:
                raise ExtractionError("The document has no readable text.")
            vectors = embedder.embed(passages)
            with transaction(db):
                knowledge_repo.replace_chunks(
                    db, document, list(zip(passages, vectors, strict=True))
                )
                document.status = "ready"
                document.error = ""
                document.chunk_count = len(passages)
        except (ExtractionError, ModelError) as exc:
            _mark(db, doc_id, "failed", _message(exc))
        except Exception:
            logger.exception("Indexing failed")
            _mark(db, doc_id, "failed", "Indexing failed unexpectedly.")
    finally:
        db.close()


def _message(exc: Exception) -> str:
    return str(getattr(exc, "message", None) or exc)[:500]


def _mark(db: Session, doc_id: UUID, status: str, error: str) -> None:
    db.rollback()
    document = knowledge_repo.get_by_id(db, doc_id)
    if document is None:
        return
    document.status = status
    document.error = error
    document.chunk_count = 0
    with transaction(db):
        db.flush()
