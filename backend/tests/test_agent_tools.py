"""Agent-as-tool: one agent hands a task to another of the user's agents."""

import pytest
from helpers import add_key, create_agent, signup_client
from test_live_runs import FakeGateway, install_gateway, run_agent

from app import deps
from app.llm import Completed, ModelError, TextDelta, ToolCall, ToolResultsTurn


@pytest.fixture(autouse=True)
def reset(app):
    yield
    app.dependency_overrides.pop(deps.get_gateway, None)


def create_agent_tool(client, agent_id, name="ask_helper"):
    return client.post(
        "/api/tools",
        json={
            "kind": "agent",
            "agentId": agent_id,
            "name": name,
            "description": "Ask the helper agent.",
        },
    )


def test_agent_tool_is_created_and_returned_with_its_agent(app):
    client = signup_client(app, "a-create@example.com")
    helper = create_agent(client, name="Helper")

    response = create_agent_tool(client, helper["id"])

    assert response.status_code == 201, response.text
    tool = response.json()["tool"]
    assert tool["kind"] == "agent"
    assert tool["agentId"] == helper["id"]
    assert tool["urlTemplate"] == ""


def test_target_must_be_one_of_your_agents(app):
    owner = signup_client(app, "a-owner@example.com")
    foreign = create_agent(owner)
    client = signup_client(app, "a-other@example.com")

    missing = client.post("/api/tools", json={"kind": "agent", "name": "x", "description": "d"})
    assert missing.status_code == 400
    assert "agent_id" in missing.json()["error"]["fields"]

    refused = create_agent_tool(client, foreign["id"])
    assert refused.status_code == 400
    assert refused.json()["error"]["fields"]["agent_id"] == "Unknown agent."


def test_the_target_agent_can_be_changed_but_not_the_kind(app):
    client = signup_client(app, "a-patch@example.com")
    first = create_agent(client, name="First")
    second = create_agent(client, name="Second")
    tool = create_agent_tool(client, first["id"]).json()["tool"]

    patched = client.patch(f"/api/tools/{tool['id']}", json={"version": 1, "agentId": second["id"]})
    assert patched.status_code == 200
    assert patched.json()["tool"]["agentId"] == second["id"]

    kind = client.patch(f"/api/tools/{tool['id']}", json={"version": 2, "kind": "http"})
    assert kind.status_code == 400


def _setup_run(app, email, sub_rounds):
    sub_gateway = FakeGateway(rounds=sub_rounds)
    deps_cached = deps._cached_gateway
    deps._cached_gateway = lambda provider_id, api_key: sub_gateway  # type: ignore[assignment]
    client = signup_client(app, email)
    add_key(client)
    helper = create_agent(client, name="Helper", systemPrompt="You are the helper.")
    tool = create_agent_tool(client, helper["id"]).json()["tool"]
    main = create_agent(client, name="Main", tools=[f"custom:{tool['id']}"])
    return client, helper, main, sub_gateway, deps_cached


def test_run_delegates_the_task_and_returns_the_reply(app):
    client = None
    cached = deps._cached_gateway
    try:
        gateway = install_gateway(
            app,
            rounds=[
                [ToolCall("c1", "ask_helper", {"task": "Summarise X"}), Completed("tool_use")],
                [TextDelta("Done."), Completed("end_turn")],
            ],
        )
        client, helper, main, sub, _ = _setup_run(
            app,
            "a-run@example.com",
            [[TextDelta("X is "), TextDelta("fine."), Completed("end_turn")]],
        )
        status, frames, _ = run_agent(client, main["id"])
    finally:
        deps._cached_gateway = cached

    assert status == 200
    assert frames[2][1] == {
        "id": "c1",
        "name": "ask_helper",
        "ok": True,
        "summary": "10 characters",
    }
    assert gateway.calls[0]["tools"] == ["ask_helper"]
    result_turn = gateway.calls[1]["turns"][-1]
    assert isinstance(result_turn, ToolResultsTurn)
    assert result_turn.results[0].content == "X is fine."
    # The helper saw only the task, with its own prompt and no tools of its own.
    assert sub.calls[0]["system_prompt"] == "You are the helper."
    assert sub.calls[0]["tools"] == []
    assert [turn.text for turn in sub.calls[0]["turns"]] == ["Summarise X"]


def test_failures_become_error_results_not_crashes(app):
    cached = deps._cached_gateway
    try:
        gateway = install_gateway(
            app,
            rounds=[
                [ToolCall("c1", "ask_helper", {"task": "Hi"}), Completed("tool_use")],
                [TextDelta("Sorry."), Completed("end_turn")],
            ],
        )
        client = None
        sub_gateway = FakeGateway(error=ModelError("MODEL_RATE_LIMITED", "Busy."))
        deps._cached_gateway = lambda provider_id, api_key: sub_gateway  # type: ignore[assignment]
        client = signup_client(app, "a-fail@example.com")
        add_key(client)
        helper = create_agent(client, name="Helper")
        tool = create_agent_tool(client, helper["id"]).json()["tool"]
        main = create_agent(client, tools=[f"custom:{tool['id']}"])
        status, frames, _ = run_agent(client, main["id"])
    finally:
        deps._cached_gateway = cached

    assert status == 200
    assert frames[2][1]["ok"] is False
    result_turn = gateway.calls[1]["turns"][-1]
    assert "Busy." in result_turn.results[0].content


def test_a_deleted_target_is_reported_to_the_model(app):
    cached = deps._cached_gateway
    try:
        gateway = install_gateway(
            app,
            rounds=[
                [ToolCall("c1", "ask_helper", {"task": "Hi"}), Completed("tool_use")],
                [TextDelta("Oh."), Completed("end_turn")],
            ],
        )
        client, helper, main, _, _ = _setup_run(app, "a-gone@example.com", [[]])
        assert client.delete(f"/api/agents/{helper['id']}").status_code == 204
        status, frames, _ = run_agent(client, main["id"])
    finally:
        deps._cached_gateway = cached

    assert status == 200
    assert frames[2][1]["ok"] is False
    assert "no longer exists" in gateway.calls[1]["turns"][-1].results[0].content


def test_without_the_provider_key_the_tool_reports_it(app):
    gateway = install_gateway(
        app,
        rounds=[
            [ToolCall("c1", "ask_helper", {"task": "Hi"}), Completed("tool_use")],
            [TextDelta("Ok."), Completed("end_turn")],
        ],
    )
    client = signup_client(app, "a-nokey@example.com")
    helper = create_agent(client, name="Helper")
    tool = create_agent_tool(client, helper["id"]).json()["tool"]
    main = create_agent(client, tools=[f"custom:{tool['id']}"])

    status, frames, _ = run_agent(client, main["id"])

    assert status == 200
    assert frames[2][1]["ok"] is False
    assert "no key in Connections" in gateway.calls[1]["turns"][-1].results[0].content
