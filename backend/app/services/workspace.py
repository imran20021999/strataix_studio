"""The workspace a user belongs to: its name and the limits that apply to it."""

from sqlalchemy.orm import Session

from ..config import Settings
from ..models import User
from ..repositories import users as users_repo
from ..tenancy import bind_tenant
from .common import transaction


def describe(db: Session, user: User, settings: Settings) -> dict:
    return {
        "name": users_repo.tenant_name(db, user.tenant_id),
        "max_concurrent_runs": users_repo.max_concurrent_runs(db, user.tenant_id),
        "member_count": users_repo.count_users(db),
        "limits": {
            "steps": settings.run_max_steps,
            "seconds": settings.run_timeout_seconds,
            "tokens": settings.run_max_tokens,
        },
    }


def rename(db: Session, user: User, name: str, settings: Settings) -> dict:
    with transaction(db):
        bind_tenant(db, user.tenant_id)
        users_repo.rename_tenant(db, user.tenant_id, name)
    bind_tenant(db, user.tenant_id)
    return describe(db, user, settings)
