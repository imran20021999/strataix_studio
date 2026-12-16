"""The signed-in user's own account. Open to every role."""

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from ..account_schemas import PasswordChange
from ..db import get_db
from ..deps import get_current_user
from ..models import User
from ..security import COOKIE_NAME
from ..services import account as account_service

router = APIRouter(prefix="/account", tags=["account"])


@router.post("/password", status_code=204)
def change_password(
    body: PasswordChange,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    token = request.cookies.get(COOKIE_NAME, "")
    account_service.change_password(db, user, body.current_password, body.new_password, token)
    return Response(status_code=204)


@router.post("/sessions/revoke-others", status_code=204)
def revoke_other_sessions(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    account_service.sign_out_others(db, user, request.cookies.get(COOKIE_NAME, ""))
    return Response(status_code=204)
