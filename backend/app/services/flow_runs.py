"""What a user does with engine runs: start, read and cancel. Workers execute them."""

import logging
from typing import Protocol
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..errors import ApiError
from ..models import FlowVersion, Run, User
from ..pagination import build_page, decode_cursor
from ..repositories import flows as flows_repo
from ..repositories import run_events
from .common import parse_uuid, transaction
from .workflows import get_workflow

logger = logging.getLogger(__name__)

MAX_INPUT_CHARS = 20_000


class RunSink(Protocol):
    def add(self, tenant_id: UUID, run_id: UUID) -> None: ...

    def notify(self, run_id: UUID) -> None: ...


def create_run(
    db: Session,
    user: User,
    version: FlowVersion,
    run_input: str,
    idempotency_key: str | None = None,
) -> Run:
    if not run_input or len(run_input) > MAX_INPUT_CHARS:
        raise ApiError(400, "VALIDATION_ERROR", f"Input must be 1 to {MAX_INPUT_CHARS} characters.")
    run = Run(
        id=uuid4(),
        user_id=user.id,
        flow_version_id=version.id,
        input=run_input,
        idempotency_key=idempotency_key,
    )
    with transaction(db):
        return flows_repo.add(db, run)


def start_run(
    db: Session,
    user: User,
    workflow_id: str,
    run_input: str,
    queue: RunSink,
    *,
    version_number: int | None = None,
    idempotency_key: str | None = None,
) -> Run:
    """Queue a run of a published flow. Repeating an idempotency key returns the same run."""
    workflow = get_workflow(db, user, workflow_id)
    version = flows_repo.find_version(db, workflow.id, version_number)
    if version is None:
        raise ApiError(409, "NOT_PUBLISHED", "Publish this flow version before running it.")
    if idempotency_key is not None:
        existing = flows_repo.get_run_by_key(db, user.id, idempotency_key)
        if existing is not None:
            return _same_request(existing, version, run_input)
    try:
        run = create_run(db, user, version, run_input, idempotency_key)
    except IntegrityError:
        # The same key arrived twice at once; the other request created the run.
        existing = flows_repo.get_run_by_key(db, user.id, idempotency_key or "")
        if existing is None:
            raise
        return _same_request(existing, version, run_input)
    try:
        queue.add(user.tenant_id, run.id)
    except Exception:
        # The run is saved; the worker's reaper queues it again.
        logger.warning("Could not queue run %s", run.id, exc_info=True)
    return run


def get_run(db: Session, user: User, run_id: str) -> Run:
    run = flows_repo.get_run(db, parse_uuid(run_id))
    if run is None:
        raise ApiError(404, "NOT_FOUND", "Run not found.")
    return run


def list_runs(
    db: Session, user: User, workflow_id: str, limit: int, cursor: str | None
) -> tuple[list[tuple[Run, int]], str | None]:
    """The runs of a flow, newest first, with each run's version number."""
    workflow = get_workflow(db, user, workflow_id)
    rows = flows_repo.list_runs(
        db, workflow.id, limit=limit, cursor=decode_cursor(cursor) if cursor else None
    )
    return build_page(rows, limit, lambda row: (row[0].created_at, row[0].id))


def cancel_run(db: Session, user: User, run_id: str, queue: RunSink | None = None) -> Run:
    """A waiting run stops now; a running one at its next step. A finished run stays as it is."""
    run = get_run(db, user, run_id)
    with transaction(db):
        cancelled = flows_repo.cancel_queued(db, run.id)
        if cancelled:
            done = {"status": "cancelled", "output": None, "error": None}
            run_events.append(db, run.id, "done", done, owner=None)
        else:
            flows_repo.request_cancel(db, run.id)
    if cancelled and queue is not None:
        queue.notify(run.id)
    db.refresh(run)
    return run


def _same_request(run: Run, version: FlowVersion, run_input: str) -> Run:
    if run.flow_version_id != version.id or run.input != run_input:
        raise ApiError(409, "IDEMPOTENCY_CONFLICT", "That key was used for a different run.")
    return run
