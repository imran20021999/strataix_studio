"""The flow format (`doc/spec.md` section 5) and its structural rules."""

from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .templates import references

NodeId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
Template = Annotated[str, StringConstraints(max_length=20_000)]
MAX_NODES = 50
DEFAULT_MAX_TOKENS = 1024


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ToolRef(_Strict):
    """One tool of a saved MCP connection."""

    connection_id: UUID
    name: str = Field(min_length=1, max_length=128)


class SavedAgentConfig(_Strict):
    """Run one of the workspace's agents with this prompt."""

    agent_id: UUID
    prompt: Template = "{{input}}"


class InlineAgentConfig(_Strict):
    llm_connection_id: UUID
    model: str = Field(min_length=1, max_length=80)
    system_prompt: str = Field(default="", max_length=20_000)
    prompt: Template = "{{input}}"
    tools: list[ToolRef] = Field(default_factory=list, max_length=20)
    max_tokens: int = Field(default=DEFAULT_MAX_TOKENS, ge=1, le=32_000)


class McpToolConfig(_Strict):
    connection_id: UUID
    tool: str = Field(min_length=1, max_length=128)
    arguments: dict[str, Any] = Field(default_factory=dict)


class OutputConfig(_Strict):
    value: Template


class EmptyConfig(_Strict):
    pass


class InputNode(_Strict):
    id: NodeId
    type: Literal["input"]
    config: EmptyConfig = Field(default_factory=EmptyConfig)


class AgentNode(_Strict):
    id: NodeId
    type: Literal["agent"]
    config: SavedAgentConfig | InlineAgentConfig


class McpToolNode(_Strict):
    id: NodeId
    type: Literal["mcp_tool"]
    config: McpToolConfig


class OutputNode(_Strict):
    id: NodeId
    type: Literal["output"]
    config: OutputConfig


Node = Annotated[InputNode | AgentNode | McpToolNode | OutputNode, Field(discriminator="type")]


class Flow(_Strict):
    """A valid flow: one input, one output, and a single line between them."""

    schema_version: Literal[1] = 1
    nodes: list[Node] = Field(min_length=2, max_length=MAX_NODES)
    edges: list[tuple[NodeId, NodeId]] = Field(max_length=MAX_NODES)
    layout: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _one_linear_path(self) -> Self:
        ids = [node.id for node in self.nodes]
        if len(set(ids)) != len(ids):
            raise ValueError("Node ids must be unique.")
        for kind in ("input", "output"):
            if sum(node.type == kind for node in self.nodes) != 1:
                raise ValueError(f"A flow needs exactly one {kind} node.")
        path = self.ordered()
        if path[0].type != "input" or path[-1].type != "output":
            raise ValueError("The path must start at the input and end at the output.")
        seen: set[str] = set()
        for node in path:
            _check_templates(node, seen)
            seen.add(node.id)
        return self

    def ordered(self) -> list[Node]:
        """The nodes in path order; raises unless the edges form one line through all of them."""
        by_id = {node.id: node for node in self.nodes}
        following = dict(self.edges)
        targets = {target for _, target in self.edges}
        linear = (
            len(self.edges) == len(self.nodes) - 1
            and len(following) == len(self.edges)
            and len(targets) == len(self.edges)
            and set(following) | targets <= set(by_id)
        )
        starts = [node_id for node_id in by_id if node_id not in targets]
        path: list[Node] = []
        current = starts[0] if linear and len(starts) == 1 else None
        while current is not None:
            path.append(by_id[current])
            current = following.get(current)
        if len(path) != len(self.nodes):
            raise ValueError("The nodes must form one path, without branches or loops.")
        return path


def _check_templates(node: Node, earlier: set[str]) -> None:
    named, unknown = references(node.config.model_dump())
    if unknown:
        raise ValueError(f"Node {node.id}: unknown placeholder {unknown[0]}.")
    later = [name for name in named if name not in earlier]
    if later:
        raise ValueError(f"Node {node.id}: {later[0]} is not an earlier node.")


class ResolvedAgent(_Strict):
    """An agent step as frozen into a version, so later edits do not change the version."""

    provider: str
    model: str
    system_prompt: str
    max_tokens: int
    # Saved-agent tool ids (`http_request`, `custom:<id>`, ...).
    tools: list[str] = Field(default_factory=list)
    # Tools picked from MCP connections by an inline step.
    mcp_tools: list[ToolRef] = Field(default_factory=list)


class FlowVersionSpec(_Strict):
    """What a published version stores: the flow and each agent step's resolved settings."""

    flow: Flow
    agents: dict[str, ResolvedAgent]
