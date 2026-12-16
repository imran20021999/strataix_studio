"""The tool loop: model requests a tool, the server runs it, the result goes back to the model.

HTTP calls are routed to a fake transport, so no test reaches a real API.
"""

from collections.abc import Callable

import httpx
import pytest
from helpers import create_agent, signup_client
from test_live_runs import install_gateway, install_settings, run_agent

from app import deps
from app.config import get_settings
from app.llm import (
    AssistantTurn,
    Completed,
    TextDelta,
    ToolCall,
    ToolResult,
    ToolResultsTurn,
    UserTurn,
)
from app.tools import http_request

HOST = "api.example.com"
CALL = ToolCall("call_1", "http_request", {"url": f"https://{HOST}/orders/1"})


@pytest.fixture(autouse=True)
def reset_overrides(app):
    yield
    app.dependency_overrides.pop(deps.get_gateway, None)
    app.dependency_overrides.pop(get_settings, None)


@pytest.fixture()
def fake_api(monkeypatch):
    """Record outgoing requests; `respond` decides what the fake API returns."""
    seen: list[httpx.Request] = []
    state: dict[str, Callable[[httpx.Request], httpx.Response]] = {
        "respond": lambda request: httpx.Response(200, content=b'{"status":"shipped"}')
    }

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return state["respond"](request)

    def client() -> httpx.Client:
        return httpx.Client(
            transport=httpx.MockTransport(handler), timeout=10.0, follow_redirects=False
        )

    monkeypatch.setattr(http_request, "_client", client)
    return seen, state


def _names(frames):
    return [name for name, _ in frames]


def test_tool_loop_runs_the_tool_and_answers(app, fake_api):
    seen, _ = fake_api
    gateway = install_gateway(
        app,
        rounds=[[CALL, Completed("tool_use")], [TextDelta("Shipped."), Completed("end_turn")]],
    )
    install_settings(app, tool_http_allowed_hosts=HOST)
    client = signup_client(app, "tools-happy@example.com")
    agent = create_agent(client, tools=["http_request"])

    status, frames, _ = run_agent(client, agent["id"])

    assert status == 200
    assert _names(frames) == ["start", "tool:start", "tool:end", "delta", "done"]
    assert frames[1][1] == {"id": "call_1", "name": "http_request", "input": CALL.input}
    assert frames[2][1] == {
        "id": "call_1",
        "name": "http_request",
        "ok": True,
        "summary": "HTTP 200",
    }
    assert frames[-1][1]["status"] == "completed"

    assert len(seen) == 1
    assert str(seen[0].url) == f"https://{HOST}/orders/1"
    assert seen[0].method == "GET"

    # The second model round sees the tool call and its result.
    assert gateway.calls[0]["tools"] == ["http_request"]
    second_turns = gateway.calls[1]["turns"]
    assert second_turns == [
        UserTurn("Hello"),
        AssistantTurn("", (CALL,)),
        ToolResultsTurn((ToolResult("call_1", 'HTTP 200\n{"status":"shipped"}', is_error=False),)),
    ]


def test_round_limit_ends_the_run_with_a_safe_error(app, fake_api):
    gateway = install_gateway(app, rounds=[[CALL, Completed("tool_use")]])
    install_settings(app, tool_http_allowed_hosts=HOST)
    client = signup_client(app, "tools-limit@example.com")
    agent = create_agent(client, tools=["http_request"])

    _, frames, _ = run_agent(client, agent["id"])

    assert _names(frames).count("tool:start") == 5
    assert len(gateway.calls) == 6
    done = frames[-1][1]
    assert done["status"] == "failed"
    assert done["error"]["code"] == "TOOL_LOOP_LIMIT"


def test_unknown_tool_is_reported_and_the_run_continues(app, fake_api):
    gateway = install_gateway(
        app,
        rounds=[
            [ToolCall("x", "mystery", {}), Completed("tool_use")],
            [TextDelta("Done."), Completed("end_turn")],
        ],
    )
    install_settings(app, tool_http_allowed_hosts=HOST)
    client = signup_client(app, "tools-unknown@example.com")
    agent = create_agent(client, tools=["http_request"])

    _, frames, _ = run_agent(client, agent["id"])

    end = next(data for name, data in frames if name == "tool:end")
    assert end["ok"] is False
    assert frames[-1][1]["status"] == "completed"
    assert len(gateway.calls) == 2


