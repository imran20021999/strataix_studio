"""Custom tools that use any HTTP method, stored headers and a JSON body.

HTTP calls go to a fake transport, so no test reaches a real API.
"""

import json
from collections.abc import Callable

import httpx
import pytest
from helpers import create_agent, signup_client
from test_live_runs import install_gateway, install_settings, run_agent

from app import deps
from app.config import get_settings
from app.llm import Completed, TextDelta, ToolCall
from app.tools import http_request

HOST = "api.example.com"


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
        "respond": lambda request: httpx.Response(200, content=b'{"ok":true}')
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


def _tool_body(**overrides):
    body = {
        "name": "create_refund",
        "description": "Create a refund for an order.",
        "urlTemplate": f"https://{HOST}/orders/{{order_id}}/refunds",
        "parameters": [
            {"name": "order_id", "type": "string", "description": "Order id", "required": True},
            {"name": "note", "type": "string", "description": "Reason"},
            {"name": "dry_run", "type": "boolean", "description": "Test only"},
        ],
        "method": "POST",
        "headers": {"Authorization": "Bearer test-token"},
        "body": {"orderId": "{order_id}", "priority": 2, "note": "{note}"},
    }
    body.update(overrides)
    return body


def _create(client, **overrides):
    response = client.post("/api/tools", json=_tool_body(**overrides))
    assert response.status_code == 201, response.text
    return response.json()["tool"]


def test_post_sends_typed_json_body_headers_and_query(app, fake_api):
    seen, _ = fake_api
    install_gateway(
        app,
        rounds=[
            [
                ToolCall(
                    "call_1",
                    "create_refund",
                    {"order_id": "42", "note": "Rush", "dry_run": True},
                ),
                Completed("tool_use"),
            ],
            [TextDelta("Refunded."), Completed("end_turn")],
        ],
    )
    install_settings(app, tool_http_allowed_hosts=HOST)
    client = signup_client(app, "requests-post@example.com")
    tool = _create(client)
    agent = create_agent(client, tools=[f"custom:{tool['id']}"])

    _, frames, _ = run_agent(client, agent["id"])

    request = seen[0]
    assert request.method == "POST"
    assert str(request.url) == f"https://{HOST}/orders/42/refunds?dry_run=true"
    assert json.loads(request.content) == {"orderId": "42", "priority": 2, "note": "Rush"}
    assert request.headers["authorization"] == "Bearer test-token"
    assert request.headers["content-type"] == "application/json"
    end = next(data for name, data in frames if name == "tool:end")
    assert end == {"id": "call_1", "name": "create_refund", "ok": True, "summary": "HTTP 200"}


def test_delete_uses_the_path_and_sends_no_body(app, fake_api):
    seen, state = fake_api
    state["respond"] = lambda request: httpx.Response(204)
    install_gateway(
        app,
        rounds=[
            [ToolCall("call_2", "cancel_order", {"order_id": "7"}), Completed("tool_use")],
            [TextDelta("Cancelled."), Completed("end_turn")],
        ],
    )
    install_settings(app, tool_http_allowed_hosts=HOST)
    client = signup_client(app, "requests-delete@example.com")
    tool = _create(
        client,
        name="cancel_order",
        urlTemplate=f"https://{HOST}/orders/{{order_id}}",
        parameters=[
            {"name": "order_id", "type": "string", "description": "Order id", "required": True}
        ],
        method="DELETE",
        headers={"X-Api-Key": "key-123"},
        body={},
    )
    agent = create_agent(client, tools=[f"custom:{tool['id']}"])

    _, frames, _ = run_agent(client, agent["id"])

    assert seen[0].method == "DELETE"
    assert str(seen[0].url) == f"https://{HOST}/orders/7"
    assert seen[0].headers["x-api-key"] == "key-123"
    assert seen[0].content == b""
    end = next(data for name, data in frames if name == "tool:end")
    assert end["summary"] == "HTTP 204"


