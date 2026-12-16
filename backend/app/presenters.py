"""ORM rows to API response schemas (camelCase via Pydantic aliases)."""

from typing import Any
from uuid import UUID

from .crypto import SECRET_MASK
from .flow_schemas import FlowRunItem, FlowRunOut, FlowVersionOut
from .models import (
    Agent,
    Connection,
    CustomTool,
    FlowVersion,
    KnowledgeDocument,
    Run,
    User,
    Workflow,
)
from .schemas import (
    AgentOut,
    ConnectionOut,
    CustomToolOut,
    DocumentOut,
    ToolParam,
    UserOut,
    WorkflowOut,
)
from .tools import McpToolInfo


def user_out(user: User, workspace_name: str = "") -> UserOut:
    return UserOut(id=user.id, email=user.email, role=user.role, workspace_name=workspace_name)


def agent_out(agent: Agent) -> AgentOut:
    return AgentOut(
        id=agent.id,
        name=agent.name,
        description=agent.description,
        provider=agent.provider,
        model=agent.model,
        system_prompt=agent.system_prompt,
        temperature=float(agent.temperature),
        max_tokens=agent.max_tokens,
        tools=list(agent.tools or []),
        version=agent.version,
        created_at=agent.created_at,
        updated_at=agent.updated_at,
    )


def custom_tool_out(tool: CustomTool) -> CustomToolOut:
    raw = tool.parameters if isinstance(tool.parameters, list) else []
    return CustomToolOut(
        id=tool.id,
        kind=tool.kind,
        agent_id=_config_uuid(tool, "agentId"),
        connection_id=_config_uuid(tool, "connectionId"),
        name=tool.name,
        description=tool.description,
        url_template=tool.url_template,
        parameters=[ToolParam.model_validate(item) for item in raw],
        method=tool.method,
        headers={name: SECRET_MASK for name in tool.header_names or []},
        body=dict(tool.body or {}),
        version=tool.version,
        created_at=tool.created_at,
        updated_at=tool.updated_at,
    )


def connection_out(connection: Connection) -> ConnectionOut:
    return ConnectionOut(
        id=connection.id,
        kind=connection.kind,
        name=connection.name,
        provider=connection.provider,
        url=connection.url,
        secret_hint=connection.secret_hint,
        header_names=list(connection.header_names or []),
        created_at=connection.created_at,
        updated_at=connection.updated_at,
    )


def _config_uuid(tool: CustomTool, key: str) -> UUID | None:
    raw = (tool.config or {}).get(key)
    try:
        return UUID(str(raw)) if raw else None
    except ValueError:
        return None


def document_out(document: KnowledgeDocument) -> DocumentOut:
    return DocumentOut(
        id=document.id,
        source=document.source,
        name=document.name,
        mime=document.mime,
        size_bytes=document.size_bytes,
        status=document.status,
        error=document.error,
        chunk_count=document.chunk_count,
        created_at=document.created_at,
    )


def workflow_out(workflow: Workflow) -> WorkflowOut:
    graph: dict[str, Any] = workflow.graph if isinstance(workflow.graph, dict) else {}
    raw_nodes = graph.get("nodes")
    nodes = raw_nodes if isinstance(raw_nodes, list) else []
    return WorkflowOut(
        id=workflow.id,
        name=workflow.name,
        description=workflow.description,
        graph=graph,
        node_count=len(nodes),
        version=workflow.version,
        created_at=workflow.created_at,
        updated_at=workflow.updated_at,
    )


def flow_version_out(version: FlowVersion) -> FlowVersionOut:
    return FlowVersionOut(id=version.id, version=version.version, created_at=version.created_at)


def flow_run_out(run: Run) -> FlowRunOut:
    return FlowRunOut(
        id=run.id,
        flow_version_id=run.flow_version_id,
        status=run.status,
        input=run.input,
        output=run.output,
        error=run.error,
        tokens_in=run.tokens_in,
        tokens_out=run.tokens_out,
        cancel_requested=run.cancel_requested,
        created_at=run.created_at,
        updated_at=run.updated_at,
    )


def flow_run_item(run: Run, version: int) -> FlowRunItem:
    return FlowRunItem(**flow_run_out(run).model_dump(), version=version)


def mcp_tool_out(info: McpToolInfo) -> dict[str, Any]:
    """A server's tool with its arguments, read from the JSON schema it publishes."""
    properties = info.input_schema.get("properties")
    required = info.input_schema.get("required")
    named = properties if isinstance(properties, dict) else {}
    must = set(required) if isinstance(required, list) else set()
    arguments = [
        {
            "name": name,
            "type": _argument_type(spec),
            "required": name in must,
            "description": str(spec.get("description", "")) if isinstance(spec, dict) else "",
        }
        for name, spec in named.items()
    ]
    return {"name": info.name, "description": info.description, "arguments": arguments}


def _argument_type(spec: object) -> str:
    kind = spec.get("type") if isinstance(spec, dict) else None
    if isinstance(kind, list):
        kind = next((item for item in kind if item != "null"), None)
    return kind if isinstance(kind, str) else "string"
