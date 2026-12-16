"""The workspace: readable by every role, renamed by owners."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..account_schemas import WorkspaceEnvelope, WorkspacePatch
from ..config import Settings, get_settings
from ..db import get_db
from ..deps import get_current_user, require_manager
from ..models import User
from ..services import workspace as workspace_service

router = APIRouter(prefix="/workspace", tags=["workspace"])


@router.get("", response_model=WorkspaceEnvelope)
def get_workspace(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    return {"workspace": workspace_service.describe(db, user, settings)}


@router.patch("", response_model=WorkspaceEnvelope)
def rename_workspace(
    body: WorkspacePatch,
    user: User = Depends(require_manager),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    return {"workspace": workspace_service.rename(db, user, body.name, settings)}
