"""Leases, limits, cancellation and shutdown for claimed runs."""

import threading

import httpx
import pytest
from db_owner import owner_engine
from flow_helpers import Workspace, add_node, agent_node, flow, says, sql_as_owner
from mcp_helpers import ALLOWED, SERVER_URL, use_in_process_server
from sqlalchemy import text

from app.engine.errors import RunInterrupted
from app.engine.mcp_adapter import AdapterMcpClient
from app.services import flow_runs
from app.services.run_control import RunLimits
from app.services.run_execution import execute_run
from app.tools import CustomHttpSpec, McpServer, http_request
from app.tools.context import idempotency_key
from app.tools.custom_http import custom_http_tool


@pytest.fixture(autouse=True)
def mcp_server(monkeypatch):
    use_in_process_server(monkeypatch)


@pytest.fixture()
def workspace(app):
    return Workspace(app)


def ask(workspace, node_id="ask", tools=True):
    picked = [{"connection_id": workspace.mcp_id, "name": "add"}] if tools else []
    return agent_node(
        node_id,
        llm_connection_id=workspace.llm_id,
        model="claude-sonnet-5-5",
        prompt="{{input}}",
        tools=picked,
    )


def one_step(workspace, **kwargs):
    return flow(ask(workspace, **kwargs), output="{{nodes.ask}}")


def calls(count):
    return [says(str(n), tool=("calc__add", {"a": n, "b": n})) for n in range(count)]


def cancel(workspace, run_id):
    with workspace.session() as db:
        flow_runs.cancel_run(db, workspace.user(db), str(run_id))


def test_a_run_held_by_another_worker_is_left_alone(workspace):
    run_id = workspace.start(one_step(workspace))
    sql_as_owner(
        "update runs set status = 'running', lease_owner = 'other', "
        "lease_expires_at = now() + interval '1 min'",
        run_id,
    )

    assert workspace.execute(run_id) == "running"

    assert workspace.model.seen == []
    assert workspace.run(run_id).lease_owner == "other"


def test_a_worker_that_lost_its_lease_stops_and_records_nothing(workspace):
    def taken_over():
        sql_as_owner("update runs set lease_owner = 'other'", run_id)
        return says("", tool=("calc__add", {"a": 1, "b": 1}))

    workspace.model.script = [taken_over]
    run_id = workspace.start(one_step(workspace))

    assert workspace.execute(run_id) == "running"

    assert [event.type for event in workspace.events(run_id)] == [
        "start",
        "node:start",
        "node:end",
        "node:start",
    ]
    run = workspace.run(run_id)
    assert (run.status, run.lease_owner, run.output, run.error) == ("running", "other", None, None)
    with owner_engine.connect() as connection:
        assert connection.scalar(text("select count(*) from tool_calls")) == 0


def test_a_run_interrupted_three_times_fails(workspace):
    run_id = workspace.start(one_step(workspace))
    sql_as_owner("update runs set status = 'running', attempts = 3", run_id)

    assert workspace.execute(run_id) == "failed"

    assert workspace.run(run_id).error == "The run was interrupted 3 times."
    assert workspace.model.seen == []


@pytest.mark.parametrize(
    ("limits", "message"),
    [
        (RunLimits(max_steps=2), "The run passed 2 steps."),
        (RunLimits(max_tokens=20), "The run used over 20 tokens."),
        (RunLimits(timeout_seconds=0), "The run took over 0 seconds."),
    ],
)
def test_each_limit_fails_the_run(workspace, limits, message):
    workspace.model.script = calls(4)
    run_id = workspace.start(one_step(workspace))

    assert workspace.execute(run_id, limits=limits) == "failed"

    assert workspace.run(run_id).error == message


def test_tokens_and_steps_are_counted_as_the_run_goes(workspace):
    workspace.model.script = [*calls(1), says("done")]
    run_id = workspace.start(one_step(workspace))

    assert workspace.execute(run_id) == "succeeded"

    run = workspace.run(run_id)
    # Two model calls and one tool call.
    assert (run.steps_used, run.tokens_in, run.tokens_out) == (3, 20, 6)
    assert (run.attempts, run.lease_owner, run.lease_expires_at) == (1, None, None)
    assert run.active_seconds > 0


