"""Authentication routes: HTTP concerns only."""

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..cookies import clear_session_cookie, set_session_cookie
from ..db import get_db
from ..deps import get_current_user
from ..models import User
from ..presenters import user_out
from ..schemas import LoginRequest, SignupRequest, UserEnvelope
from ..security import COOKIE_NAME
from ..services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/signup", status_code=201, response_model=UserEnvelope)
def signup(
    body: SignupRequest,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    user, token = auth_service.signup(db, body.email, body.password)
    set_session_cookie(response, token, settings.secure_cookies)
    return {"user": user_out(user, auth_service.workspace_name(db, user))}


@router.post("/login", response_model=UserEnvelope)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    user, token = auth_service.login(
        db, body.email, body.password, request.cookies.get(COOKIE_NAME)
    )
    set_session_cookie(response, token, settings.secure_cookies)
    return {"user": user_out(user, auth_service.workspace_name(db, user))}


@router.post("/logout", status_code=204)
def logout(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    auth_service.logout(db, request.cookies.get(COOKIE_NAME))
    response = Response(status_code=204)
    clear_session_cookie(response, settings.secure_cookies)
    return response


@router.get("/me", response_model=UserEnvelope)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return {"user": user_out(user, auth_service.workspace_name(db, user))}
