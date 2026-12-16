import re
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    StringConstraints,
    field_validator,
    model_validator,
)
from pydantic.alias_generators import to_camel

TOOLS = ("web_search", "http_request", "code_interpreter", "retrieval")

# Agents reference built-in tools by id and user-defined tools as "custom:<uuid>".
CUSTOM_TOOL_PREFIX = "custom:"
TOOL_REF_RE = re.compile(
    r"^(web_search|http_request|code_interpreter|retrieval|custom:[0-9a-fA-F-]{36})$"
)

ModelName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
ProviderId = Literal["anthropic", "deepseek", "openai", "google", "mistral"]
ToolId = Literal["web_search", "http_request", "code_interpreter", "retrieval"]
ToolRef = Annotated[str, StringConstraints(pattern=TOOL_REF_RE.pattern)]
NodeType = Literal["input", "agent", "mcp_tool", "output"]

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]


class CamelModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


# ---------- Auth ----------


class SignupRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=200)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not EMAIL_RE.match(normalized):
            raise ValueError("Enter a valid email")
        return normalized


class LoginRequest(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=200)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class UserOut(CamelModel):
    id: UUID
    email: str
    role: str = "owner"
    workspace_name: str = ""


# ---------- Agents ----------


class AgentCreate(CamelModel):
    name: Name
    description: Description = ""
    provider: ProviderId | None = None
    model: ModelName
    system_prompt: str = Field(default="", max_length=20_000)
    temperature: float = Field(default=0.7, ge=0, le=2, allow_inf_nan=False)
    max_tokens: int = Field(default=1024, ge=1, le=32_000)
    tools: list[ToolRef] = Field(default_factory=list, max_length=20)


class AgentUpdate(CamelModel):
    version: int = Field(ge=1)
    name: Name | None = None
    description: Description | None = None
    provider: ProviderId | None = None
    model: ModelName | None = None
    system_prompt: str | None = Field(default=None, max_length=20_000)
    temperature: float | None = Field(default=None, ge=0, le=2, allow_inf_nan=False)
    max_tokens: int | None = Field(default=None, ge=1, le=32_000)
    tools: list[ToolRef] | None = Field(default=None, max_length=20)

    @model_validator(mode="after")
    def require_fields(self) -> "AgentUpdate":
        mutable = self.model_fields_set - {"version"}
        if not mutable:
            raise ValueError("Provide at least one field to update.")
        for field in mutable:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")
        return self


class AgentOut(CamelModel):
    id: UUID
    name: str
    description: str
    provider: str
    model: str
    system_prompt: str
    temperature: float
    max_tokens: int
    tools: list[str]
    version: int
    created_at: datetime
    updated_at: datetime


Prompt = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20_000)]


class AgentRunRequest(CamelModel):
    """Prompt for an ephemeral live test run of an agent."""

    prompt: Prompt


# ---------- Custom tools ----------

ToolParamName = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[a-zA-Z_][a-zA-Z0-9_]{0,39}$")
]
ToolParamType = Literal["string", "integer", "number", "boolean"]
ToolName = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[a-zA-Z0-9_-]{1,64}$")
]
ToolDescription = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
]
UrlTemplate = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
ToolKind = Literal["http", "knowledge", "agent", "mcp"]
ToolMethod = Literal["GET", "POST", "PUT", "PATCH", "DELETE"]
HeaderName = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9-]{1,64}$")
]
HeaderValue = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]


def _not_builtin(value: str | None) -> str | None:
    if value is not None and value in TOOLS:
        raise ValueError("That name is reserved for a built-in tool.")
    return value


class ToolParam(CamelModel):
    name: ToolParamName
    type: ToolParamType = "string"
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
    required: bool = False


class CustomToolCreate(CamelModel):
    kind: ToolKind = "http"
    agent_id: UUID | None = None
    connection_id: UUID | None = None
    name: ToolName
    description: ToolDescription
    url_template: UrlTemplate = ""
    parameters: list[ToolParam] = Field(default_factory=list, max_length=10)
    method: ToolMethod = "GET"
    headers: dict[HeaderName, HeaderValue] = Field(default_factory=dict)
    body: dict[str, Any] = Field(default_factory=dict)

    @field_validator("name")
    @classmethod
    def check_name(cls, value: str) -> str:
        return _not_builtin(value) or value


