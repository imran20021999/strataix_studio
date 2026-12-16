"""Account rules for the signed-in user: password and other devices."""

from sqlalchemy.orm import Session

from ..errors import ApiError
from ..models import User
from ..repositories import sessions as sessions_repo
from ..security import hash_password, hash_token, verify_password
from ..tenancy import bind_tenant
from .common import transaction


def change_password(db: Session, user: User, current: str, new: str, token: str) -> None:
    """Replace the password and end the user's sessions on every other device."""
    if not verify_password(current, user.password_hash):
        raise ApiError(400, "WRONG_PASSWORD", "The current password is not right.")
    with transaction(db):
        bind_tenant(db, user.tenant_id)
        user.password_hash = hash_password(new)
        sessions_repo.delete_others(db, user.id, hash_token(token))


def sign_out_others(db: Session, user: User, token: str) -> None:
    with transaction(db):
        bind_tenant(db, user.tenant_id)
        sessions_repo.delete_others(db, user.id, hash_token(token))
