"""Connection persistence. Row-level security scopes these; the tenant filter is a second layer."""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from ..models import Connection, CustomTool


def list_for_tenant(
    db: Session,
    tenant_id: UUID,
    *,
    limit: int,
    cursor: tuple[datetime, UUID] | None = None,
) -> Sequence[Connection]:
    statement = select(Connection).where(Connection.tenant_id == tenant_id)
    if cursor is not None:
        statement = statement.where(tuple_(Connection.updated_at, Connection.id) < tuple_(*cursor))
    statement = statement.order_by(Connection.updated_at.desc(), Connection.id.desc())
    return db.scalars(statement.limit(limit + 1)).all()


def get(db: Session, connection_id: UUID, tenant_id: UUID) -> Connection | None:
    return db.scalar(
        select(Connection).where(Connection.id == connection_id, Connection.tenant_id == tenant_id)
    )


def llm_connections(db: Session, tenant_id: UUID) -> Sequence[Connection]:
    return db.scalars(
        select(Connection).where(Connection.tenant_id == tenant_id, Connection.kind == "llm")
    ).all()


def find_by_name(db: Session, tenant_id: UUID, kind: str, name: str) -> Connection | None:
    return db.scalar(
        select(Connection).where(
            Connection.tenant_id == tenant_id, Connection.kind == kind, Connection.name == name
        )
    )


def is_used_by_tool(db: Session, tenant_id: UUID, connection_id: UUID) -> bool:
    statement = select(CustomTool.id).where(
        CustomTool.tenant_id == tenant_id,
        CustomTool.config["connectionId"].astext == str(connection_id),
    )
    return db.scalar(statement.limit(1)) is not None


def save(db: Session, connection: Connection) -> Connection:
    db.add(connection)
    db.flush()
    db.refresh(connection)
    return connection


def delete(db: Session, connection: Connection) -> None:
    db.delete(connection)
    db.flush()