class CustomToolUpdate(CamelModel):
    version: int = Field(ge=1)
    kind: ToolKind | None = None
    agent_id: UUID | None = None
    connection_id: UUID | None = None
    name: ToolName | None = None
    description: ToolDescription | None = None
    url_template: UrlTemplate | None = None
    parameters: list[ToolParam] | None = Field(default=None, max_length=10)
    method: ToolMethod | None = None
    headers: dict[HeaderName, HeaderValue] | None = None
    body: dict[str, Any] | None = None

    @field_validator("name")
    @classmethod
    def check_name(cls, value: str | None) -> str | None:
        return _not_builtin(value)

    @model_validator(mode="after")
    def require_fields(self) -> "CustomToolUpdate":
        mutable = self.model_fields_set - {"version"}
        if not mutable:
            raise ValueError("Provide at least one field to update.")
        for field in mutable:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")
        return self


class CustomToolOut(CamelModel):
    id: UUID
    kind: str
    agent_id: UUID | None = None
    connection_id: UUID | None = None
    name: str
    description: str
    url_template: str
    parameters: list[ToolParam]
    method: str
    headers: dict[str, str]
    body: dict[str, Any]
    version: int
    created_at: datetime
    updated_at: datetime


class McpArgumentOut(CamelModel):
    name: str
    type: str
    required: bool
    description: str


class McpToolOut(CamelModel):
    name: str
    description: str
    arguments: list[McpArgumentOut] = []


class McpDiscoverOut(BaseModel):
    tools: list[McpToolOut]


class UrlDocumentCreate(CamelModel):
    url: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class DocumentOut(CamelModel):
    id: UUID
    source: str
    name: str
    mime: str
    size_bytes: int
    status: str
    error: str
    chunk_count: int
    created_at: datetime


class DocumentEnvelope(BaseModel):
    document: DocumentOut


class DocumentList(BaseModel):
    documents: list[DocumentOut]


class CustomToolEnvelope(BaseModel):
    tool: CustomToolOut


class CustomToolList(BaseModel):
    tools: list[CustomToolOut]
    next_cursor: str | None = Field(default=None, alias="nextCursor")


# ---------- Connections ----------

ConnectionKind = Literal["llm", "mcp"]
ConnectionName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
]
# Printable ASCII without spaces, so a key is always safe to send in a header.
ApiKey = Annotated[SecretStr, Field(min_length=1, max_length=500)]


def _check_api_key(value: SecretStr | None) -> SecretStr | None:
    if value is None:
        return None
    key = value.get_secret_value().strip()
    if not key or not all("!" <= char <= "~" for char in key):
        raise ValueError("Paste the key without spaces or line breaks.")
    return SecretStr(key)


class ConnectionCreate(CamelModel):
    kind: ConnectionKind
    name: ConnectionName | None = None
    provider: str | None = None
    api_key: ApiKey | None = None
    url: UrlTemplate = ""
    headers: dict[HeaderName, HeaderValue] = Field(default_factory=dict)

    _api_key = field_validator("api_key")(_check_api_key)


class ConnectionUpdate(CamelModel):
    name: ConnectionName | None = None
    api_key: ApiKey | None = None
    url: UrlTemplate | None = None
    headers: dict[HeaderName, HeaderValue] | None = None

    _api_key = field_validator("api_key")(_check_api_key)

    @model_validator(mode="after")
    def require_fields(self) -> "ConnectionUpdate":
        if not self.model_fields_set:
            raise ValueError("Provide at least one field to update.")
        return self


class ConnectionOut(CamelModel):
    id: UUID
    kind: str
    name: str
    provider: str | None
    url: str
    secret_hint: str
    header_names: list[str]
    created_at: datetime
    updated_at: datetime


class ConnectionEnvelope(BaseModel):
    connection: ConnectionOut


class ConnectionList(BaseModel):
    connections: list[ConnectionOut]
    next_cursor: str | None = Field(default=None, alias="nextCursor")


# ---------- Providers ----------


class ProviderModelOut(CamelModel):
    id: str
    label: str


