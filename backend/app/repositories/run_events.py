"""A run's numbered events. Row-level security scopes them to the tenant."""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..models import Run, RunEvent


def append(
    db: Session, run_id: UUID, event_type: str, payload: dict[str, Any], owner: str | None
) -> int | None:
    """Add the next event. With an `owner`, only while it still holds the run; None otherwise.

    The run row stays locked until commit, so numbers become visible in order.
    """
    statement = update(Run).where(Run.id == run_id)
    if owner is not None:
        statement = statement.where(Run.lease_owner == owner, Run.status == "running")
    seq = db.scalar(
        statement.values(last_event_seq=Run.last_event_seq + 1).returning(Run.last_event_seq)
    )
    if seq is None:
        return None
    db.add(RunEvent(run_id=run_id, seq=seq, type=event_type, payload=payload))
    db.flush()
    return seq


def list_after(db: Session, run_id: UUID, after: int, limit: int) -> Sequence[RunEvent]:
    statement = (
        select(RunEvent)
        .where(RunEvent.run_id == run_id, RunEvent.seq > after)
        .order_by(RunEvent.seq)
        .limit(limit)
    )
    return db.scalars(statement).all()
