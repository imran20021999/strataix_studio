"""Knowledge document and chunk persistence."""

from collections.abc import Sequence
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session, defer

from ..models import KnowledgeChunk, KnowledgeDocument


def list_documents(db: Session, tool_id: UUID) -> Sequence[KnowledgeDocument]:
    statement = (
        select(KnowledgeDocument)
        .options(defer(KnowledgeDocument.original))
        .where(KnowledgeDocument.tool_id == tool_id)
        .order_by(KnowledgeDocument.created_at.desc(), KnowledgeDocument.id.desc())
    )
    return db.scalars(statement).all()


def get_document(db: Session, doc_id: UUID, tool_id: UUID) -> KnowledgeDocument | None:
    return db.scalar(
        select(KnowledgeDocument).where(
            KnowledgeDocument.id == doc_id, KnowledgeDocument.tool_id == tool_id
        )
    )


def get_by_id(db: Session, doc_id: UUID) -> KnowledgeDocument | None:
    return db.get(KnowledgeDocument, doc_id)


def count_documents(db: Session, tool_id: UUID) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(KnowledgeDocument)
            .where(KnowledgeDocument.tool_id == tool_id)
        )
        or 0
    )


def create_document(db: Session, document: KnowledgeDocument) -> KnowledgeDocument:
    db.add(document)
    db.flush()
    db.refresh(document)
    return document


def delete_document(db: Session, document: KnowledgeDocument) -> None:
    db.delete(document)
    db.flush()


def replace_chunks(
    db: Session, document: KnowledgeDocument, passages: Sequence[tuple[str, list[float]]]
) -> None:
    """Swap a document's chunks for a freshly embedded set."""
    db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.document_id == document.id))
    db.add_all(
        KnowledgeChunk(
            id=uuid4(),
            document_id=document.id,
            tool_id=document.tool_id,
            position=position,
            content=content,
            embedding=embedding,
        )
        for position, (content, embedding) in enumerate(passages)
    )
    db.flush()


def search(db: Session, tool_id: UUID, embedding: list[float], limit: int) -> list[tuple[str, str]]:
    """The nearest passages for a tool as (document name, passage) pairs."""
    distance = KnowledgeChunk.embedding.cosine_distance(embedding)
    statement = (
        select(KnowledgeDocument.name, KnowledgeChunk.content)
        .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
        .where(KnowledgeChunk.tool_id == tool_id)
        .order_by(distance)
        .limit(limit)
    )
    return [(name, content) for name, content in db.execute(statement).all()]


def fail_pending(db: Session, reason: str) -> int:
    """Mark documents left pending by a restart as failed, across all tenants."""
    statement = text("SELECT recover_interrupted_documents(:reason)")
    return int(db.scalar(statement, {"reason": reason}) or 0)
