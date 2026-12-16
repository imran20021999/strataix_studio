"""MCP server tools: saving, discovery and live runs through the real MCP client."""

import pytest
from fastapi.testclient import TestClient
from helpers import add_key, create_agent, signup_client
from mcp import types as mcp_types
from mcp_helpers import ALLOWED, SERVER_URL, use_in_process_server
from test_live_runs import install_gateway, run_agent

from app import deps
from app.llm import Completed, TextDelta, ToolCall, ToolResultsTurn
from app.tools import McpError, McpServer, McpSpec, McpToolInfo, RemoteMcpClient, mcp_tools
from app.tools.mcp_client import result_output
from app.tools.mcp_tool import exposed_name


class RefusingClient:
    def list_tools(self, server):
        raise McpError("Could not connect to the MCP server.")

    def call_tool(self, server, name, arguments):
        raise AssertionError("not called")


@pytest.fixture(autouse=True)
def mcp_server(app, monkeypatch):
    use_in_process_server(monkeypatch)
    app.dependency_overrides[deps.get_mcp_client] = lambda: RemoteMcpClient(ALLOWED)
    yield
    app.dependency_overrides.pop(deps.get_mcp_client, None)


def create_connection(client, url=SERVER_URL, name="calc", headers=None):
    return client.post(
        "/api/connections",
        json={
            "kind": "mcp",
            "name": name,
            "url": url,
            "headers": {"Authorization": "Bearer secret"} if headers is None else headers,
        },
    )


def create_mcp_tool(client, connection_id=None, name="calc"):
    if connection_id is None:
        connection_id = create_connection(client).json()["connection"]["id"]
    return client.post(
        "/api/tools",
        json={
            "kind": "mcp",
            "connectionId": connection_id,
            "name": name,
            "description": "A calculator server.",
        },
    )


def discover(client, connection_id):
    return client.get(f"/api/connections/{connection_id}/tools")


def test_mcp_tool_uses_a_saved_connection(app):
    client = signup_client(app, "m-create@example.com")
    connection = create_connection(client).json()["connection"]

    response = create_mcp_tool(client, connection["id"])

    assert response.status_code == 201, response.text
    tool = response.json()["tool"]
    assert tool["kind"] == "mcp"
    assert tool["connectionId"] == connection["id"]
    assert tool["headers"] == {}
    assert tool["urlTemplate"] == ""


def test_a_tool_cannot_use_another_workspaces_connection(app):
    owner = signup_client(app, "m-owner@example.com")
    connection = create_connection(owner).json()["connection"]
    other = signup_client(app, "m-other@example.com")

    response = create_mcp_tool(other, connection["id"])

    assert response.status_code == 400
    assert "connection_id" in response.json()["error"]["fields"]
    assert discover(other, connection["id"]).status_code == 404


@pytest.mark.parametrize(
    ("url", "message"),
    [
        ("", "Enter the server URL."),
        ("http://tools.example.com/mcp", "Use a full https URL."),
        ("https://user:pw@tools.example.com/mcp", "Put credentials in a header, not the URL."),
    ],
)
def test_server_url_must_be_plain_https(app, url, message):
    client = signup_client(app, "m-url@example.com")

    response = create_connection(client, url=url)

    assert response.status_code == 400
    assert response.json()["error"]["fields"]["url"] == message


def test_discover_lists_the_servers_tools(app):
    client = signup_client(app, "m-discover@example.com")
    connection = create_connection(client).json()["connection"]

    response = discover(client, connection["id"])

    assert response.status_code == 200, response.text
    names = [tool["name"] for tool in response.json()["tools"]]
    assert names == ["add", "whoami"]
    assert response.json()["tools"][0]["description"] == "Add two numbers."


def test_discover_lists_each_tools_arguments(app):
    client = signup_client(app, "m-arguments@example.com")
    connection = create_connection(client).json()["connection"]

    tools = {tool["name"]: tool for tool in discover(client, connection["id"]).json()["tools"]}

    assert tools["add"]["arguments"] == [
        {"name": "a", "type": "integer", "required": True, "description": ""},
        {"name": "b", "type": "integer", "required": True, "description": ""},
    ]
    assert tools["whoami"]["arguments"] == []


