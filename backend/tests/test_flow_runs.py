"""A JSON flow executed by the engine against real Postgres, with a scripted model."""

import json

import pytest
from db_owner import owner_engine
from flow_helpers import SECRET_HEADER, Workspace, add_node, agent_node, flow, says
from helpers import TEST_KEY, create_agent
from mcp_helpers import use_in_process_server
from sqlalchemy import text

from app.errors import ApiError


@pytest.fixture(autouse=True)
def mcp_server(monkeypatch):
    use_in_process_server(monkeypatch)


@pytest.fixture()
def workspace(app):
    return Workspace(app)


def inline(workspace, node_id="ask", **extra):
    config = {
        "llm_connection_id": workspace.llm_id,
        "model": "claude-sonnet-5-5",
        "system_prompt": "You add numbers.",
        "prompt": "Numbers: {{input}}",
        **extra,
    }
    return agent_node(node_id, **config)


def checkpoint_text() -> str:
    """Everything stored for checkpoints, as one string."""
    parts = []
    with owner_engine.connect() as connection:
        for row in connection.execute(text("select checkpoint, metadata from checkpoints")):
            parts.append(json.dumps([row.checkpoint, row.metadata]))
        for table in ("checkpoint_blobs", "checkpoint_writes"):
            for (blob,) in connection.execute(text(f"select blob from {table}")):
                parts.append(bytes(blob or b"").decode("utf-8", "replace"))
    return "\n".join(parts)


def count(table: str) -> int:
    with owner_engine.connect() as connection:
        return connection.scalar(text(f"select count(*) from {table}"))


def test_a_json_flow_runs_an_inline_agent_then_an_mcp_tool(workspace):
    workspace.model.script = [says("7")]
    document = flow(
        inline(workspace),
        add_node("sum", workspace.mcp_id, a="{{nodes.ask}}", b=5),
        output="Total: {{nodes.sum}}",
    )
    run_id = workspace.start(document)

    status = workspace.execute(run_id)

    run = workspace.run(run_id)
    assert (status, run.status, run.error) == ("succeeded", "succeeded", None)
    assert run.output == "Total: 12"
    assert (run.tokens_in, run.tokens_out) == (10, 3)
    system, prompt = workspace.model.seen[0]
    assert (system.text, prompt.text) == ("You add numbers.", "Numbers: 2 and 3")
    assert workspace.keys_used == [TEST_KEY]


def test_a_saved_agent_is_frozen_into_the_version(workspace):
    agent = create_agent(workspace.client, systemPrompt="Original prompt.")
    workspace.model.script = [says("done")]
    run_id = workspace.start(flow(agent_node("a", agent_id=agent["id"]), output="{{nodes.a}}"))
    workspace.client.patch(
        f"/api/agents/{agent['id']}", json={"version": 1, "systemPrompt": "Changed later."}
    )

    assert workspace.execute(run_id) == "succeeded"

    assert workspace.run(run_id).output == "done"
    assert workspace.model.seen[0][0].text == "Original prompt."


def test_an_agent_step_calls_its_picked_mcp_tools(workspace):
    workspace.model.script = [
        says("Adding. ", tool=("calc__add", {"a": 2, "b": 3})),
        says("It is 5."),
    ]
    picked = [{"connection_id": workspace.mcp_id, "name": "add"}]
    run_id = workspace.start(flow(inline(workspace, tools=picked), output="{{nodes.ask}}"))

    assert workspace.execute(run_id) == "succeeded"

    assert [tool.name for tool in workspace.model.offered[0]] == ["calc__add"]
    result = workspace.model.seen[1][-1]
    assert (result.type, result.text) == ("tool", "5")
    run = workspace.run(run_id)
    assert run.output == "Adding. It is 5."
    assert (run.tokens_in, run.tokens_out) == (20, 6)


def test_an_interrupted_run_resumes_without_repeating_finished_work(workspace):
    class Crash(BaseException):
        """Like a killed worker: nothing handles it, so the run stays `running`."""

    workspace.model.script = [
        says("first"),
        says("", tool=("calc__add", {"a": 1, "b": 1})),
        Crash(),
    ]
    picked = [{"connection_id": workspace.mcp_id, "name": "add"}]
    document = flow(
        inline(workspace, "one"),
        inline(workspace, "two", prompt="{{nodes.one}}", tools=picked),
        output="{{nodes.one}}/{{nodes.two}}",
    )
    run_id = workspace.start(document)
    with pytest.raises(Crash):
        workspace.execute(run_id)
    assert workspace.run(run_id).status == "running"
    # Another worker may not touch it until the dead one's lease runs out.
    assert workspace.execute(run_id, owner="second") == "running"
    workspace.expire_lease(run_id)
    workspace.model.script = [says("second")]
    workspace.model.seen = []

    assert workspace.execute(run_id) == "succeeded"

    assert workspace.run(run_id).output == "first/second"
    # Only the interrupted model call ran again, with the tool result already there.
    assert len(workspace.model.seen) == 1
    assert workspace.model.seen[0][-1].text == "2"
    assert workspace.execute(run_id) == "succeeded"
    assert workspace.model.script == []


