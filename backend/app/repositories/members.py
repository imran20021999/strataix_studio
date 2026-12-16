"""Members and invitations of a workspace. Row-level security scopes every query."""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from ..models import Invite, User

# Tables whose `user_id` means "created by". Removing a member hands these rows on.
CREATED_BY_TABLES = (
    "agents",
    "workflows",
    "custom_tools",
    "knowledge_documents",
    "workflow_runs",
    "runs",
)


def list_members(db: Session) -> Sequence[User]:
    return db.scalars(select(User).order_by(User.created_at, User.id)).all()


def get_member(db: Session, user_id: UUID) -> User | None:
    return db.get(User, user_id)


def count_owners(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(User).where(User.role == "owner")) or 0


def reassign_created_by(db: Session, from_user: UUID, to_user: UUID) -> None:
    for table in CREATED_BY_TABLES:
        db.execute(
            text(f"UPDATE {table} SET user_id = :to_user WHERE user_id = :from_user"),
            {"to_user": to_user, "from_user": from_user},
        )


def delete_user(db: Session, user: User) -> None:
    db.delete(user)
    db.flush()


def find_invite_by_token(db: Session, token_hash: str) -> Invite | None:
    """Looks across workspaces: the person following a link has no workspace yet."""
    lookup = text("SELECT * FROM auth_find_invite(:token_hash)").bindparams(token_hash=token_hash)
    return db.scalar(select(Invite).from_statement(lookup))


def list_pending(db: Session, now: datetime) -> Sequence[Invite]:
    statement = (
        select(Invite)
        .where(Invite.accepted_at.is_(None), Invite.expires_at > now)
        .order_by(Invite.created_at.desc())
    )
    return db.scalars(statement).all()


def get_invite(db: Session, invite_id: UUID) -> Invite | None:
    return db.get(Invite, invite_id)


def remove_pending_for_email(db: Session, email: str) -> None:
    db.execute(delete(Invite).where(Invite.email == email, Invite.accepted_at.is_(None)))


def add_invite(db: Session, invite: Invite) -> Invite:
    db.add(invite)
    db.flush()
    db.refresh(invite)
    return invite


def delete_invite(db: Session, invite: Invite) -> None:
    db.delete(invite)
    db.flush()
