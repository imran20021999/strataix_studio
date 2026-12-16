"""Connection routes: HTTP concerns only."""

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user, get_mcp_client, require_manager
from ..models import User
from ..pagination import DEFAULT_LIMIT, MAX_LIMIT
from ..presenters import connection_out, mcp_tool_out
from ..schemas import (
    ConnectionCreate,
    ConnectionEnvelope,
    ConnectionList,
    ConnectionUpdate,
    McpDiscoverOut,
)
from ..services import connections as connections_service
from ..tools import McpClient

router = APIRouter(prefix="/connections", tags=["connections"])


@router.get("", response_model=ConnectionList)
def list_connections(
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    cursor: str | None = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    rows, next_cursor = connections_service.list_connections(db, user, limit, cursor)
    return {"connections": [connection_out(row) for row in rows], "nextCursor": next_cursor}


@router.post("", status_code=201, response_model=ConnectionEnvelope)
def create_connection(
    body: ConnectionCreate,
    user: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> dict:
    return {"connection": connection_out(connections_service.create_connection(db, user, body))}


@router.patch("/{connection_id}", response_model=ConnectionEnvelope)
def update_connection(
    connection_id: str,
    body: ConnectionUpdate,
    user: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> dict:
    row = connections_service.update_connection(db, user, connection_id, body)
    return {"connection": connection_out(row)}


@router.delete("/{connection_id}", status_code=204)
def delete_connection(
    connection_id: str,
    user: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> Response:
    connections_service.delete_connection(db, user, connection_id)
    return Response(status_code=204)


@router.get("/{connection_id}/tools", response_model=McpDiscoverOut)
def list_connection_tools(
    connection_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    client: McpClient = Depends(get_mcp_client),
) -> dict:
    """Connect to a saved MCP server and list the tools it offers."""
    infos = connections_service.list_mcp_tools(db, user, connection_id, client)
    return {"tools": [mcp_tool_out(info) for info in infos]}
