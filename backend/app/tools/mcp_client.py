"""Model Context Protocol client: list and call a remote server's tools over streamable HTTP.

The MCP SDK is async; tools run in worker threads, so each operation runs in its own event loop
with a fresh connection. Only https servers on the allowlist are reached, and redirects are never
followed. Every failure becomes `McpError` with a message that is safe to show.
"""

import json
import logging
from collections.abc import Awaitable, Callable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol, TypeVar

import anyio
import httpx
from mcp import ClientSession
from mcp import types as mcp_types
from mcp.client.streamable_http import streamable_http_client

from .http_request import url_problem
from .registry import ToolOutput
from .url_guard import BLOCKED_MESSAGE, AsyncGuardedTransport, BlockedAddress

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 15.0
MAX_TOOLS = 50
MAX_RESULT_CHARS = 8000

T = TypeVar("T")


class McpError(Exception):
    """The server could not be reached or refused the request. Safe to show the user."""


@dataclass(frozen=True)
class McpServer:
    url: str
    headers: Mapping[str, str] = field(default_factory=dict, repr=False)


@dataclass(frozen=True)
class McpToolInfo:
    name: str
    description: str
    input_schema: dict[str, Any]
    # The server's own `readOnlyHint`; unlabelled tools count as making changes.
    read_only: bool = False


class McpClient(Protocol):
    def list_tools(self, server: McpServer) -> list[McpToolInfo]: ...

    def call_tool(self, server: McpServer, name: str, arguments: dict[str, Any]) -> ToolOutput: ...


class RemoteMcpClient:
    """Talks to real servers, limited to the hosts on the allowlist."""

    def __init__(self, allowed_hosts: frozenset[str]) -> None:
        self._allowed_hosts = allowed_hosts

    def list_tools(self, server: McpServer) -> list[McpToolInfo]:
        async def action(session: ClientSession) -> list[McpToolInfo]:
            result = await session.list_tools()
            return [_tool_info(tool) for tool in result.tools[:MAX_TOOLS]]

        return self._run(server, action)

    def call_tool(self, server: McpServer, name: str, arguments: dict[str, Any]) -> ToolOutput:
        async def action(session: ClientSession) -> ToolOutput:
            return result_output(await session.call_tool(name, arguments))

        try:
            return self._run(server, action)
        except McpError as exc:
            return ToolOutput(str(exc), is_error=True, summary="MCP server unavailable")

    def _run(self, server: McpServer, action: Callable[[ClientSession], Awaitable[T]]) -> T:
        problem = url_problem(server.url, self._allowed_hosts)
        if problem is not None:
            raise McpError(problem)

        async def main() -> T:
            with anyio.fail_after(TIMEOUT_SECONDS * 2):
                async with (
                    http_client(server.headers) as http,
                    streamable_http_client(server.url, http_client=http) as (read, write, _),
                    ClientSession(read, write) as session,
                ):
                    await session.initialize()
                    return await action(session)

        try:
            return anyio.run(main)
        except Exception as exc:
            logger.info("MCP request to %s failed: %s", server.url, type(exc).__name__)
            raise McpError(describe_failure(exc)) from None


def http_client(headers: Mapping[str, str]) -> httpx.AsyncClient:
    """A client that never follows redirects and only reaches public addresses.

    Tests replace this factory.
    """
    return httpx.AsyncClient(
        headers=dict(headers),
        timeout=httpx.Timeout(TIMEOUT_SECONDS),
        follow_redirects=False,
        transport=AsyncGuardedTransport(),
    )


def _leaves(exc: BaseException) -> Iterator[BaseException]:
    if isinstance(exc, BaseExceptionGroup):
        for inner in exc.exceptions:
            yield from _leaves(inner)
    else:
        yield exc
        if exc.__cause__ is not None:
            yield from _leaves(exc.__cause__)


def describe_failure(exc: BaseException) -> str:
    for leaf in _leaves(exc):
        if isinstance(leaf, BlockedAddress):
            return BLOCKED_MESSAGE
        if isinstance(leaf, TimeoutError | httpx.TimeoutException):
            return "The MCP server did not respond in time."
        if isinstance(leaf, httpx.HTTPStatusError):
            code = leaf.response.status_code
            if code in (401, 403):
                return f"The MCP server refused the credentials (HTTP {code})."
            return f"The MCP server returned HTTP {code}."
        if isinstance(leaf, httpx.ConnectError):
            return "Could not connect to the MCP server."
    return "The MCP server could not be reached or did not speak MCP."


def _tool_info(tool: mcp_types.Tool) -> McpToolInfo:
    schema = dict(tool.inputSchema or {})
    schema.setdefault("type", "object")
    schema.setdefault("properties", {})
    read_only = bool(tool.annotations and tool.annotations.readOnlyHint)
    return McpToolInfo(tool.name, tool.description or "", schema, read_only)


def result_output(result: mcp_types.CallToolResult) -> ToolOutput:
    """Flatten a tool result to text the model can read."""
    parts: list[str] = []
    for item in result.content:
        if isinstance(item, mcp_types.TextContent):
            parts.append(item.text)
        elif isinstance(item, mcp_types.EmbeddedResource) and isinstance(
            item.resource, mcp_types.TextResourceContents
        ):
            parts.append(item.resource.text)
        else:
            parts.append(f"[{item.type} content omitted]")
    if not parts and result.structuredContent:
        parts.append(json.dumps(result.structuredContent))
    text = "\n".join(parts) or "(empty result)"
    if len(text) > MAX_RESULT_CHARS:
        text = text[:MAX_RESULT_CHARS] + "\n[Result truncated]"
    if result.isError:
        return ToolOutput(text, is_error=True, summary="Tool error")
    return ToolOutput(text, summary=f"{len(text)} characters")
