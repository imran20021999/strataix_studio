"""Publishing a flow: validate it, check what it refers to, and freeze each agent step."""

from uuid import uuid4

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..engine.spec import (
    AgentNode,
    Flow,
    FlowVersionSpec,
    InlineAgentConfig,
    McpToolNode,
    ResolvedAgent,
    SavedAgentConfig,
)
from ..errors import ApiError
from ..models import Connection, FlowVersion, User
from ..repositories import flows as flows_repo
from . import agents as agents_service
from . import connections as connections_service
from .common import transaction
from .workflows import get_workflow


def parse_flow(document: object) -> Flow:
    try:
        return Flow.model_validate(document)
    except ValidationError as exc:
        error = exc.errors()[0]
        where = ".".join(str(part) for part in error["loc"])
        message = error["msg"].removeprefix("Value error, ")
        raise _invalid(f"{where}: {message}" if where else message) from None


def publish_version(db: Session, user: User, workflow_id: str, document: object) -> FlowVersion:
    """Store the next version of a flow that belongs to this user."""
    workflow = get_workflow(db, user, workflow_id)
    flow = parse_flow(document)
    agents = {
        node.id: _resolve(db, user, node.config)
        for node in flow.nodes
        if isinstance(node, AgentNode)
    }
    for node in flow.nodes:
        if isinstance(node, McpToolNode):
            _connection(db, user, str(node.config.connection_id), "mcp")
    spec = FlowVersionSpec(flow=flow, agents=agents)
    version = FlowVersion(
        id=uuid4(),
        workflow_id=workflow.id,
        version=flows_repo.latest_version(db, workflow.id) + 1,
        spec_json=spec.model_dump(mode="json"),
    )
    try:
        with transaction(db):
            return flows_repo.add(db, version)
    except IntegrityError:
        raise ApiError(409, "VERSION_CONFLICT", "This flow was published elsewhere.") from None


def latest_published(db: Session, user: User, workflow_id: str) -> FlowVersion | None:
    """The newest published version of a flow that belongs to this user."""
    workflow = get_workflow(db, user, workflow_id)
    return flows_repo.find_version(db, workflow.id, None)


def _resolve(
    db: Session, user: User, config: SavedAgentConfig | InlineAgentConfig
) -> ResolvedAgent:
    if isinstance(config, SavedAgentConfig):
        try:
            agent = agents_service.get_agent(db, user, str(config.agent_id))
        except ApiError:
            raise _invalid("A step names an agent that does not exist.") from None
        return ResolvedAgent(
            provider=agent.provider,
            model=agent.model,
            system_prompt=agent.system_prompt,
            max_tokens=agent.max_tokens,
            tools=list(agent.tools),
        )
    connection = _connection(db, user, str(config.llm_connection_id), "llm")
    for tool in config.tools:
        _connection(db, user, str(tool.connection_id), "mcp")
    return ResolvedAgent(
        provider=connection.provider or "",
        model=config.model,
        system_prompt=config.system_prompt,
        max_tokens=config.max_tokens,
        mcp_tools=config.tools,
    )


def _connection(db: Session, user: User, connection_id: str, kind: str) -> Connection:
    try:
        connection = connections_service.get_connection(db, user, connection_id)
    except ApiError:
        connection = None
    if connection is None or connection.kind != kind:
        label = "model key" if kind == "llm" else "MCP server"
        raise _invalid(f"A step names a {label} connection that does not exist.")
    return connection


def _invalid(message: str) -> ApiError:
    return ApiError(400, "INVALID_FLOW", message)
