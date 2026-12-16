"""The tool call ledger. Row-level security scopes it to the tenant."""

from uuid import UUID

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..models import ToolCall

Key = tuple[UUID, str, str]  # run, node, call


def start(db: Session, key: Key, tool_name: str) -> bool:
    """Record that a call is about to be made; False when it was recorded before."""
    run_id, node_id, call_id = key
    statement = (
        insert(ToolCall)
        .values(run_id=run_id, node_id=node_id, call_id=call_id, tool_name=tool_name)
        .on_conflict_do_nothing()
        .returning(ToolCall.run_id)
    )
    return db.execute(statement).first() is not None


def get(db: Session, key: Key) -> ToolCall | None:
    return db.get(ToolCall, key)


def finish(db: Session, key: Key, *, status: str, result: str) -> None:
    run_id, node_id, call_id = key
    db.execute(
        update(ToolCall)
        .where(ToolCall.run_id == run_id, ToolCall.node_id == node_id, ToolCall.call_id == call_id)
        .values(status=status, result=result)
    )