def test_disallowed_host_is_refused_without_a_request(app, fake_api):
    seen, _ = fake_api
    install_gateway(
        app,
        rounds=[
            [
                ToolCall("c", "http_request", {"url": "https://evil.example.net/x"}),
                Completed("tool_use"),
            ],
            [TextDelta("Refused."), Completed("end_turn")],
        ],
    )
    install_settings(app, tool_http_allowed_hosts=HOST)
    client = signup_client(app, "tools-blocked@example.com")
    agent = create_agent(client, tools=["http_request"])

    _, frames, _ = run_agent(client, agent["id"])

    assert seen == []
    end = next(data for name, data in frames if name == "tool:end")
    assert end["ok"] is False
    assert end["summary"] == "Blocked"


def test_tool_is_not_offered_when_no_hosts_are_allowed(app, fake_api):
    gateway = install_gateway(app, rounds=[[TextDelta("Hi"), Completed("end_turn")]])
    install_settings(app)
    client = signup_client(app, "tools-nohosts@example.com")
    agent = create_agent(client, tools=["http_request"])

    run_agent(client, agent["id"])

    assert gateway.calls[0]["tools"] == []


def test_timeout_becomes_an_error_result(app, fake_api):
    seen, state = fake_api

    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("too slow", request=request)

    state["respond"] = slow
    gateway = install_gateway(
        app,
        rounds=[[CALL, Completed("tool_use")], [TextDelta("Sorry."), Completed("end_turn")]],
    )
    install_settings(app, tool_http_allowed_hosts=HOST)
    client = signup_client(app, "tools-timeout@example.com")
    agent = create_agent(client, tools=["http_request"])

    _, frames, _ = run_agent(client, agent["id"])

    end = next(data for name, data in frames if name == "tool:end")
    assert end["ok"] is False
    assert end["summary"] == "Timed out"
    assert gateway.calls[1]["turns"][-1] == ToolResultsTurn(
        (ToolResult("call_1", "The request timed out.", is_error=True),)
    )


def _create_custom_tool(client, url_template: str) -> str:
    response = client.post(
        "/api/tools",
        json={
            "name": "order_status",
            "description": "Look up an order's status.",
            "urlTemplate": url_template,
            "parameters": [
                {"name": "order_id", "type": "string", "description": "Order id", "required": True},
                {"name": "expand", "type": "boolean", "description": "Include items"},
            ],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["tool"]["id"]


def test_custom_tool_fills_the_url_and_runs(app, fake_api):
    seen, _ = fake_api
    gateway = install_gateway(
        app,
        rounds=[
            [
                ToolCall("call_9", "order_status", {"order_id": "a/b", "expand": True}),
                Completed("tool_use"),
            ],
            [TextDelta("Shipped."), Completed("end_turn")],
        ],
    )
    install_settings(app, tool_http_allowed_hosts=HOST)
    client = signup_client(app, "tools-custom-run@example.com")
    tool_id = _create_custom_tool(client, f"https://{HOST}/orders/{{order_id}}")
    agent = create_agent(client, tools=[f"custom:{tool_id}"])

    status, frames, _ = run_agent(client, agent["id"])

    assert status == 200
    assert frames[2][1]["ok"] is True
    assert str(seen[0].url) == f"https://{HOST}/orders/a%2Fb?expand=true"
    assert gateway.calls[0]["tools"] == ["order_status"]


def test_custom_tool_on_a_refused_host_makes_no_request(app, fake_api):
    seen, _ = fake_api
    install_gateway(
        app,
        rounds=[
            [ToolCall("call_8", "order_status", {"order_id": "1"}), Completed("tool_use")],
            [TextDelta("Done."), Completed("end_turn")],
        ],
    )
    install_settings(app, tool_http_allowed_hosts=HOST)
    client = signup_client(app, "tools-custom-blocked@example.com")
    tool_id = _create_custom_tool(client, "https://other.example.net/orders/{order_id}")
    agent = create_agent(client, tools=[f"custom:{tool_id}"])

    _, frames, _ = run_agent(client, agent["id"])

    assert frames[2][1]["ok"] is False
    assert frames[2][1]["summary"] == "Blocked"
    assert seen == []