def test_discover_refuses_hosts_off_the_allowlist(app):
    client = signup_client(app, "m-host@example.com")
    connection = create_connection(client, url="https://elsewhere.example.com/mcp")

    response = discover(client, connection.json()["connection"]["id"])

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "MCP_CONNECTION_FAILED"
    assert "allowlist" in response.json()["error"]["message"]


def test_discover_reports_an_unreachable_server(app):
    app.dependency_overrides[deps.get_mcp_client] = lambda: RefusingClient()
    client = signup_client(app, "m-down@example.com")
    connection = create_connection(client).json()["connection"]

    response = discover(client, connection["id"])

    assert response.status_code == 400
    assert response.json()["error"]["message"] == "Could not connect to the MCP server."


def test_discover_requires_authentication(app):
    with TestClient(app) as client:
        response = discover(client, "00000000-0000-0000-0000-000000000000")
    assert response.status_code == 401


def test_client_sends_saved_headers_and_maps_errors():
    client = RemoteMcpClient(ALLOWED)
    server = McpServer(url=SERVER_URL, headers={"Authorization": "Bearer abc"})

    assert client.call_tool(server, "whoami", {}).content == "Bearer abc"
    unknown = client.call_tool(server, "missing", {})
    assert unknown.is_error
    with pytest.raises(McpError, match="allowlist"):
        RemoteMcpClient(frozenset()).list_tools(server)


def test_run_calls_the_servers_tools(app):
    gateway = install_gateway(
        app,
        rounds=[
            [ToolCall("c1", "calc__add", {"a": 2, "b": 3}), Completed("tool_use")],
            [TextDelta("It is 5."), Completed("end_turn")],
        ],
    )
    client = signup_client(app, "m-run@example.com")
    add_key(client)
    tool = create_mcp_tool(client).json()["tool"]
    agent = create_agent(client, tools=[f"custom:{tool['id']}"])

    status, frames, _ = run_agent(client, agent["id"])

    assert status == 200
    assert gateway.calls[0]["tools"] == ["calc__add", "calc__whoami"]
    end = next(data for name, data in frames if name == "tool:end")
    assert end == {"id": "c1", "name": "calc__add", "ok": True, "summary": "1 characters"}
    result_turn = gateway.calls[1]["turns"][-1]
    assert isinstance(result_turn, ToolResultsTurn)
    assert result_turn.results[0].content == "5"


def test_unreachable_server_is_left_out_of_the_run(app):
    app.dependency_overrides[deps.get_mcp_client] = lambda: RefusingClient()
    gateway = install_gateway(app, events=[TextDelta("Hi."), Completed("end_turn")])
    client = signup_client(app, "m-skip@example.com")
    add_key(client)
    tool = create_mcp_tool(client).json()["tool"]
    agent = create_agent(client, tools=[f"custom:{tool['id']}"])

    status, _, _ = run_agent(client, agent["id"])

    assert status == 200
    assert gateway.calls[0]["tools"] == []


def test_exposed_names_are_safe_and_unique():
    spec = McpSpec(id="1", name="docs", description="d", server_url=SERVER_URL)
    infos = [
        McpToolInfo("search.pages", "", {"type": "object"}),
        McpToolInfo("search pages", "", {"type": "object"}),
        McpToolInfo("x" * 80, "", {"type": "object"}),
    ]

    names = [tool.name for tool in mcp_tools(spec, infos, RefusingClient())]

    assert names == ["docs__search_pages", f"docs__{'x' * 58}"]
    assert exposed_name("a b", "c") == "a_b__c"


def test_results_are_flattened_to_text():
    result = mcp_types.CallToolResult(
        content=[
            mcp_types.TextContent(type="text", text="hello"),
            mcp_types.ImageContent(type="image", data="AA==", mimeType="image/png"),
        ]
    )
    output = result_output(result)
    assert output.content == "hello\n[image content omitted]"
    assert not output.is_error

    failed = result_output(
        mcp_types.CallToolResult(
            content=[mcp_types.TextContent(type="text", text="no")], isError=True
        )
    )
    assert failed.is_error
