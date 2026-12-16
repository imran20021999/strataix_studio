"""Custom tool business rules: ownership, validation, versioned edits."""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from ..errors import ApiError
from ..models import CustomTool, User
from ..pagination import DEFAULT_LIMIT, build_page, decode_cursor
from ..repositories import agents as agents_repo
from ..repositories import connections as connections_repo
from ..repositories import custom_tools as tools_repo
from ..schemas import CUSTOM_TOOL_PREFIX, CustomToolCreate, CustomToolUpdate, ToolParam
from ..tools import AgentSpec, KnowledgeSpec, McpSpec
from ..tools.custom_http import CustomHttpSpec, ToolParamSpec, definition_problems
from . import connections as connections_service
from . import secret_headers
from .common import parse_uuid, transaction


def list_tools(
    db: Session, user: User, limit: int = DEFAULT_LIMIT, cursor: str | None = None
) -> tuple[list[CustomTool], str | None]:
    rows = tools_repo.list_all(db, limit=limit, cursor=decode_cursor(cursor) if cursor else None)
    return build_page(rows, limit, lambda tool: (tool.updated_at, tool.id))


def get_tool(db: Session, user: User, tool_id: str) -> CustomTool:
    tool = tools_repo.get(db, parse_uuid(tool_id))
    if tool is None:
        raise ApiError(404, "NOT_FOUND", "Not found.")
    return tool


def create_tool(db: Session, user: User, body: CustomToolCreate) -> CustomTool:
    _ensure_name_free(db, user, body.name, current_id=None)
    is_http = body.kind == "http"
    headers = secret_headers.merge({}, body.headers, may_keep=False) if is_http else {}
    tool = CustomTool(
        id=uuid4(),
        tenant_id=user.tenant_id,
        user_id=user.id,
        kind=body.kind,
        name=body.name,
        description=body.description,
        url_template=body.url_template if is_http else "",
        parameters=_params_to_storage(body.parameters) if is_http else [],
        method=body.method if is_http else "GET",
        body=dict(body.body) if is_http else {},
        config=_kind_config(db, user, body),
    )
    _set_headers(tool, headers)
    _ensure_definition(tool, headers)
    with transaction(db):
        return tools_repo.create(db, tool)


def update_tool(db: Session, user: User, tool_id: str, body: CustomToolUpdate) -> CustomTool:
    tool = get_tool(db, user, tool_id)
    if body.version != tool.version:
        raise ApiError(
            409, "VERSION_CONFLICT", "This tool was changed elsewhere. Reload and try again."
        )
    if body.kind is not None and body.kind != tool.kind:
        raise ApiError(
            400,
            "VALIDATION_ERROR",
            "Check the highlighted fields.",
            {"kind": "A tool's kind cannot be changed."},
        )
    if body.name is not None:
        _ensure_name_free(db, user, body.name, current_id=tool.id)
        tool.name = body.name
    if body.description is not None:
        tool.description = body.description
    headers = _headers_of(tool) if secret_headers.needs_stored(body.headers) else {}
    if tool.kind == "http":
        headers = _apply_http_fields(tool, body, headers)
    elif tool.kind == "agent" and body.agent_id is not None:
        tool.config = _agent_config(db, user, body.agent_id)
    elif tool.kind == "mcp" and body.connection_id is not None:
        tool.config = _mcp_config(db, user, body.connection_id)
    _ensure_definition(tool, headers)
    tool.version += 1
    tool.updated_at = datetime.now(UTC)
    with transaction(db):
        return tools_repo.save(db, tool)


def _apply_http_fields(
    tool: CustomTool, body: CustomToolUpdate, stored: dict[str, str]
) -> dict[str, str]:
    """Apply an edit and return the headers the tool now has."""
    moved = body.url_template is not None and _origin(body.url_template) != _origin(
        tool.url_template
    )
    # A saved header must never follow the URL to another host without being typed again.
    if moved and stored and body.headers is None:
        raise secret_headers.reenter("Enter the header values again for the new host.")
    if body.parameters is not None:
        tool.parameters = _params_to_storage(body.parameters)
    if body.url_template is not None:
        tool.url_template = body.url_template
    if body.method is not None:
        tool.method = body.method
    if body.body is not None:
        tool.body = dict(body.body)
    if body.headers is None:
        return stored
    headers = secret_headers.merge(stored, body.headers, may_keep=not moved)
    _set_headers(tool, headers)
    return headers


def _origin(url_template: str) -> tuple[str, str]:
    parts = urlsplit(url_template)
    return parts.scheme.lower(), parts.netloc.lower()


def _set_headers(tool: CustomTool, headers: dict[str, str]) -> None:
    tool.headers_encrypted = (
        secret_headers.seal(headers, tenant_id=tool.tenant_id, row_id=tool.id) if headers else None
    )
    tool.header_names = sorted(headers)


def _headers_of(tool: CustomTool) -> dict[str, str]:
    return secret_headers.open_headers(
        tool.headers_encrypted, tenant_id=tool.tenant_id, row_id=tool.id
    )


def _kind_config(db: Session, user: User, body: CustomToolCreate) -> dict[str, Any]:
    if body.kind == "agent":
        return _agent_config(db, user, body.agent_id)
    if body.kind == "mcp":
        return _mcp_config(db, user, body.connection_id)
    return {}


