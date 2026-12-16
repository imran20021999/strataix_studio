"""Authentication rules: signup, login, logout.

HTTP details (cookies, status codes) stay in the route layer.
"""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..errors import ApiError
from ..models import Tenant, User
from ..repositories import sessions as sessions_repo
from ..repositories import users as users_repo
from ..security import (
    SESSION_TTL,
    dummy_hash,
    hash_password,
    hash_token,
    needs_rehash,
    new_session_token,
    verify_password,
)
from ..tenancy import bind_tenant
from .common import transaction

INVALID_CREDENTIALS = "Sign in to continue."


def issue_session(db: Session, user_id: UUID) -> str:
    token = new_session_token()
    expires_at = datetime.now(UTC) + SESSION_TTL
    sessions_repo.create(db, user_id=user_id, token_hash=hash_token(token), expires_at=expires_at)
    return token


def signup(db: Session, email: str, password: str) -> tuple[User, str]:
    """Create an account and return it with a fresh session token."""
    if users_repo.get_by_email(db, email) is not None:
        raise ApiError(409, "EMAIL_TAKEN", "An account with that email already exists.")

    tenant = Tenant(id=uuid4(), name=email.split("@")[0][:120])
    user = User(id=uuid4(), tenant_id=tenant.id, email=email, password_hash=hash_password(password))
    token = ""
    try:
        with transaction(db):
            bind_tenant(db, tenant.id)
            users_repo.create_tenant(db, tenant)
            users_repo.create(db, user)
            token = issue_session(db, user.id)
    except IntegrityError:
        raise ApiError(409, "EMAIL_TAKEN", "An account with that email already exists.") from None

    return user, token


def login(db: Session, email: str, password: str, previous_token: str | None) -> tuple[User, str]:
    """Verify credentials, rotate any presented session, and issue a new one."""
    user = users_repo.get_by_email(db, email)

    if user is None:
        # Same work as a real verification so timing does not reveal the account.
        verify_password(password, dummy_hash())
        raise ApiError(401, "UNAUTHENTICATED", INVALID_CREDENTIALS)

    if not verify_password(password, user.password_hash):
        raise ApiError(401, "UNAUTHENTICATED", INVALID_CREDENTIALS)

    with transaction(db):
        bind_tenant(db, user.tenant_id)
        if needs_rehash(user.password_hash):
            user.password_hash = hash_password(password)
        if previous_token:
            sessions_repo.delete_by_token_hash(db, hash_token(previous_token))
        sessions_repo.delete_expired(db)
        token = issue_session(db, user.id)

    return user, token


def logout(db: Session, token: str | None) -> None:
    """Invalidate the presented session, if any. Idempotent."""
    if token:
        with transaction(db):
            sessions_repo.delete_by_token_hash(db, hash_token(token))


def workspace_name(db: Session, user: User) -> str:
    return users_repo.tenant_name(db, user.tenant_id)
