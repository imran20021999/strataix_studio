"""Workflow routes: HTTP concerns only."""

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user, require_builder
from ..models import User
from ..pagination import DEFAULT_LIMIT, MAX_LIMIT
from ..presenters import workflow_out
from ..schemas import WorkflowCreate, WorkflowEnvelope, WorkflowList, WorkflowUpdate
from ..services import workflows as workflows_service

router = APIRouter(prefix="/workflows", tags=["workflows"])


@router.get("", response_model=WorkflowList)
def list_workflows(
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    cursor: str | None = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    workflows, next_cursor = workflows_service.list_workflows(db, user, limit, cursor)
    return {
        "workflows": [workflow_out(workflow) for workflow in workflows],
        "nextCursor": next_cursor,
    }


@router.post("", status_code=201, response_model=WorkflowEnvelope)
def create_workflow(
    body: WorkflowCreate,
    user: User = Depends(require_builder),
    db: Session = Depends(get_db),
) -> dict:
    return {"workflow": workflow_out(workflows_service.create_workflow(db, user, body))}


@router.get("/{workflow_id}", response_model=WorkflowEnvelope)
def get_workflow(
    workflow_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return {"workflow": workflow_out(workflows_service.get_workflow(db, user, workflow_id))}


@router.patch("/{workflow_id}", response_model=WorkflowEnvelope)
def update_workflow(
    workflow_id: str,
    body: WorkflowUpdate,
    user: User = Depends(require_builder),
    db: Session = Depends(get_db),
) -> dict:
    return {
        "workflow": workflow_out(workflows_service.update_workflow(db, user, workflow_id, body))
    }


@router.delete("/{workflow_id}", status_code=204)
def delete_workflow(
    workflow_id: str,
    user: User = Depends(require_builder),
    db: Session = Depends(get_db),
) -> Response:
    workflows_service.delete_workflow(db, user, workflow_id)
    return Response(status_code=204)