def test_post_on_a_refused_host_makes_no_request(app, fake_api):
    seen, _ = fake_api
    install_gateway(
        app,
        rounds=[
            [
                ToolCall("call_3", "create_refund", {"order_id": "1", "note": "x"}),
                Completed("tool_use"),
            ],
            [TextDelta("Refused."), Completed("end_turn")],
        ],
    )
    install_settings(app, tool_http_allowed_hosts="other.example.com")
    client = signup_client(app, "requests-refused@example.com")
    tool = _create(client)
    agent = create_agent(client, tools=[f"custom:{tool['id']}"])

    _, frames, _ = run_agent(client, agent["id"])

    assert seen == []
    end = next(data for name, data in frames if name == "tool:end")
    assert end["summary"] == "Blocked"


def test_stored_method_headers_and_body_round_trip(app):
    client = signup_client(app, "requests-roundtrip@example.com")
    tool = _create(client)

    fetched = client.get(f"/api/tools/{tool['id']}").json()["tool"]

    assert fetched["method"] == "POST"
    assert fetched["headers"] == {"Authorization": "********"}
    assert fetched["body"] == {"orderId": "{order_id}", "priority": 2, "note": "{note}"}


def test_rejects_a_body_on_get(app):
    client = signup_client(app, "requests-get-body@example.com")

    response = client.post("/api/tools", json=_tool_body(name="lookup", method="GET"))

    assert response.status_code == 400
    assert "body" in response.json()["error"]["fields"]


def test_rejects_forbidden_headers(app):
    client = signup_client(app, "requests-headers@example.com")

    response = client.post(
        "/api/tools", json=_tool_body(name="hosted", headers={"Host": "evil.example.net"})
    )

    assert response.status_code == 400
    assert "headers" in response.json()["error"]["fields"]


def test_rejects_body_placeholders_without_an_input(app):
    client = signup_client(app, "requests-placeholder@example.com")

    response = client.post(
        "/api/tools", json=_tool_body(name="unknown_input", body={"amount": "{amount}"})
    )

    assert response.status_code == 400
    assert "body" in response.json()["error"]["fields"]


def test_patch_rejects_switching_a_body_tool_to_get(app):
    client = signup_client(app, "requests-patch-get@example.com")
    tool = _create(client)

    response = client.patch(f"/api/tools/{tool['id']}", json={"version": 1, "method": "GET"})

    assert response.status_code == 400
    assert "body" in response.json()["error"]["fields"]


def _patch(client, tool, **fields):
    return client.patch(f"/api/tools/{tool['id']}", json={"version": tool["version"], **fields})


def test_sending_the_mask_back_keeps_the_stored_header(app, fake_api):
    seen, _ = fake_api
    install_gateway(
        app,
        rounds=[
            [ToolCall("c", "create_refund", {"order_id": "1", "note": "x"}), Completed("tool_use")],
            [TextDelta("Ok."), Completed("end_turn")],
        ],
    )
    install_settings(app, tool_http_allowed_hosts=HOST)
    client = signup_client(app, "requests-mask@example.com")
    tool = _create(client)

    kept = _patch(client, tool, headers={"Authorization": "********", "X-Team": "ops"})
    assert kept.status_code == 200, kept.text
    agent = create_agent(client, tools=[f"custom:{tool['id']}"])
    run_agent(client, agent["id"])

    assert seen[0].headers["authorization"] == "Bearer test-token"
    assert seen[0].headers["x-team"] == "ops"


def test_a_new_host_needs_the_header_values_again(app):
    client = signup_client(app, "requests-move@example.com")
    tool = _create(client)
    elsewhere = "https://attacker.example.net/orders/{order_id}/refunds"

    silent = _patch(client, tool, urlTemplate=elsewhere)
    masked = _patch(client, tool, urlTemplate=elsewhere, headers={"Authorization": "********"})
    retyped = _patch(client, tool, urlTemplate=elsewhere, headers={"Authorization": "Bearer new"})

    assert silent.status_code == 400
    assert masked.status_code == 400
    assert "headers" in masked.json()["error"]["fields"]
    assert retyped.status_code == 200, retyped.text


def test_a_mask_cannot_be_used_as_a_new_value(app):
    client = signup_client(app, "requests-newmask@example.com")

    response = client.post("/api/tools", json=_tool_body(headers={"Authorization": "********"}))

    assert response.status_code == 400
