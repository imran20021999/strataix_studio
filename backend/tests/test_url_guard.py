"""Outbound requests never reach private, loopback, link-local or reserved addresses.

The transports are tested with a fake resolver and a fake inner transport, so no test touches a
network. The tool-level tests use names that really resolve to this machine (`localhost`).
"""

import anyio
import httpx
import pytest

from app.services.mcp_url import server_url_problem
from app.tools import McpError, McpServer, RemoteMcpClient
from app.tools import http_request as http_tools
from app.tools.custom_http import template_problem
from app.tools.http_request import PageError, fetch, fetch_page
from app.tools.url_guard import (
    BLOCKED_MESSAGE,
    AsyncGuardedTransport,
    BlockedAddress,
    GuardedTransport,
    blocked_address,
    literal_host_problem,
    pick_address,
)

PUBLIC = "93.184.216.34"


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "127.1.2.3",
        "10.0.0.5",
        "172.16.0.1",
        "192.168.1.1",
        "169.254.169.254",
        "100.64.0.1",
        "0.0.0.0",
        "224.0.0.1",
        "240.0.0.1",
        "192.0.2.1",
        "::1",
        "::",
        "fe80::1",
        "fd00:ec2::254",
        "ff02::1",
        "::ffff:127.0.0.1",
        "::ffff:169.254.169.254",
        "2002:7f00:1::",
        "2002:a9fe:a9fe::",
        "64:ff9b::7f00:1",
        "64:ff9b::a9fe:a9fe",
        "2001:0:4136:e378:8000:63bf:3fff:fdd2",
        "fe80::1%eth0",
        "not an address",
        "",
    ],
)
def test_private_reserved_and_malformed_addresses_are_blocked(address):
    assert blocked_address(address)


@pytest.mark.parametrize("address", [PUBLIC, "8.8.8.8", "2606:4700:4700::1111", "::ffff:8.8.8.8"])
def test_public_addresses_are_allowed(address):
    assert not blocked_address(address)


def test_one_blocked_answer_blocks_the_whole_lookup():
    with pytest.raises(BlockedAddress):
        pick_address([PUBLIC, "10.0.0.1"])
    with pytest.raises(BlockedAddress):
        pick_address([])
    assert pick_address([PUBLIC]) == PUBLIC


@pytest.mark.parametrize(
    "host", ["localhost", "LOCALHOST.", "api.localhost", "127.0.0.1", "[::1]", "10.1.2.3"]
)
def test_literal_hosts_that_can_never_be_called_are_named_when_saved(host):
    assert literal_host_problem(host) is not None


@pytest.mark.parametrize("host", ["api.example.com", "93.184.216.34", "xn--bcher-kva.example"])
def test_ordinary_hosts_pass_the_save_time_check(host):
    assert literal_host_problem(host) is None


def test_saving_an_mcp_server_or_custom_tool_at_a_private_address_is_refused():
    assert server_url_problem("https://127.0.0.1/mcp") is not None
    assert server_url_problem("https://localhost:8443/mcp") is not None
    assert server_url_problem("https://mcp.example.com/mcp") is None
    assert template_problem("https://169.254.169.254/latest", []) is not None
    assert template_problem("https://localhost/orders", []) is not None
    assert template_problem("https://api.example.com/orders/{id}", ["id"]) is None


class Recorder(httpx.BaseTransport):
    def __init__(self, status: int = 200, location: str | None = None) -> None:
        self.requests: list[httpx.Request] = []
        self._status = status
        self._location = location

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        headers = {"location": self._location} if self._location else {}
        return httpx.Response(self._status, headers=headers, content=b"ok")


def guarded(addresses: list[str], inner: httpx.BaseTransport) -> httpx.Client:
    return httpx.Client(
        transport=GuardedTransport(inner, resolver=lambda host, port: addresses),
        follow_redirects=False,
    )


def test_a_request_goes_to_the_address_that_was_checked():
    inner = Recorder()
    with guarded([PUBLIC], inner) as client:
        client.get("https://api.example.com/orders?id=1")
    request = inner.requests[0]
    assert request.url.host == PUBLIC
    assert request.url.path == "/orders"
    assert request.headers["host"] == "api.example.com"
    assert request.extensions["sni_hostname"] == "api.example.com"


