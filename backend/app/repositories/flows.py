"""Persistence for flow versions and runs. Row-level security scopes both to the tenant."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, tuple_, update
from sqlalchemy.orm import Session

from ..models import FlowVersion, Run


def latest_version(db: Session, workflow_id: UUID) -> int:
    statement = select(func.max(FlowVersion.version)).where(FlowVersion.workflow_id == workflow_id)
    return db.scalar(statement) or 0


def get_version(db: Session, version_id: UUID) -> FlowVersion | None:
    return db.get(FlowVersion, version_id)


def get_run(db: Session, run_id: UUID) -> Run | None:
    return db.get(Run, run_id)


def find_version(db: Session, workflow_id: UUID, number: int | None) -> FlowVersion | None:
    """The given version of a flow, or its latest."""
    statement = select(FlowVersion).where(FlowVersion.workflow_id == workflow_id)
    if number is not None:
        statement = statement.where(FlowVersion.version == number)
    return db.scalar(statement.order_by(FlowVersion.version.desc()).limit(1))


def list_runs(
    db: Session,
    workflow_id: UUID,
    *,
    limit: int,
    cursor: tuple[datetime, UUID] | None = None,
) -> list[tuple[Run, int]]:
    """The runs of one flow, newest first, each with its version number."""
    statement = (
        select(Run, FlowVersion.version)
        .join(FlowVersion, Run.flow_version_id == FlowVersion.id)
        .where(FlowVersion.workflow_id == workflow_id)
    )
    if cursor is not None:
        statement = statement.where(tuple_(Run.created_at, Run.id) < tuple_(*cursor))
    statement = statement.order_by(Run.created_at.desc(), Run.id.desc()).limit(limit + 1)
    return [(run, version) for run, version in db.execute(statement)]


def get_run_by_key(db: Session, user_id: UUID, idempotency_key: str) -> Run | None:
    statement = select(Run).where(Run.user_id == user_id, Run.idempotency_key == idempotency_key)
    return db.scalar(statement)


def cancel_queued(db: Session, run_id: UUID) -> bool:
    statement = (
        update(Run)
        .where(Run.id == run_id, Run.status == "queued")
        .values(status="cancelled", updated_at=func.now())
        .returning(Run.id)
    )
    return db.execute(statement).first() is not None


def request_cancel(db: Session, run_id: UUID) -> None:
    db.execute(
        update(Run)
        .where(Run.id == run_id, Run.status == "running")
        .values(cancel_requested=True, updated_at=func.now())
    )


def add[Row: (FlowVersion, Run)](db: Session, row: Row) -> Row:
    """Insert and flush; the service owns the commit."""
    db.add(row)
    db.flush()
    db.refresh(row)
    return row
