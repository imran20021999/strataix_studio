"""Knowledge document routes: HTTP concerns only."""

from collections.abc import Callable
from uuid import UUID

from fastapi import APIRouter, Depends, File, Response, UploadFile
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import get_db
from ..deps import get_current_user, get_embedder, get_knowledge_enqueue, require_builder
from ..llm import Embedder
from ..models import User
from ..presenters import document_out
from ..schemas import DocumentEnvelope, DocumentList, UrlDocumentCreate
from ..services import knowledge as knowledge_service

router = APIRouter(prefix="/tools/{tool_id}/documents", tags=["knowledge"])


@router.get("", response_model=DocumentList)
def list_documents(
    tool_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    documents = knowledge_service.list_documents(db, user, tool_id)
    return {"documents": [document_out(document) for document in documents]}


@router.post("", status_code=202, response_model=DocumentEnvelope)
def upload_document(
    tool_id: str,
    file: UploadFile = File(...),
    user: User = Depends(require_builder),
    db: Session = Depends(get_db),
    embedder: Embedder | None = Depends(get_embedder),
    enqueue: Callable[[UUID], None] = Depends(get_knowledge_enqueue),
) -> dict:
    # Read one byte past the limit so the service can reject oversized files.
    data = file.file.read(knowledge_service.MAX_FILE_BYTES + 1)
    document = knowledge_service.add_file(
        db,
        user,
        tool_id,
        filename=file.filename or "",
        mime=file.content_type or "",
        data=data,
        embedder=embedder,
        enqueue=enqueue,
    )
    return {"document": document_out(document)}


@router.post("/url", status_code=202, response_model=DocumentEnvelope)
def add_url_document(
    tool_id: str,
    body: UrlDocumentCreate,
    user: User = Depends(require_builder),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    embedder: Embedder | None = Depends(get_embedder),
    enqueue: Callable[[UUID], None] = Depends(get_knowledge_enqueue),
) -> dict:
    document = knowledge_service.add_url(
        db,
        user,
        tool_id,
        url=body.url,
        allowed_hosts=settings.http_allowed_hosts,
        embedder=embedder,
        enqueue=enqueue,
    )
    return {"document": document_out(document)}


@router.post("/{doc_id}/reindex", status_code=202, response_model=DocumentEnvelope)
def reindex_document(
    tool_id: str,
    doc_id: str,
    user: User = Depends(require_builder),
    db: Session = Depends(get_db),
    embedder: Embedder | None = Depends(get_embedder),
    enqueue: Callable[[UUID], None] = Depends(get_knowledge_enqueue),
) -> dict:
    document = knowledge_service.reindex(
        db, user, tool_id, doc_id, embedder=embedder, enqueue=enqueue
    )
    return {"document": document_out(document)}


@router.delete("/{doc_id}", status_code=204)
def delete_document(
    tool_id: str,
    doc_id: str,
    user: User = Depends(require_builder),
    db: Session = Depends(get_db),
) -> Response:
    knowledge_service.delete_document(db, user, tool_id, doc_id)
    return Response(status_code=204)
