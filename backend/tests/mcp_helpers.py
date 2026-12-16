"""An in-process MCP server reached through the real MCP client, for tests."""

from types import TracebackType
from typing import Any

import httpx
import pytest
from mcp.server.fastmcp import Context, FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations

from app.tools import mcp_client

SERVER_URL = "https://tools.example.com/mcp"
ALLOWED = frozenset({"tools.example.com"})


def build_server() -> FastMCP:
    server = FastMCP(
        "demo",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    def add(a: int, b: int) -> int:
        """Add two numbers."""
        return a + b

    @server.tool()
    def whoami(ctx: Context) -> str:
        """Echo the Authorization header the server received."""
        request = ctx.request_context.request
        return request.headers.get("authorization", "none") if request else "none"

    return server


class InProcessClient(httpx.AsyncClient):
    """Routes requests to a fresh in-process server and runs its session manager."""

    def __init__(self, headers: dict[str, str]) -> None:
        self._server = build_server()
        app = self._server.streamable_http_app()
        super().__init__(
            transport=httpx.ASGITransport(app=app), headers=headers, follow_redirects=False
        )
        self._manager: Any = None

    async def __aenter__(self) -> "InProcessClient":
        self._manager = self._server.session_manager.run()
        await self._manager.__aenter__()
        await super().__aenter__()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None = None,
        exc: BaseException | None = None,
        tb: TracebackType | None = None,
    ) -> None:
        await super().__aexit__(exc_type, exc, tb)
        await self._manager.__aexit__(exc_type, exc, tb)


def use_in_process_server(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mcp_client, "http_client", lambda headers: InProcessClient(dict(headers)))
