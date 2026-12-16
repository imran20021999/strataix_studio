"""Workflow persistence."""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from ..models import Workflow


def list_all(
    db: Session,
    *,
    limit: int,
    cursor: tuple[datetime, UUID] | None = None,
) -> Sequence[Workflow]:
    statement = select(Workflow)
    if cursor is not None:
        statement = statement.where(tuple_(Workflow.updated_at, Workflow.id) < tuple_(*cursor))
    statement = statement.order_by(Workflow.updated_at.desc(), Workflow.id.desc()).limit(limit + 1)
    return db.scalars(statement).all()


def get(db: Session, workflow_id: UUID) -> Workflow | None:
    return db.scalar(select(Workflow).where(Workflow.id == workflow_id))


def create(db: Session, workflow: Workflow) -> Workflow:
    db.add(workflow)
    db.flush()
    db.refresh(workflow)
    return workflow


def save(db: Session, workflow: Workflow) -> Workflow:
    db.flush()
    db.refresh(workflow)
    return workflow


def delete(db: Session, workflow: Workflow) -> None:
    db.delete(workflow)
    db.flush()
