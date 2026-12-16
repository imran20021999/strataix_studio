"""Tenant context for database sessions.

Row-level security shows a transaction only the rows of the tenant named in `app.tenant_id`.
The setting is transaction-local, so a pooled connection never carries it to the next request.
"""

from collections.abc import Callable
from uuid import UUID

from sqlalchemy import Connection, event, text
from sqlalchemy.orm import Session, SessionTransaction

TENANT_KEY = "tenant_id"
_SET_TENANT = text("select set_config('app.tenant_id', :tenant_id, true)")


@event.listens_for(Session, "after_begin")
def _apply_tenant(session: Session, _: SessionTransaction, connection: Connection) -> None:
    tenant_id = session.info.get(TENANT_KEY)
    if tenant_id is not None:
        connection.execute(_SET_TENANT, {"tenant_id": str(tenant_id)})


def bind_tenant(db: Session, tenant_id: UUID) -> None:
    """Scope this session to a tenant, including a transaction already in progress."""
    db.info[TENANT_KEY] = tenant_id
    if db.in_transaction():
        db.execute(_SET_TENANT, {"tenant_id": str(tenant_id)})


def tenant_sessions(factory: Callable[[], Session], tenant_id: UUID) -> Callable[[], Session]:
    """A session factory for work that runs outside a request (tools, indexing)."""

    def create() -> Session:
        db = factory()
        bind_tenant(db, tenant_id)
        return db

    return create
