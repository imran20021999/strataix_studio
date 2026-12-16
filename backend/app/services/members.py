"""Members and invitations: who is in a workspace and how they get there."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..errors import ApiError
from ..member_schemas import InviteCreate
from ..models import Invite, User
from ..repositories import members as members_repo
from ..repositories import users as users_repo
from ..security import hash_password, hash_token, new_session_token
from ..tenancy import bind_tenant
from . import auth as auth_service
from .common import parse_uuid, transaction

INVITE_TTL = timedelta(days=7)
BAD_LINK = "This invite link is not valid."


def list_members(db: Session) -> list[User]:
    return list(members_repo.list_members(db))


def _member(db: Session, member_id: str) -> User:
    member = members_repo.get_member(db, parse_uuid(member_id))
    if member is None:
        raise ApiError(404, "NOT_FOUND", "Member not found.")
    return member


def _keep_an_owner(db: Session, member: User) -> None:
    if member.role == "owner" and members_repo.count_owners(db) <= 1:
        raise ApiError(409, "LAST_OWNER", "A workspace needs at least one owner.")


def change_role(db: Session, member_id: str, role: str) -> User:
    member = _member(db, member_id)
    if member.role != role:
        _keep_an_owner(db, member)
        with transaction(db):
            member.role = role
            db.flush()
    return member


def remove_member(db: Session, owner: User, member_id: str) -> None:
    member = _member(db, member_id)
    if member.id == owner.id:
        raise ApiError(409, "CANNOT_REMOVE_SELF", "You cannot remove yourself.")
    _keep_an_owner(db, member)
    with transaction(db):
        members_repo.reassign_created_by(db, member.id, owner.id)
        members_repo.delete_user(db, member)


def list_invites(db: Session) -> list[Invite]:
    return list(members_repo.list_pending(db, datetime.now(UTC)))


def create_invite(db: Session, owner: User, body: InviteCreate) -> tuple[Invite, str]:
    """Returns the invite and its token, which is never stored."""
    if users_repo.get_by_email(db, body.email) is not None:
        raise ApiError(409, "EMAIL_TAKEN", "That email already has an account.")
    token = new_session_token()
    invite = Invite(
        id=uuid4(),
        email=body.email,
        role=body.role,
        token_hash=hash_token(token),
        created_by=owner.id,
        expires_at=datetime.now(UTC) + INVITE_TTL,
    )
    with transaction(db):
        members_repo.remove_pending_for_email(db, body.email)
        members_repo.add_invite(db, invite)
    return invite, token


def revoke_invite(db: Session, invite_id: str) -> None:
    invite = members_repo.get_invite(db, parse_uuid(invite_id))
    if invite is None or invite.accepted_at is not None:
        raise ApiError(404, "NOT_FOUND", "Invite not found.")
    with transaction(db):
        members_repo.delete_invite(db, invite)


def _usable_invite(db: Session, token: str) -> Invite:
    invite = members_repo.find_invite_by_token(db, hash_token(token))
    if invite is None or invite.accepted_at is not None or invite.expires_at <= datetime.now(UTC):
        raise ApiError(404, "INVALID_INVITE", BAD_LINK)
    return invite


def preview_invite(db: Session, token: str) -> tuple[Invite, str]:
    invite = _usable_invite(db, token)
    bind_tenant(db, invite.tenant_id)
    return invite, users_repo.tenant_name(db, invite.tenant_id)


def accept_invite(db: Session, token: str, password: str) -> tuple[User, str]:
    """Create the invitee's account in the inviting workspace and sign them in."""
    invite = _usable_invite(db, token)
    if users_repo.get_by_email(db, invite.email) is not None:
        raise ApiError(409, "EMAIL_TAKEN", "An account with that email already exists.")
    user = User(
        id=uuid4(),
        tenant_id=invite.tenant_id,
        email=invite.email,
        password_hash=hash_password(password),
        role=invite.role,
    )
    try:
        with transaction(db):
            bind_tenant(db, invite.tenant_id)
            invite.accepted_at = datetime.now(UTC)
            users_repo.create(db, user)
            session_token = auth_service.issue_session(db, user.id)
    except IntegrityError:
        raise ApiError(409, "EMAIL_TAKEN", "An account with that email already exists.") from None
    return user, session_token
