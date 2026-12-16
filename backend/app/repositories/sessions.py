"""Session persistence. Tokens are stored only as SHA-256 hashes."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from ..models import SessionRecord, User


def create(db: Session, *, user_id: UUID, token_hash: str, expires_at: datetime) -> None:
    db.add(
        SessionRecord(
            id=uuid4(),
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
    )
    db.flush()


def find_user(db: Session, token_hash: str) -> User | None:
    """The owner of a live session. Runs before the tenant is known."""
    lookup = text("SELECT * FROM auth_find_session_user(:token_hash)").bindparams(
        token_hash=token_hash
    )
    return db.scalar(select(User).from_statement(lookup))


def delete_by_token_hash(db: Session, token_hash: str) -> None:
    db.execute(text("SELECT auth_delete_session(:token_hash)"), {"token_hash": token_hash})


def delete_expired(db: Session) -> None:
    db.execute(text("SELECT auth_delete_expired_sessions()"))


def delete_others(db: Session, user_id: UUID, keep_token_hash: str) -> None:
    """End every session of the user except the one presented."""
    db.execute(
        delete(SessionRecord).where(
            SessionRecord.user_id == user_id, SessionRecord.token_hash != keep_token_hash
        )
    )