class ProviderOut(CamelModel):
    id: str
    label: str
    configured: bool
    models: list[ProviderModelOut]
    default_model: str
    # Built-in tools the provider runs itself; others are not offered to its models.
    hosted_tools: list[str] = []


class ProviderList(BaseModel):
    providers: list[ProviderOut]


# ---------- Workflows ----------


class Position(BaseModel):
    x: float = Field(allow_inf_nan=False)
    y: float = Field(allow_inf_nan=False)


class StepTool(CamelModel):
    """One tool of a saved MCP connection that an agent step may call."""

    connection_id: UUID
    name: str = Field(min_length=1, max_length=128)


class NodeData(CamelModel):
    """A step's settings. Everything is optional: a half-built draft saves; publishing checks it."""

    label: Label | None = None
    note: str | None = Field(default=None, max_length=2000)
    # Agent steps: "saved" uses `agent_id`; "inline" uses the model fields below.
    agent_source: Literal["saved", "inline"] | None = None
    agent_id: UUID | None = None
    # The model key (agent steps) or the MCP server (tool steps).
    connection_id: UUID | None = None
    model: str | None = Field(default=None, max_length=80)
    system_prompt: str | None = Field(default=None, max_length=20_000)
    prompt: str | None = Field(default=None, max_length=20_000)
    max_tokens: int | None = Field(default=None, ge=1, le=32_000)
    tools: list[StepTool] | None = Field(default=None, max_length=20)
    # MCP tool steps.
    tool_name: str | None = Field(default=None, max_length=128)
    arguments: dict[str, Any] | None = None
    # Output steps.
    value: str | None = Field(default=None, max_length=20_000)


class GraphNode(CamelModel):
    id: str = Field(min_length=1, max_length=100)
    type: NodeType
    position: Position
    data: NodeData = Field(default_factory=NodeData)


class GraphEdge(CamelModel):
    id: str = Field(min_length=1, max_length=120)
    source: str = Field(min_length=1, max_length=100)
    target: str = Field(min_length=1, max_length=100)


class Graph(CamelModel):
    nodes: list[GraphNode] = Field(default_factory=list, max_length=200)
    edges: list[GraphEdge] = Field(default_factory=list, max_length=400)

    @model_validator(mode="after")
    def check_graph(self) -> "Graph":
        node_ids: set[str] = set()
        for node in self.nodes:
            if node.id in node_ids:
                raise ValueError(f"Duplicate node id: {node.id}")
            node_ids.add(node.id)

        edge_ids: set[str] = set()
        for edge in self.edges:
            if edge.id in edge_ids:
                raise ValueError(f"Duplicate edge id: {edge.id}")
            edge_ids.add(edge.id)
            if edge.source not in node_ids:
                raise ValueError(f"Edge {edge.id} starts at a missing node.")
            if edge.target not in node_ids:
                raise ValueError(f"Edge {edge.id} ends at a missing node.")
            if edge.source == edge.target:
                raise ValueError(f"Edge {edge.id} connects a node to itself.")
        return self


class WorkflowCreate(CamelModel):
    name: Name
    description: Description = ""


class WorkflowUpdate(CamelModel):
    version: int = Field(ge=1)
    name: Name | None = None
    description: Description | None = None
    graph: Graph | None = None

    @model_validator(mode="after")
    def require_fields(self) -> "WorkflowUpdate":
        mutable = self.model_fields_set - {"version"}
        if not mutable:
            raise ValueError("Provide at least one field to update.")
        for field in mutable:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")
        return self


class WorkflowOut(CamelModel):
    id: UUID
    name: str
    description: str
    graph: dict[str, Any]
    node_count: int
    version: int
    created_at: datetime
    updated_at: datetime


# ---------- Envelopes ----------


class UserEnvelope(BaseModel):
    user: UserOut


class AgentEnvelope(BaseModel):
    agent: AgentOut


class AgentList(BaseModel):
    agents: list[AgentOut]
    next_cursor: str | None = Field(default=None, alias="nextCursor")


class WorkflowEnvelope(BaseModel):
    workflow: WorkflowOut


class WorkflowList(BaseModel):
    workflows: list[WorkflowOut]
    next_cursor: str | None = Field(default=None, alias="nextCursor")
