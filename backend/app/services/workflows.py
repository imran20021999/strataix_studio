"""Workflow business rules: ownership, graph size, updates."""

import json
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from ..errors import ApiError
from ..models import User, Workflow
from ..pagination import DEFAULT_LIMIT, build_page, decode_cursor
from ..repositories import workflows as workflows_repo
from ..schemas import Graph, WorkflowCreate, WorkflowUpdate
from .common import parse_uuid, transaction

MAX_GRAPH_BYTES = 256 * 1024
EMPTY_GRAPH: dict[str, Any] = {"nodes": [], "edges": []}


def _graph_size(graph: dict[str, Any]) -> int:
    return len(json.dumps(graph, separators=(",", ":")).encode("utf-8"))


def list_workflows(
    db: Session, user: User, limit: int = DEFAULT_LIMIT, cursor: str | None = None
) -> tuple[list[Workflow], str | None]:
    rows = workflows_repo.list_all(
        db, limit=limit, cursor=decode_cursor(cursor) if cursor else None
    )
    return build_page(rows, limit, lambda workflow: (workflow.updated_at, workflow.id))


def get_workflow(db: Session, user: User, workflow_id: str) -> Workflow:
    workflow = workflows_repo.get(db, parse_uuid(workflow_id))
    if workflow is None:
        raise ApiError(404, "NOT_FOUND", "Not found.")
    return workflow


def create_workflow(db: Session, user: User, body: WorkflowCreate) -> Workflow:
    workflow = Workflow(
        id=uuid4(),
        user_id=user.id,
        name=body.name,
        description=body.description,
        graph=dict(EMPTY_GRAPH),
    )
    with transaction(db):
        return workflows_repo.create(db, workflow)


def _serialize_graph(graph: Graph) -> dict[str, Any]:
    payload = graph.model_dump(mode="json", by_alias=True, exclude_none=True)
    if _graph_size(payload) > MAX_GRAPH_BYTES:
        raise ApiError(400, "GRAPH_TOO_LARGE", "This workflow is too large to save (256 KB max).")
    return payload


def update_workflow(db: Session, user: User, workflow_id: str, body: WorkflowUpdate) -> Workflow:
    workflow = get_workflow(db, user, workflow_id)
    if body.version != workflow.version:
        raise ApiError(
            409, "VERSION_CONFLICT", "This workflow was changed elsewhere. Reload and try again."
        )

    if "name" in body.model_fields_set:
        assert body.name is not None
        workflow.name = body.name
    if "description" in body.model_fields_set:
        assert body.description is not None
        workflow.description = body.description
    if "graph" in body.model_fields_set:
        assert body.graph is not None
        workflow.graph = _serialize_graph(body.graph)

    workflow.updated_at = datetime.now(UTC)
    workflow.version += 1
    with transaction(db):
        return workflows_repo.save(db, workflow)


def delete_workflow(db: Session, user: User, workflow_id: str) -> None:
    workflow = get_workflow(db, user, workflow_id)
    with transaction(db):
        workflows_repo.delete(db, workflow)