def test_an_ipv6_answer_is_put_in_the_url_in_brackets():
    inner = Recorder()
    with guarded(["2606:4700:4700::1111"], inner) as client:
        client.get("https://api.example.com/")
    assert inner.requests[0].url.host == "2606:4700:4700::1111"


def test_a_host_that_resolves_privately_is_never_contacted():
    inner = Recorder()
    with guarded(["10.0.0.5"], inner) as client, pytest.raises(BlockedAddress):
        client.get("https://api.example.com/")
    assert inner.requests == []


def test_a_mixed_answer_is_refused():
    inner = Recorder()
    with guarded([PUBLIC, "127.0.0.1"], inner) as client, pytest.raises(BlockedAddress):
        client.get("https://api.example.com/")
    assert inner.requests == []


def test_an_address_in_the_url_is_checked_too():
    inner = Recorder()
    with guarded(["169.254.169.254"], inner) as client, pytest.raises(BlockedAddress):
        client.get("https://169.254.169.254/latest/meta-data")
    assert inner.requests == []


def test_each_request_is_resolved_again_so_a_changed_answer_is_caught():
    answers = [[PUBLIC], ["127.0.0.1"]]
    inner = Recorder()
    client = httpx.Client(
        transport=GuardedTransport(inner, resolver=lambda host, port: answers.pop(0)),
    )
    client.get("https://api.example.com/")
    with pytest.raises(BlockedAddress):
        client.get("https://api.example.com/")
    assert len(inner.requests) == 1


def test_a_name_that_does_not_resolve_is_a_connection_error_not_a_block():
    def failing(host: str, port: int) -> list[str]:
        raise OSError("no such host")

    client = httpx.Client(transport=GuardedTransport(Recorder(), resolver=failing))
    with pytest.raises(httpx.ConnectError):
        client.get("https://missing.example.com/")


def test_a_redirect_is_returned_not_followed():
    inner = Recorder(status=302, location="https://169.254.169.254/latest/meta-data")
    with guarded([PUBLIC], inner) as client:
        response = client.get("https://api.example.com/")
    assert response.status_code == 302
    assert len(inner.requests) == 1


class AsyncRecorder(httpx.AsyncBaseTransport):
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(200, content=b"ok")


def async_get(addresses: list[str], inner: AsyncRecorder) -> None:
    async def resolver(host: str, port: int) -> list[str]:
        return addresses

    async def main() -> None:
        transport = AsyncGuardedTransport(inner, resolver=resolver)
        async with httpx.AsyncClient(transport=transport) as client:
            await client.get("https://mcp.example.com/mcp")

    anyio.run(main)


def test_the_async_transport_pins_the_checked_address():
    inner = AsyncRecorder()
    async_get([PUBLIC], inner)
    assert inner.requests[0].url.host == PUBLIC
    assert inner.requests[0].extensions["sni_hostname"] == "mcp.example.com"


def test_the_async_transport_refuses_a_private_answer():
    inner = AsyncRecorder()
    with pytest.raises(BlockedAddress):
        async_get(["192.168.0.10"], inner)
    assert inner.requests == []


def test_the_real_clients_use_the_guard():
    with http_tools._client() as client:
        assert isinstance(client._transport, GuardedTransport)


def test_http_request_refuses_an_allowed_name_that_resolves_to_this_machine():
    result = fetch("https://localhost/", frozenset({"localhost"}))
    assert result.is_error
    assert result.content == BLOCKED_MESSAGE


def test_http_request_refuses_an_allowed_ip_literal():
    result = fetch("https://127.0.0.1/", frozenset({"127.0.0.1"}))
    assert result.is_error
    assert result.content == BLOCKED_MESSAGE


def test_web_page_sources_refuse_private_addresses():
    with pytest.raises(PageError, match=BLOCKED_MESSAGE):
        fetch_page("https://localhost/page", frozenset({"localhost"}), 1000)


def test_an_mcp_server_at_a_private_address_is_never_contacted():
    client = RemoteMcpClient(frozenset({"localhost"}))
    with pytest.raises(McpError, match=BLOCKED_MESSAGE):
        client.list_tools(McpServer("https://localhost:9/mcp"))
    result = client.call_tool(McpServer("https://localhost:9/mcp"), "any", {})
    assert result.is_error
    assert BLOCKED_MESSAGE in result.content