def _mcp_config(db: Session, user: User, connection_id: UUID | None) -> dict[str, Any]:
    """The server must be one of the workspace's MCP connections."""
    found = None
    if connection_id is not None:
        found = connections_repo.get(db, connection_id, user.tenant_id)
    if found is None or found.kind != "mcp":
        raise ApiError(
            400,
            "VALIDATION_ERROR",
            "Check the highlighted fields.",
            {"connection_id": "Choose an MCP connection."},
        )
    return {"connectionId": str(found.id)}


def _agent_config(db: Session, user: User, agent_id: UUID | None) -> dict[str, Any]:
    """The target must be one of the user's own agents."""
    problem = None
    if agent_id is None:
        problem = "Choose an agent."
    elif agents_repo.get(db, agent_id) is None:
        problem = "Unknown agent."
    if problem is not None or agent_id is None:
        raise ApiError(
            400, "VALIDATION_ERROR", "Check the highlighted fields.", {"agent_id": problem or ""}
        )
    return {"agentId": str(agent_id)}


def delete_tool(db: Session, user: User, tool_id: str) -> None:
    tool = get_tool(db, user, tool_id)
    with transaction(db):
        tools_repo.delete(db, tool)


def check_refs(db: Session, user: User, refs: Sequence[str]) -> None:
    """Every custom reference in an agent must be one of this user's tools."""
    for ref in refs:
        if not ref.startswith(CUSTOM_TOOL_PREFIX):
            continue
        tool_id = parse_uuid(ref[len(CUSTOM_TOOL_PREFIX) :])
        if tools_repo.get(db, tool_id) is None:
            raise ApiError(
                400,
                "VALIDATION_ERROR",
                "Check the highlighted fields.",
                {"tools": f"Unknown tool: {ref}"},
            )


def load_specs(
    db: Session, user: User, refs: Sequence[str]
) -> tuple[CustomHttpSpec | KnowledgeSpec | AgentSpec | McpSpec, ...]:
    """Saved custom tools an agent references, for a live run. Missing ones are skipped."""
    specs: list[CustomHttpSpec | KnowledgeSpec | AgentSpec | McpSpec] = []
    for ref in refs:
        if not ref.startswith(CUSTOM_TOOL_PREFIX):
            continue
        try:
            tool_id = UUID(ref[len(CUSTOM_TOOL_PREFIX) :])
        except ValueError:
            continue
        tool = tools_repo.get(db, tool_id)
        if tool is None:
            continue
        spec = to_spec(db, user, tool)
        if spec is not None:
            specs.append(spec)
    return tuple(specs)


def to_spec(
    db: Session, user: User, tool: CustomTool
) -> CustomHttpSpec | KnowledgeSpec | AgentSpec | McpSpec | None:
    """The tool as a run needs it; None when the connection behind it is gone."""
    if tool.kind == "mcp":
        connection_id = str((tool.config or {}).get("connectionId", ""))
        server = connections_service.mcp_server(db, user, connection_id)
        if server is None:
            return None
        return McpSpec(
            id=str(tool.id),
            name=tool.name,
            description=tool.description,
            server_url=server.url,
            headers=dict(server.headers),
        )
    if tool.kind == "agent":
        return AgentSpec(
            id=str(tool.id),
            name=tool.name,
            description=tool.description,
            user_id=str(tool.user_id),
            agent_id=str((tool.config or {}).get("agentId", "")),
        )
    if tool.kind == "knowledge":
        return KnowledgeSpec(id=str(tool.id), name=tool.name, description=tool.description)
    return _http_spec(tool, _headers_of(tool))


def _http_spec(tool: CustomTool, headers: dict[str, str]) -> CustomHttpSpec:
    return CustomHttpSpec(
        id=str(tool.id),
        name=tool.name,
        description=tool.description,
        url_template=tool.url_template,
        parameters=tuple(_params_from_storage(tool.parameters)),
        method=tool.method,
        headers=headers,
        body=_body_from_storage(tool.body),
    )


def _ensure_name_free(db: Session, user: User, name: str, current_id: UUID | None) -> None:
    existing = tools_repo.find_by_name(db, name)
    if existing is not None and existing.id != current_id:
        raise ApiError(
            409, "NAME_TAKEN", "You already have a tool with this name.", {"name": "Already used."}
        )


def _ensure_definition(tool: CustomTool, headers: dict[str, str]) -> None:
    if tool.kind != "http":
        return
    problems = definition_problems(_http_spec(tool, headers))
    if problems:
        raise ApiError(400, "VALIDATION_ERROR", "Check the highlighted fields.", problems)


def _params_to_storage(params: Sequence[ToolParam]) -> list[dict[str, object]]:
    return [param.model_dump() for param in params]


def _params_from_storage(raw: object) -> list[ToolParamSpec]:
    if not isinstance(raw, list):
        return []
    return [
        ToolParamSpec(
            name=str(item.get("name", "")),
            type=str(item.get("type", "string")),
            description=str(item.get("description", "")),
            required=bool(item.get("required", False)),
        )
        for item in raw
        if isinstance(item, dict)
    ]


def _body_from_storage(raw: object) -> dict[str, Any]:
    return dict(raw) if isinstance(raw, dict) else {}
