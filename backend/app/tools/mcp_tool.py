"""MCP server tools: each tool a saved server offers becomes one tool the model can call."""

import re
from dataclasses import dataclass, field
from typing import Any

from .mcp_client import McpClient, McpServer, McpToolInfo
from .registry import ToolDef, ToolOutput

MAX_NAME_LENGTH = 64


@dataclass(frozen=True)
class McpSpec:
    """A saved MCP server tool, detached from the database for use during a run."""

    id: str
    name: str
    description: str
    server_url: str
    headers: dict[str, str] = field(default_factory=dict, repr=False)

    @property
    def ref(self) -> str:
        return f"custom:{self.id}"

    @property
    def server(self) -> McpServer:
        return McpServer(url=self.server_url, headers=self.headers)


def exposed_name(prefix: str, tool_name: str) -> str:
    """`<saved tool>__<server tool>`, limited to the characters and length models accept."""
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", f"{prefix}__{tool_name}")
    return safe[:MAX_NAME_LENGTH]


def mcp_tools(spec: McpSpec, infos: list[McpToolInfo], client: McpClient) -> list[ToolDef]:
    """One definition per server tool; later duplicates of a shortened name are dropped."""
    definitions: dict[str, ToolDef] = {}
    for info in infos:
        name = exposed_name(spec.name, info.name)
        if name not in definitions:
            definitions[name] = _definition(spec, info, name, client)
    return list(definitions.values())


def _definition(spec: McpSpec, info: McpToolInfo, name: str, client: McpClient) -> ToolDef:
    def run(arguments: dict[str, Any]) -> ToolOutput:
        return client.call_tool(spec.server, info.name, arguments)

    summary = info.description or f"The {info.name} tool."
    return ToolDef(
        name=name,
        description=f"{summary} (From {spec.name}: {spec.description})"[:1024],
        input_schema=info.input_schema,
        run=run,
        read_only=info.read_only,
    )
