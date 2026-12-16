"""Claiming runs and writing to them while holding the lease.

Every write names the owner, so a worker that lost its lease changes nothing.
"""

from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import and_, func, or_, select, text, update
from sqlalchemy.orm import Session

from ..models import Run, Tenant


def lock_tenant(db: Session, tenant_id: UUID) -> int:
    """Serialize claims within one workspace and return how many runs it may have at once."""
    db.execute(
        text("select pg_advisory_xact_lock(hashtextextended(:tenant, 0))"),
        {"tenant": str(tenant_id)},
    )
    return db.scalar(select(Tenant.max_concurrent_runs).where(Tenant.id == tenant_id)) or 0


def running_elsewhere(db: Session, run_id: UUID) -> int:
    statement = select(func.count()).where(
        Run.id != run_id, Run.status == "running", Run.lease_expires_at > func.now()
    )
    return db.scalar(statement) or 0


def claim(db: Session, run_id: UUID, owner: str, lease_seconds: float) -> bool:
    """Take a queued run, or one whose owner stopped renewing it."""
    free = or_(
        Run.status == "queued",
        and_(
            Run.status == "running",
            or_(Run.lease_expires_at.is_(None), Run.lease_expires_at < func.now()),
        ),
    )
    statement = (
        update(Run)
        .where(Run.id == run_id, free)
        .values(
            status="running",
            lease_owner=owner,
            lease_expires_at=func.now() + timedelta(seconds=lease_seconds),
            attempts=Run.attempts + 1,
            updated_at=func.now(),
        )
        .returning(Run.id)
    )
    return db.execute(statement).first() is not None


def update_owned(db: Session, run_id: UUID, owner: str, **values: Any) -> bool:
    """Change a run this worker still holds; False when it no longer does."""
    statement = (
        update(Run)
        .where(Run.id == run_id, Run.lease_owner == owner, Run.status == "running")
        .values(updated_at=func.now(), **values)
        .returning(Run.id)
    )
    return db.execute(statement).first() is not None


def renew(db: Session, run_id: UUID, owner: str, lease_seconds: float, active: float) -> bool:
    return update_owned(
        db,
        run_id,
        owner,
        lease_expires_at=func.now() + timedelta(seconds=lease_seconds),
        active_seconds=active,
    )


def add_tokens(
    db: Session, run_id: UUID, owner: str, tokens_in: int, tokens_out: int
) -> tuple[int, int] | None:
    """Add one call's usage and return the run's totals, or None without the lease."""
    statement = (
        update(Run)
        .where(Run.id == run_id, Run.lease_owner == owner, Run.status == "running")
        .values(
            tokens_in=Run.tokens_in + tokens_in,
            tokens_out=Run.tokens_out + tokens_out,
            updated_at=func.now(),
        )
        .returning(Run.tokens_in, Run.tokens_out)
    )
    row = db.execute(statement).first()
    return None if row is None else (row[0], row[1])


def count_step(db: Session, run_id: UUID, owner: str) -> tuple[int, int, bool] | None:
    """Add one step and return (steps, tokens, cancel requested), or None without the lease."""
    statement = (
        update(Run)
        .where(Run.id == run_id, Run.lease_owner == owner, Run.status == "running")
        .values(steps_used=Run.steps_used + 1, updated_at=func.now())
        .returning(Run.steps_used, Run.tokens_in + Run.tokens_out, Run.cancel_requested)
    )
    row = db.execute(statement).first()
    return None if row is None else (row[0], row[1], row[2])


def touch(db: Session, run_id: UUID) -> None:
    """Keep a waiting run from being queued again before the reaper's interval passes."""
    db.execute(update(Run).where(Run.id == run_id).values(updated_at=func.now()))


def next_waiting(db: Session) -> UUID | None:
    statement = select(Run.id).where(Run.status == "queued").order_by(Run.created_at).limit(1)
    return db.scalar(statement)


def stale_runs(db: Session, queued_seconds: int, limit: int) -> list[tuple[UUID, UUID]]:
    """(tenant, run) pairs that nobody is working on, across all workspaces."""
    rows = db.execute(
        text("select tenant_id, run_id from stale_runs(:seconds, :limit)"),
        {"seconds": queued_seconds, "limit": limit},
    )
    return [(row.tenant_id, row.run_id) for row in rows]