def test_secrets_never_reach_a_checkpoint(workspace):
    workspace.model.script = [says("", tool=("calc__add", {"a": 1, "b": 2})), says("3")]
    picked = [{"connection_id": workspace.mcp_id, "name": "add"}]
    run_id = workspace.start(flow(inline(workspace, tools=picked), output="{{nodes.ask}}"))

    assert workspace.execute(run_id) == "succeeded"

    stored = checkpoint_text()
    assert "Numbers: 2 and 3" in stored
    assert TEST_KEY not in stored
    assert SECRET_HEADER not in stored


@pytest.mark.parametrize(
    ("replies", "message"),
    [
        ([says("no", stop_reason="refusal")], "The model declined this request."),
        (
            [says(str(n), tool=("calc__add", {"a": n, "b": n})) for n in range(6)],
            "The agent used too many tool calls in one run.",
        ),
        ([RuntimeError("boom with details")], "The run failed unexpectedly."),
    ],
)
def test_a_failed_step_fails_the_run_with_a_safe_message(workspace, replies, message):
    workspace.model.script = replies
    picked = [{"connection_id": workspace.mcp_id, "name": "add"}]
    run_id = workspace.start(flow(inline(workspace, tools=picked), output="{{nodes.ask}}"))

    assert workspace.execute(run_id) == "failed"

    run = workspace.run(run_id)
    assert (run.error, run.output) == (message, None)


def test_a_paused_turn_is_resumed(workspace):
    workspace.model.script = [says("Searching. ", stop_reason="pause_turn"), says("Found it.")]
    run_id = workspace.start(flow(inline(workspace), output="{{nodes.ask}}"))

    assert workspace.execute(run_id) == "succeeded"

    assert workspace.run(run_id).output == "Searching. Found it."
    assert workspace.model.seen[1][-1].text == "Searching. "


def test_a_missing_model_key_fails_the_run(workspace):
    run_id = workspace.start(flow(inline(workspace), output="{{nodes.ask}}"))
    assert workspace.client.delete(f"/api/connections/{workspace.llm_id}").status_code == 204

    assert workspace.execute(run_id) == "failed"

    assert workspace.run(run_id).error == "Live runs for Anthropic need its API key in Connections."


def test_publishing_numbers_versions(workspace):
    document = flow(inline(workspace), output="x")

    assert [workspace.publish(document).version for _ in range(2)] == [1, 2]


def test_a_flow_cannot_use_another_workspaces_things(app, workspace):
    other = Workspace(app, "other@example.com")
    stranger = create_agent(other.client)
    documents = [
        flow(inline(workspace, llm_connection_id=other.llm_id), output="x"),
        flow(agent_node("a", agent_id=stranger["id"]), output="x"),
        flow(add_node("s", other.mcp_id, a=1, b=1), output="x"),
        flow(inline(workspace, tools=[{"connection_id": other.mcp_id, "name": "add"}]), output="x"),
        # A model key is not a tool server, and the other way round.
        flow(add_node("s", workspace.llm_id, a=1, b=1), output="x"),
    ]

    for document in documents:
        with pytest.raises(ApiError) as caught:
            workspace.publish(document)
        assert caught.value.code == "INVALID_FLOW"


def test_deleting_a_flow_removes_its_runs_and_checkpoints(workspace):
    workspace.model.script = [says("ok")]
    run_id = workspace.start(flow(inline(workspace), output="{{nodes.ask}}"))
    workspace.execute(run_id)
    assert count("checkpoints") > 0

    assert workspace.client.delete(f"/api/workflows/{workspace.flow_id}").status_code == 204

    stored = ("flow_versions", "runs", "checkpoints", "checkpoint_blobs", "checkpoint_writes")
    assert [count(table) for table in stored] == [0, 0, 0, 0, 0]


def test_a_saved_agent_keeps_its_own_tools(workspace):
    tool = workspace.client.post(
        "/api/tools",
        json={
            "kind": "mcp",
            "connectionId": workspace.mcp_id,
            "name": "maths",
            "description": "A calculator server.",
        },
    ).json()["tool"]
    agent = create_agent(workspace.client, tools=[f"custom:{tool['id']}"])
    workspace.model.script = [says("", tool=("maths__add", {"a": 4, "b": 4})), says("8")]
    run_id = workspace.start(flow(agent_node("a", agent_id=agent["id"]), output="{{nodes.a}}"))

    assert workspace.execute(run_id) == "succeeded"

    assert workspace.model.seen[1][-1].text == "8"
    assert workspace.run(run_id).output == "8"


def test_a_failed_tool_step_fails_the_run_and_keeps_earlier_tokens(workspace):
    workspace.model.script = [says("not a number")]
    document = flow(
        inline(workspace), add_node("sum", workspace.mcp_id, a="{{nodes.ask}}", b=1), output="x"
    )
    run_id = workspace.start(document)

    assert workspace.execute(run_id) == "failed"

    run = workspace.run(run_id)
    assert run.error.startswith("Step sum failed:")
    assert (run.tokens_in, run.tokens_out) == (10, 3)
