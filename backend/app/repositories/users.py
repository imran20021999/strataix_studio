"""Database access for users. Queries only — no business rules."""

from uuid import UUID

from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from ..models import Tenant, User


def get_by_email(db: Session, email: str) -> User | None:
    """Case-insensitive lookup by email, before any tenant is known."""
    lookup = text("SELECT * FROM auth_find_user_by_email(:email)").bindparams(email=email)
    return db.scalar(select(User).from_statement(lookup))


def get_by_id(db: Session, user_id: UUID) -> User | None:
    return db.get(User, user_id)


def create_tenant(db: Session, tenant: Tenant) -> None:
    db.add(tenant)
    db.flush()


def create(db: Session, user: User) -> User:
    """Insert and flush; the service owns the commit."""
    db.add(user)
    db.flush()
    db.refresh(user)
    return user


def tenant_name(db: Session, tenant_id: UUID) -> str:
    return db.scalar(select(Tenant.name).where(Tenant.id == tenant_id)) or ""


def rename_tenant(db: Session, tenant_id: UUID, name: str) -> None:
    db.execute(update(Tenant).where(Tenant.id == tenant_id).values(name=name))


def max_concurrent_runs(db: Session, tenant_id: UUID) -> int:
    return db.scalar(select(Tenant.max_concurrent_runs).where(Tenant.id == tenant_id)) or 0


def count_users(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(User)) or 0
