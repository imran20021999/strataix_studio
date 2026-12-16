"""Publishing flows and running them on the engine: HTTP concerns only."""

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user, get_run_queue, require_builder
from ..flow_schemas import (
    FlowRunEnvelope,
    FlowRunList,
    FlowVersionEnvelope,
    PublishedFlow,
    PublishRequest,
    StartRunRequest,
)
from ..models import User
from ..pagination import DEFAULT_LIMIT, MAX_LIMIT
from ..presenters import flow_run_item, flow_run_out, flow_version_out
from ..queue import RunQueue
from ..services import flow_runs, flow_versions

router = APIRouter(tags=["flows"])


@router.post("/flows/{workflow_id}/publish", status_code=201, response_model=FlowVersionEnvelope)
def publish(
    workflow_id: str,
    body: PublishRequest,
    user: User = Depends(require_builder),
    db: Session = Depends(get_db),
) -> dict:
    version = flow_versions.publish_version(db, user, workflow_id, body.flow)
    return {"version": flow_version_out(version)}


@router.get("/flows/{workflow_id}/published", response_model=PublishedFlow)
def published(
    workflow_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    version = flow_versions.latest_published(db, user, workflow_id)
    if version is None:
        return {"version": None, "flow": None}
    return {"version": flow_version_out(version), "flow": version.spec_json.get("flow")}


@router.get("/flows/{workflow_id}/runs", response_model=FlowRunList)
def list_runs(
    workflow_id: str,
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    cursor: str | None = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    rows, next_cursor = flow_runs.list_runs(db, user, workflow_id, limit, cursor)
    return {
        "runs": [flow_run_item(run, version) for run, version in rows],
        "nextCursor": next_cursor,
    }


@router.post("/flows/{workflow_id}/runs", status_code=201, response_model=FlowRunEnvelope)
def start_run(
    workflow_id: str,
    body: StartRunRequest,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key", max_length=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    queue: RunQueue = Depends(get_run_queue),
) -> dict:
    run = flow_runs.start_run(
        db,
        user,
        workflow_id,
        body.input,
        queue,
        version_number=body.version,
        idempotency_key=idempotency_key,
    )
    return {"run": flow_run_out(run)}


@router.get("/runs/{run_id}", response_model=FlowRunEnvelope)
def get_run(
    run_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return {"run": flow_run_out(flow_runs.get_run(db, user, run_id))}


@router.post("/runs/{run_id}/cancel", response_model=FlowRunEnvelope)
def cancel_run(
    run_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    queue: RunQueue = Depends(get_run_queue),
) -> dict:
    return {"run": flow_run_out(flow_runs.cancel_run(db, user, run_id, queue))}
