"""Custom tool routes: HTTP concerns only."""

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user, require_builder
from ..models import User
from ..pagination import DEFAULT_LIMIT, MAX_LIMIT
from ..presenters import custom_tool_out
from ..schemas import (
    CustomToolCreate,
    CustomToolEnvelope,
    CustomToolList,
    CustomToolUpdate,
)
from ..services import custom_tools as tools_service

router = APIRouter(prefix="/tools", tags=["tools"])


@router.get("", response_model=CustomToolList)
def list_tools(
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    cursor: str | None = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    tools, next_cursor = tools_service.list_tools(db, user, limit, cursor)
    return {"tools": [custom_tool_out(tool) for tool in tools], "nextCursor": next_cursor}


@router.post("", status_code=201, response_model=CustomToolEnvelope)
def create_tool(
    body: CustomToolCreate,
    user: User = Depends(require_builder),
    db: Session = Depends(get_db),
) -> dict:
    return {"tool": custom_tool_out(tools_service.create_tool(db, user, body))}


@router.get("/{tool_id}", response_model=CustomToolEnvelope)
def get_tool(
    tool_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return {"tool": custom_tool_out(tools_service.get_tool(db, user, tool_id))}


@router.patch("/{tool_id}", response_model=CustomToolEnvelope)
def update_tool(
    tool_id: str,
    body: CustomToolUpdate,
    user: User = Depends(require_builder),
    db: Session = Depends(get_db),
) -> dict:
    return {"tool": custom_tool_out(tools_service.update_tool(db, user, tool_id, body))}


@router.delete("/{tool_id}", status_code=204)
def delete_tool(
    tool_id: str,
    user: User = Depends(require_builder),
    db: Session = Depends(get_db),
) -> Response:
    tools_service.delete_tool(db, user, tool_id)
    return Response(status_code=204)
