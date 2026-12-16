"""MCP for flow runs, through `langchain-mcp-adapters`.

Implements the same `McpClient` seam as test runs, with the same limits: https hosts on the
allowlist only, no redirects, a deadline, and capped results. The adapter is async, and steps run
in worker threads, so each operation runs in its own event loop with a fresh connection.
"""

import json
import logging
from collections.abc import Awaitable, Callable, Mapping
from datetime import timedelta
from typing import Any, TypeVar

import anyio
import httpx
from langchain_core.messages import ToolMessage
from langchain_mcp_adapters.sessions import StreamableHttpConnection
from langchain_mcp_adapters.tools import convert_mcp_tool_to_langchain_tool, load_mcp_tools
from mcp import types as mcp_types

from ..tools import McpError, McpServer, McpToolInfo, ToolOutput, mcp_client
from ..tools.http_request import url_problem

logger = logging.getLogger(__name__)

T = TypeVar("T")


class AdapterMcpClient:
    def __init__(self, allowed_hosts: frozenset[str]) -> None:
        self._allowed_hosts = allowed_hosts

    def list_tools(self, server: McpServer) -> list[McpToolInfo]:
        async def action() -> list[McpToolInfo]:
            tools = await load_mcp_tools(None, connection=_connection(server))
            return [
                McpToolInfo(
                    tool.name,
                    tool.description or "",
                    _schema(tool.args_schema),
                    bool((tool.metadata or {}).get("readOnlyHint")),
                )
                for tool in tools[: mcp_client.MAX_TOOLS]
            ]

        return self._run(server, action)

    def call_tool(self, server: McpServer, name: str, arguments: dict[str, Any]) -> ToolOutput:
        async def action() -> ToolOutput:
            tool = convert_mcp_tool_to_langchain_tool(
                None,
                mcp_types.Tool(name=name, inputSchema={"type": "object"}),
                connection=_connection(server),
            )
            call = {"type": "tool_call", "id": "call", "name": name, "args": arguments}
            return _output(await tool.ainvoke(call))

        try:
            return self._run(server, action)
        except McpError as exc:
            return ToolOutput(str(exc), is_error=True, summary="MCP server unavailable")

    def _run(self, server: McpServer, action: Callable[[], Awaitable[T]]) -> T:
        problem = url_problem(server.url, self._allowed_hosts)
        if problem is not None:
            raise McpError(problem)

        async def main() -> T:
            with anyio.fail_after(mcp_client.TIMEOUT_SECONDS * 2):
                return await action()

        try:
            return anyio.run(main)
        except Exception as exc:
            logger.info("MCP request to %s failed: %s", server.url, type(exc).__name__)
            raise McpError(mcp_client.describe_failure(exc)) from None


def _connection(server: McpServer) -> StreamableHttpConnection:
    return StreamableHttpConnection(
        transport="streamable_http",
        url=server.url,
        headers=dict(server.headers),
        timeout=timedelta(seconds=mcp_client.TIMEOUT_SECONDS),
        sse_read_timeout=timedelta(seconds=mcp_client.TIMEOUT_SECONDS),
        httpx_client_factory=_client_factory,
    )


def _client_factory(
    headers: Mapping[str, str] | None = None,
    timeout: httpx.Timeout | None = None,
    auth: httpx.Auth | None = None,
) -> httpx.AsyncClient:
    # The shared factory never follows redirects and sets its own timeout.
    return mcp_client.http_client(headers or {})


def _schema(args_schema: object) -> dict[str, Any]:
    schema = dict(args_schema) if isinstance(args_schema, dict) else {}
    schema.setdefault("type", "object")
    schema.setdefault("properties", {})
    return schema


def _output(message: ToolMessage) -> ToolOutput:
    """Flatten the adapter's result to text the model can read."""
    blocks = message.content if isinstance(message.content, list) else [message.content]
    parts = [
        block if isinstance(block, str)
        else block["text"] if block.get("type") == "text"
        else f"[{block.get('type')} content omitted]"
        for block in blocks
    ]  # fmt: skip
    structured = (message.artifact or {}).get("structured_content")
    if not any(parts) and structured:
        parts = [json.dumps(structured)]
    text = "\n".join(parts) or "(empty result)"
    if len(text) > mcp_client.MAX_RESULT_CHARS:
        text = text[: mcp_client.MAX_RESULT_CHARS] + "\n[Result truncated]"
    if message.status == "error":
        return ToolOutput(text, is_error=True, summary="Tool error")
    return ToolOutput(text, summary=f"{len(text)} characters")
