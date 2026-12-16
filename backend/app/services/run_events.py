"""Writing a run's events and reading them back.

An event is always committed first; `notify` then only says that there is something new.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from ..engine.errors import RunInterrupted
from ..repositories import flows as flows_repo
from ..repositories import run_events
from ..tenancy import tenant_sessions

MAX_FIELD_CHARS = 8_000
BATCH = 200
FINISHED = ("succeeded", "failed", "cancelled", "needs_review")

Notify = Callable[[UUID], None]


def clip(value: str) -> str:
    return value if len(value) <= MAX_FIELD_CHARS else value[:MAX_FIELD_CHARS] + "…"


def clip_arguments(arguments: dict[str, Any]) -> dict[str, Any] | str:
    """Tool arguments as they are, unless too large; then their JSON, cut short."""
    text = json.dumps(arguments, ensure_ascii=False, default=str)
    return arguments if len(text) <= MAX_FIELD_CHARS else clip(text)


def record(db: Session, run_id: UUID, owner: str, event_type: str, payload: dict[str, Any]) -> None:
    """Add a worker's event inside the caller's transaction."""
    if run_events.append(db, run_id, event_type, payload, owner) is None:
        raise RunInterrupted("lost_lease")


@dataclass(frozen=True)
class StoredEvent:
    seq: int
    type: str
    payload: dict[str, Any]


@dataclass(frozen=True)
class Batch:
    events: list[StoredEvent]
    # The run had ended before these were read, so nothing more will follow them.
    finished: bool


def read_batch(
    session_factory: Callable[[], Session], tenant_id: UUID, run_id: UUID, after: int
) -> Batch:
    with tenant_sessions(session_factory, tenant_id)() as db:
        # Status first: the final event is committed together with it.
        run = flows_repo.get_run(db, run_id)
        finished = run is None or run.status in FINISHED
        rows = run_events.list_after(db, run_id, after, BATCH)
        return Batch([StoredEvent(r.seq, r.type, r.payload) for r in rows], finished)
