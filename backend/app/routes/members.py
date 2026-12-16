"""Members and invitations. Managing them is owner-only; following an invite link is public."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..cookies import set_session_cookie
from ..db import get_db
from ..deps import require_manager
from ..member_schemas import (
    AcceptInvite,
    InviteCreate,
    InviteCreatedEnvelope,
    InviteList,
    InviteOut,
    InvitePreviewEnvelope,
    MemberList,
    MemberOut,
    RolePatch,
)
from ..models import User
from ..presenters import user_out
from ..schemas import UserEnvelope
from ..services import auth as auth_service
from ..services import members as members_service

router = APIRouter(tags=["members"])


@router.get("/members", response_model=MemberList)
def list_members(user: User = Depends(require_manager), db: Session = Depends(get_db)) -> dict:
    return {"members": [MemberOut.model_validate(m) for m in members_service.list_members(db)]}


@router.patch("/members/{member_id}", response_model=MemberOut)
def change_role(
    member_id: str,
    body: RolePatch,
    user: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> MemberOut:
    return MemberOut.model_validate(members_service.change_role(db, member_id, body.role))


@router.delete("/members/{member_id}", status_code=204)
def remove_member(
    member_id: str, user: User = Depends(require_manager), db: Session = Depends(get_db)
) -> Response:
    members_service.remove_member(db, user, member_id)
    return Response(status_code=204)


@router.get("/invites", response_model=InviteList)
def list_invites(user: User = Depends(require_manager), db: Session = Depends(get_db)) -> dict:
    return {"invites": [InviteOut.model_validate(i) for i in members_service.list_invites(db)]}


@router.post("/invites", status_code=201, response_model=InviteCreatedEnvelope)
def create_invite(
    body: InviteCreate, user: User = Depends(require_manager), db: Session = Depends(get_db)
) -> dict:
    invite, token = members_service.create_invite(db, user, body)
    return {"invite": {**InviteOut.model_validate(invite).model_dump(), "token": token}}


@router.delete("/invites/{invite_id}", status_code=204)
def revoke_invite(
    invite_id: str, user: User = Depends(require_manager), db: Session = Depends(get_db)
) -> Response:
    members_service.revoke_invite(db, invite_id)
    return Response(status_code=204)


@router.get("/invite-links/{token}", response_model=InvitePreviewEnvelope)
def preview_invite(token: str, db: Session = Depends(get_db)) -> dict:
    invite, workspace = members_service.preview_invite(db, token)
    return {"invite": {"email": invite.email, "role": invite.role, "workspaceName": workspace}}


@router.post("/invite-links/{token}/accept", status_code=201, response_model=UserEnvelope)
def accept_invite(
    token: str,
    body: AcceptInvite,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    user, session_token = members_service.accept_invite(db, token, body.password)
    set_session_cookie(response, session_token, settings.secure_cookies)
    return {"user": user_out(user, auth_service.workspace_name(db, user))}
