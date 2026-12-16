"""Custom tool persistence."""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from ..models import CustomTool


def list_all(
    db: Session,
    *,
    limit: int,
    cursor: tuple[datetime, UUID] | None = None,
) -> Sequence[CustomTool]:
    statement = select(CustomTool)
    if cursor is not None:
        statement = statement.where(tuple_(CustomTool.updated_at, CustomTool.id) < tuple_(*cursor))
    statement = statement.order_by(CustomTool.updated_at.desc(), CustomTool.id.desc())
    return db.scalars(statement.limit(limit + 1)).all()


def get(db: Session, tool_id: UUID) -> CustomTool | None:
    return db.scalar(select(CustomTool).where(CustomTool.id == tool_id))


def find_by_name(db: Session, name: str) -> CustomTool | None:
    return db.scalar(select(CustomTool).where(CustomTool.name == name))


def create(db: Session, tool: CustomTool) -> CustomTool:
    db.add(tool)
    db.flush()
    db.refresh(tool)
    return tool


def save(db: Session, tool: CustomTool) -> CustomTool:
    db.flush()
    db.refresh(tool)
    return tool


def delete(db: Session, tool: CustomTool) -> None:
    db.delete(tool)
    db.flush()
