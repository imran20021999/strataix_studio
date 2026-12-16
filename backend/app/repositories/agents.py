"""Agent persistence."""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from ..models import Agent


def list_all(
    db: Session,
    *,
    limit: int,
    cursor: tuple[datetime, UUID] | None = None,
) -> Sequence[Agent]:
    statement = select(Agent)
    if cursor is not None:
        statement = statement.where(tuple_(Agent.updated_at, Agent.id) < tuple_(*cursor))
    statement = statement.order_by(Agent.updated_at.desc(), Agent.id.desc()).limit(limit + 1)
    return db.scalars(statement).all()


def get(db: Session, agent_id: UUID) -> Agent | None:
    return db.scalar(select(Agent).where(Agent.id == agent_id))


def create(db: Session, agent: Agent) -> Agent:
    db.add(agent)
    db.flush()
    db.refresh(agent)
    return agent


def save(db: Session, agent: Agent) -> Agent:
    db.flush()
    db.refresh(agent)
    return agent


def delete(db: Session, agent: Agent) -> None:
    db.delete(agent)
    db.flush()
