"""Builds the tools one live run may use, including database-backed knowledge search."""

import logging
from collections.abc import Callable
from uuid import UUID

from sqlalchemy.orm import Session

from ..config import Settings
from ..llm import Embedder
from ..repositories import knowledge as knowledge_repo
from ..tenancy import tenant_sessions
from ..tools import (
    AgentSpec,
    KnowledgeSpec,
    McpClient,
    McpError,
    ToolDef,
    ToolSet,
    agent_tool,
    build_tool_set,
    knowledge_tool,
    mcp_tools,
)
from ..tools.knowledge import RESULT_COUNT
from .live_runs import LiveRunTarget
from .sub_agent import GatewayFor, run_sub_agent

logger = logging.getLogger(__name__)


def build_run_tools(
    target: LiveRunTarget,
    settings: Settings,
    embedder: Embedder | None,
    session_factory: Callable[[], Session],
    gateway_for: GatewayFor | None = None,
    mcp_client: McpClient | None = None,
) -> ToolSet:
    """HTTP, knowledge, agent and MCP tools; a kind is left out when its dependency is missing."""
    base = build_tool_set(target.tools, settings.http_allowed_hosts, target.custom_tools)
    definitions: list[ToolDef] = list(base.definitions)
    # Searches and sub-agents open their own sessions, scoped to the run's tenant.
    session_factory = tenant_sessions(session_factory, target.tenant_id)
    if embedder is not None:
        for spec in target.knowledge_tools:
            if spec.ref in target.tools:
                definitions.append(knowledge_tool(spec, _searcher(spec, embedder, session_factory)))
    if gateway_for is not None:
        for agent_spec in target.agent_tools:
            if agent_spec.ref in target.tools:
                definitions.append(
                    agent_tool(agent_spec, _caller(agent_spec, session_factory, gateway_for))
                )
    if mcp_client is not None:
        definitions.extend(_mcp_definitions(target, mcp_client))
    return ToolSet(definitions)


def _mcp_definitions(target: LiveRunTarget, client: McpClient) -> list[ToolDef]:
    """List each referenced server's tools. A server that cannot be reached is left out."""
    definitions: list[ToolDef] = []
    for spec in target.mcp_tools:
        if spec.ref not in target.tools:
            continue
        try:
            infos = client.list_tools(spec.server)
        except McpError as exc:
            logger.warning("Skipping MCP tool %s: %s", spec.id, exc)
            continue
        definitions.extend(mcp_tools(spec, infos, client))
    return definitions


def _caller(
    spec: AgentSpec, session_factory: Callable[[], Session], gateway_for: GatewayFor
) -> Callable[[str], str]:
    def call(task: str) -> str:
        return run_sub_agent(
            session_factory,
            gateway_for,
            user_id=spec.user_id,
            agent_id=spec.agent_id,
            task=task,
        )

    return call


def _searcher(
    spec: KnowledgeSpec, embedder: Embedder, session_factory: Callable[[], Session]
) -> Callable[[str], list[tuple[str, str]]]:
    tool_id = UUID(spec.id)

    def search(query: str) -> list[tuple[str, str]]:
        embedding = embedder.embed([query])[0]
        # The request's session is closed while streaming, so each search opens its own.
        db = session_factory()
        try:
            return knowledge_repo.search(db, tool_id, embedding, RESULT_COUNT)
        finally:
            db.close()

    return search
