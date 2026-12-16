"""Builds the live objects a flow's steps need: models, keys and tools, per execution."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool
from sqlalchemy.orm import Session

from ..config import Settings
from ..engine.compiler import AgentStep, McpStep
from ..engine.errors import FlowStepError
from ..engine.spec import FlowVersionSpec, McpToolConfig, McpToolNode, ResolvedAgent, ToolRef
from ..engine.tools import as_langchain_tools
from ..llm import Embedder
from ..llm_hosted import anthropic_hosted_tools
from ..models import User
from ..providers import PROVIDER_BY_ID, ProviderSpec
from ..tools import (
    AgentSpec,
    CustomHttpSpec,
    KnowledgeSpec,
    McpClient,
    McpError,
    McpServer,
    McpSpec,
    ToolDef,
    ToolSet,
    mcp_tools,
)
from . import connections as connections_service
from . import custom_tools as custom_tools_service
from .live_runs import LiveRunTarget, hosted_tools_for
from .sub_agent import GatewayFor
from .tool_runtime import build_run_tools


@dataclass(frozen=True)
class FlowDeps:
    """The outside world as a flow run sees it; tests substitute fakes."""

    settings: Settings
    chat_model: Callable[[ProviderSpec, str, str, int], BaseChatModel]
    mcp_client: McpClient
    # Both take the workspace's key for a provider; used by sub-agent and knowledge tools.
    gateway_for: Callable[[dict[str, str]], GatewayFor]
    embedder_for: Callable[[str | None], Embedder | None]


class StepBuilder:
    """Loads what each step needs while the request's session is open."""

    def __init__(
        self, db: Session, user: User, deps: FlowDeps, session_factory: Callable[[], Session]
    ):
        self._db = db
        self._user = user
        self._deps = deps
        self._session_factory = session_factory
        self._keys = connections_service.provider_keys(db, user)

    def agents(self, spec: FlowVersionSpec) -> dict[str, AgentStep]:
        return {node_id: self._agent(agent) for node_id, agent in spec.agents.items()}

    def mcp_steps(self, spec: FlowVersionSpec) -> dict[str, McpStep]:
        return {
            node.id: self._mcp_step(node.config)
            for node in spec.flow.nodes
            if isinstance(node, McpToolNode)
        }

    def _agent(self, agent: ResolvedAgent) -> AgentStep:
        spec = PROVIDER_BY_ID[agent.provider]
        key = self._keys.get(spec.id)
        if not key:
            raise FlowStepError(
                "LIVE_RUN_DISABLED", f"Live runs for {spec.label} need its API key in Connections."
            )
        tools: list[BaseTool | dict[str, Any]] = [*as_langchain_tools(self._tool_set(agent))]
        hosted = hosted_tools_for(agent.provider, agent.tools)
        if spec.transport == "anthropic":
            tools += anthropic_hosted_tools(agent.model, hosted)
        model = self._deps.chat_model(spec, key, agent.model, agent.max_tokens)
        return AgentStep(model, agent.system_prompt, tools)

    def _tool_set(self, agent: ResolvedAgent) -> ToolSet:
        """The same server-side tools a test run gets, plus an inline step's MCP picks."""
        saved = custom_tools_service.load_specs(self._db, self._user, agent.tools)
        target = LiveRunTarget(
            agent_id=self._user.id,
            tenant_id=self._user.tenant_id,
            provider=agent.provider,
            model=agent.model,
            system_prompt=agent.system_prompt,
            max_tokens=agent.max_tokens,
            tools=tuple(agent.tools),
            custom_tools=tuple(s for s in saved if isinstance(s, CustomHttpSpec)),
            knowledge_tools=tuple(s for s in saved if isinstance(s, KnowledgeSpec)),
            agent_tools=tuple(s for s in saved if isinstance(s, AgentSpec)),
            mcp_tools=tuple(s for s in saved if isinstance(s, McpSpec)),
        )
        base = build_run_tools(
            target,
            self._deps.settings,
            self._deps.embedder_for(self._keys.get("openai")),
            self._session_factory,
            self._deps.gateway_for(self._keys),
            self._deps.mcp_client,
        )
        return ToolSet([*base.definitions, *self._picked(agent.mcp_tools)])

    def _picked(self, refs: list[ToolRef]) -> list[ToolDef]:
        definitions: list[ToolDef] = []
        for connection_id in dict.fromkeys(ref.connection_id for ref in refs):
            name, server = self._server(str(connection_id))
            wanted = {ref.name for ref in refs if ref.connection_id == connection_id}
            try:
                infos = self._deps.mcp_client.list_tools(server)
            except McpError as exc:
                raise FlowStepError("TOOL_ERROR", str(exc)) from None
            missing = wanted - {info.name for info in infos}
            if missing:
                raise FlowStepError(
                    "TOOL_ERROR", f"{name} no longer offers: {', '.join(sorted(missing))}."
                )
            saved = McpSpec(
                id=str(connection_id),
                name=name,
                description=name,
                server_url=server.url,
                headers=dict(server.headers),
            )
            picked = [info for info in infos if info.name in wanted]
            definitions += mcp_tools(saved, picked, self._deps.mcp_client)
        return definitions

    def _mcp_step(self, config: McpToolConfig) -> McpStep:
        _, server = self._server(str(config.connection_id))
        client = self._deps.mcp_client

        def read_only() -> bool:
            try:
                infos = client.list_tools(server)
            except McpError:
                return False
            return any(info.name == config.tool and info.read_only for info in infos)

        return McpStep(
            tool_name=config.tool,
            call=lambda arguments: client.call_tool(server, config.tool, arguments),
            read_only=read_only,
        )

    def _server(self, connection_id: str) -> tuple[str, McpServer]:
        server = connections_service.mcp_server(self._db, self._user, connection_id)
        if server is None:
            raise FlowStepError("TOOL_ERROR", "An MCP connection used by this flow was removed.")
        return connections_service.get_connection(self._db, self._user, connection_id).name, server