def test_a_workspace_over_its_limit_waits_and_is_queued_when_a_slot_frees(workspace):
    workspace.model.script = [says("first")]
    first = workspace.start(one_step(workspace))
    second = workspace.start(one_step(workspace))
    with owner_engine.begin() as connection:
        connection.execute(text("update tenants set max_concurrent_runs = 1"))
    sql_as_owner(
        "update runs set status = 'running', lease_owner = 'other', "
        "lease_expires_at = now() + interval '1 min'",
        first,
    )

    assert workspace.execute(second) == "queued"
    workspace.expire_lease(first)
    outcome = execute_run(workspace.worker(), workspace.tenant_id, first)

    assert (outcome.status, outcome.next_run_id) == ("succeeded", second)


def test_cancelling_a_queued_run_stops_it_before_it_starts(workspace):
    run_id = workspace.start(one_step(workspace))
    cancel(workspace, run_id)

    assert workspace.execute(run_id) == "cancelled"

    assert workspace.model.seen == []


def test_cancelling_a_running_run_stops_it_at_the_next_step(workspace):
    def cancelled_meanwhile():
        cancel(workspace, run_id)
        return says("", tool=("calc__add", {"a": 1, "b": 1}))

    workspace.model.script = [cancelled_meanwhile]
    run_id = workspace.start(one_step(workspace))

    assert workspace.execute(run_id) == "cancelled"

    assert workspace.run(run_id).output is None
    cancel(workspace, run_id)
    assert workspace.run(run_id).status == "cancelled"


def test_a_shutdown_hands_the_run_back_without_using_an_attempt(workspace):
    stop = threading.Event()

    def shutting_down():
        stop.set()
        return says("", tool=("calc__add", {"a": 1, "b": 1}))

    workspace.model.script = [shutting_down, says("2")]
    run_id = workspace.start(one_step(workspace))

    assert workspace.execute(run_id, stop=stop) == "queued"
    run = workspace.run(run_id)
    assert (run.attempts, run.lease_owner) == (0, None)

    assert workspace.execute(run_id) == "succeeded"
    # The model call made before the shutdown was not repeated.
    assert len(workspace.model.seen) == 2


def test_a_finished_tool_call_returns_its_stored_result(workspace):
    """A crash after the last step, before the run's result was saved."""
    document = flow(add_node("sum", workspace.mcp_id, a=2, b=3), output="{{nodes.sum}}")
    run_id = workspace.start(document)
    assert workspace.execute(run_id) == "succeeded"
    sql_as_owner("update runs set status = 'queued', output = null", run_id)

    assert workspace.execute(run_id) == "succeeded"

    assert workspace.run(run_id).output == "5"


def test_an_interrupted_exception_carries_its_reason():
    assert RunInterrupted("shutdown").reason == "shutdown"


def test_an_http_call_that_changes_things_carries_an_idempotency_key():
    seen: list[dict[str, str]] = []

    def answer(request):
        seen.append(dict(request.headers))
        return httpx.Response(200, text="ok")

    def tool(method, headers=None):
        spec = CustomHttpSpec(
            id="1",
            name="t",
            description="d",
            url_template="https://api.example.com/x",
            parameters=(),
            method=method,
            headers=headers or {},
        )
        return custom_http_tool(spec, frozenset({"api.example.com"}))

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            http_request, "_client", lambda: httpx.Client(transport=httpx.MockTransport(answer))
        )
        token = idempotency_key.set("run-key")
        try:
            tool("POST").run({})
            tool("GET").run({})
            tool("POST", {"Idempotency-Key": "their own"}).run({})
        finally:
            idempotency_key.reset(token)

    assert [headers.get("idempotency-key") for headers in seen] == ["run-key", None, "their own"]
    assert (tool("GET").read_only, tool("POST").read_only) == (True, False)


def test_the_mcp_read_only_hint_is_read(workspace):
    client = AdapterMcpClient(ALLOWED)
    hints = {info.name: info.read_only for info in client.list_tools(McpServer(url=SERVER_URL))}

    assert hints == {"add": True, "whoami": False}
