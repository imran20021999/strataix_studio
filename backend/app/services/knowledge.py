"""Knowledge document rules: ownership, limits and queueing for indexing."""

from collections.abc import Callable, Sequence
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from ..errors import ApiError
from ..knowledge.extract import supported_name
from ..llm import Embedder
from ..models import KnowledgeDocument, User
from ..repositories import knowledge as knowledge_repo
from ..tools.http_request import PageError, fetch_page
from . import custom_tools as custom_tools_service
from .common import parse_uuid, transaction

MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_PAGE_BYTES = 2 * 1024 * 1024
MAX_DOCUMENTS = 200

# Called with a document id after the request has committed; runs indexing in the background.
Enqueue = Callable[[UUID], None]


def _knowledge_tool(db: Session, user: User, tool_id: str):  # type: ignore[no-untyped-def]
    tool = custom_tools_service.get_tool(db, user, tool_id)
    if tool.kind != "knowledge":
        raise ApiError(400, "VALIDATION_ERROR", "Only knowledge tools accept documents.")
    return tool


def _require_embedder(embedder: Embedder | None) -> None:
    if embedder is None:
        raise ApiError(
            503,
            "KNOWLEDGE_DISABLED",
            "Knowledge tools need an OpenAI key in Connections to index documents.",
        )


def list_documents(db: Session, user: User, tool_id: str) -> Sequence[KnowledgeDocument]:
    tool = _knowledge_tool(db, user, tool_id)
    return knowledge_repo.list_documents(db, tool.id)


def add_file(
    db: Session,
    user: User,
    tool_id: str,
    *,
    filename: str,
    mime: str,
    data: bytes,
    embedder: Embedder | None,
    enqueue: Enqueue,
) -> KnowledgeDocument:
    tool = _knowledge_tool(db, user, tool_id)
    _require_embedder(embedder)
    if not data:
        raise _invalid("file", "The file is empty.")
    if len(data) > MAX_FILE_BYTES:
        raise _invalid("file", "The file is larger than 10 MB.")
    if not supported_name(filename):
        raise _invalid("file", "Use a PDF, TXT, Markdown or DOCX file.")
    return _create(db, user, tool.id, "file", filename, mime, data, enqueue)


def add_url(
    db: Session,
    user: User,
    tool_id: str,
    *,
    url: str,
    allowed_hosts: frozenset[str],
    embedder: Embedder | None,
    enqueue: Enqueue,
) -> KnowledgeDocument:
    tool = _knowledge_tool(db, user, tool_id)
    _require_embedder(embedder)
    try:
        data = fetch_page(url, allowed_hosts, MAX_PAGE_BYTES)
    except PageError as exc:
        raise _invalid("url", str(exc)) from None
    if not data:
        raise _invalid("url", "The page is empty.")
    return _create(db, user, tool.id, "url", url, "text/html", data, enqueue)


def reindex(
    db: Session,
    user: User,
    tool_id: str,
    doc_id: str,
    *,
    embedder: Embedder | None,
    enqueue: Enqueue,
) -> KnowledgeDocument:
    tool = _knowledge_tool(db, user, tool_id)
    _require_embedder(embedder)
    document = _get(db, tool.id, doc_id)
    document.status = "pending"
    document.error = ""
    with transaction(db):
        knowledge_repo.create_document(db, document)
    enqueue(document.id)
    return document


def delete_document(db: Session, user: User, tool_id: str, doc_id: str) -> None:
    tool = _knowledge_tool(db, user, tool_id)
    document = _get(db, tool.id, doc_id)
    with transaction(db):
        knowledge_repo.delete_document(db, document)


def recover_interrupted(db: Session) -> int:
    """Documents left pending when the server stopped can never finish; mark them failed."""
    with transaction(db):
        return knowledge_repo.fail_pending(db, "Indexing was interrupted. Re-index it.")


def _get(db: Session, tool_id: UUID, doc_id: str) -> KnowledgeDocument:
    document = knowledge_repo.get_document(db, parse_uuid(doc_id), tool_id)
    if document is None:
        raise ApiError(404, "NOT_FOUND", "Not found.")
    return document


def _create(
    db: Session,
    user: User,
    tool_id: UUID,
    source: str,
    name: str,
    mime: str,
    data: bytes,
    enqueue: Enqueue,
) -> KnowledgeDocument:
    if knowledge_repo.count_documents(db, tool_id) >= MAX_DOCUMENTS:
        raise _invalid("file", f"A tool can hold at most {MAX_DOCUMENTS} documents.")
    document = KnowledgeDocument(
        id=uuid4(),
        tool_id=tool_id,
        user_id=user.id,
        source=source,
        name=name[:300],
        mime=mime[:120],
        size_bytes=len(data),
        original=data,
        status="pending",
        error="",
        chunk_count=0,
    )
    with transaction(db):
        knowledge_repo.create_document(db, document)
    enqueue(document.id)
    return document


def _invalid(field: str, message: str) -> ApiError:
    return ApiError(400, "VALIDATION_ERROR", "Check the highlighted fields.", {field: message})
