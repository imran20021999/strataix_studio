"""What a run records, and streaming it: reconnecting replays exactly what was missed."""

import json
import threading
import time
from contextlib import contextmanager

import httpx
import pytest
import redis
import uvicorn
from flow_helpers import SECRET_HEADER, Workspace, add_node, agent_node, flow, says
from helpers import TEST_KEY, signup_client
from langchain_core.messages import AIMessage
from mcp_helpers import use_in_process_server

from app import run_stream
from app.config import get_settings
from app.queue import RunQueue
from app.services import flow_runs
from app.services.run_control import RunLimits


@pytest.fixture(autouse=True)
def mcp_server(monkeypatch):
    use_in_process_server(monkeypatch)


@pytest.fixture()
def workspace(app):
    return Workspace(app)


@pytest.fixture()
def server(app):
    """A real server: the in-process test client cannot leave a stream half read."""
    config = uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    wait_for(lambda: server.started)
    yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    server.should_exit = True
    thread.join(10)


def wait_for(condition, seconds: float = 10) -> None:
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.02)


@contextmanager
def open_stream(server, client, run_id, last_event_id=None):
    headers = {"Last-Event-ID": str(last_event_id)} if last_event_id is not None else {}
    with httpx.stream(
        "GET",
        f"{server}/api/runs/{run_id}/events",
        headers=headers,
        cookies=dict(client.cookies),
        timeout=20,
    ) as response:
        yield response


def frames(response):
    """(id, type, data) for each event; pings are skipped."""
    fields: dict[str, str] = {}
    for line in response.iter_lines():
        if line and not line.startswith(":"):
            name, _, value = line.partition(": ")
            fields[name] = value
        elif not line and fields:
            yield int(fields["id"]), fields["event"], json.loads(fields["data"])
            fields = {}


def agent_flow(workspace):
    step = agent_node(
        "ask",
        llm_connection_id=workspace.llm_id,
        model="claude-sonnet-5-5",
        prompt="{{input}}",
        tools=[{"connection_id": workspace.mcp_id, "name": "add"}],
    )
    return flow(step, output="{{nodes.ask}}")


ADD = ("calc__add", {"a": 2, "b": 3})


def test_a_run_records_what_happened(workspace):
    workspace.model.script = [says("Adding. ", tool=ADD), says("It is 5.")]
    run_id = workspace.start(agent_flow(workspace))

    assert workspace.execute(run_id) == "succeeded"

    events = workspace.events(run_id)
    assert [event.seq for event in events] == list(range(1, len(events) + 1))
    assert [event.type for event in events] == [
        *("start", "node:start", "node:end", "node:start"),
        *("message", "usage", "tool:start", "tool:end", "message", "usage"),
        *("node:end", "node:start", "node:end", "done"),
    ]
    by_type = {event.type: event.payload for event in events}
    assert by_type["tool:start"]["input"] == {"a": 2, "b": 3}
    assert (by_type["tool:end"]["ok"], by_type["tool:end"]["summary"]) == (True, "5")
    assert by_type["usage"] == {"inputTokens": 20, "outputTokens": 6}
    assert by_type["done"] == {"status": "succeeded", "output": "Adding. It is 5.", "error": None}
    recorded = json.dumps([event.payload for event in events])
    assert SECRET_HEADER not in recorded and TEST_KEY not in recorded


def test_parallel_tool_calls_are_numbered_without_gaps(workspace):
    calls = [{"name": ADD[0], "args": {"a": n, "b": n}, "id": f"c{n}"} for n in range(4)]
    workspace.model.script = [AIMessage(content="", tool_calls=calls), says("done")]
    run_id = workspace.start(agent_flow(workspace))

    assert workspace.execute(run_id) == "succeeded"

    events = workspace.events(run_id)
    assert [event.seq for event in events] == list(range(1, len(events) + 1))
    ends = [event.payload["summary"] for event in events if event.type == "tool:end"]
    assert sorted(ends) == ["0", "2", "4", "6"]


def test_long_values_are_cut(workspace):
    workspace.model.script = [says("x" * 20_000)]
    run_id = workspace.start(agent_flow(workspace))

    workspace.execute(run_id)

    message = next(e for e in workspace.events(run_id) if e.type == "message")
    assert len(message.payload["text"]) == 8_001


def test_failures_cancels_and_shutdowns_are_recorded(workspace):
    workspace.model.script = [says("", tool=ADD)]
    failed = workspace.start(agent_flow(workspace))
    workspace.execute(failed, limits=RunLimits(max_steps=1))
    cancelled = workspace.start(agent_flow(workspace))
    with workspace.session() as db:
        flow_runs.cancel_run(db, workspace.user(db), str(cancelled))
    handed_back = workspace.start(agent_flow(workspace))
    stop = threading.Event()

    def shutting_down():
        stop.set()
        return says("", tool=ADD)

    workspace.model.script = [shutting_down]
    workspace.execute(handed_back, stop=stop)

    assert workspace.events(failed)[-1].payload["error"] == "The run passed 1 steps."
    assert [(e.type, e.payload["status"]) for e in workspace.events(cancelled)] == [
        ("done", "cancelled")
    ]
    last = workspace.events(handed_back)[-1]
    assert (last.type, last.payload) == ("status", {"status": "queued"})


def test_reconnecting_replays_exactly_the_missed_events(workspace, server):
    carry_on = threading.Event()

    def slow_answer():
        assert carry_on.wait(20)
        return says("It is 5.")

    workspace.model.script = [says("Adding. ", tool=ADD), slow_answer]
    run_id = workspace.start(agent_flow(workspace))
    worker = threading.Thread(target=workspace.execute, args=(run_id,))
    worker.start()

    seen = []
    with open_stream(server, workspace.client, run_id) as response:
        assert response.headers["content-type"].startswith("text/event-stream")
        for event in frames(response):
            seen.append(event)
            if event[1] == "tool:end":
                break  # the connection drops here, while the run goes on
    carry_on.set()
    worker.join(20)

    with open_stream(server, workspace.client, run_id, seen[-1][0]) as response:
        missed = list(frames(response))
    with open_stream(server, workspace.client, run_id) as response:
        everything = list(frames(response))

    assert seen + missed == everything
    assert [seq for seq, _, _ in everything] == list(range(1, len(everything) + 1))
    assert missed and missed[-1][1] == "done"


def test_a_stream_opened_before_the_run_follows_it_live(workspace, server, monkeypatch):
    # Only a notice can wake the stream in time: polling is far slower than the client's timeout.
    monkeypatch.setattr(run_stream, "POLL_SECONDS", 60.0)
    workspace.model.script = [says("Hello.")]
    run_id = workspace.start(agent_flow(workspace))
    redis_queue = run_queue()

    with open_stream(server, workspace.client, run_id) as response:
        time.sleep(0.5)
        worker = threading.Thread(
            target=workspace.execute, args=(run_id,), kwargs={"notify": redis_queue.notify}
        )
        worker.start()
        received = [name for _, name, _ in frames(response)]
    worker.join(20)

    assert (received[0], received[-1]) == ("start", "done")
    with open_stream(server, workspace.client, run_id, len(received)) as response:
        assert response.status_code == 204


def run_queue() -> RunQueue:
    return RunQueue(redis.Redis.from_url(get_settings().redis_url))


def test_only_the_owner_can_stream_a_run(app, workspace):
    run_id = workspace.start(agent_flow(workspace))
    stranger = signup_client(app, "stranger@example.com")
    path = f"/api/runs/{run_id}/events"

    assert stranger.get(path).status_code == 404
    stranger.cookies.clear()
    assert stranger.get(path).status_code == 401
    bad = workspace.client.get(path, headers={"Last-Event-ID": "abc"})
    assert (bad.status_code, bad.json()["error"]["code"]) == (400, "VALIDATION_ERROR")


def test_a_user_may_hold_five_streams(workspace, server, monkeypatch):
    # No timer can end a stream here, so a freed slot means the disconnect itself was noticed.
    monkeypatch.setattr(run_stream, "PING_SECONDS", 120.0)
    monkeypatch.setattr(run_stream, "POLL_SECONDS", 120.0)
    run_id = workspace.start(flow(add_node("sum", workspace.mcp_id, a=1, b=1), output="x"))
    open_streams = [open_stream(server, workspace.client, run_id) for _ in range(5)]
    for stream in open_streams:
        assert stream.__enter__().status_code == 200

    with open_stream(server, workspace.client, run_id) as sixth:
        assert sixth.status_code == 429
    for stream in open_streams:
        stream.__exit__(None, None, None)

    def freed() -> bool:
        with open_stream(server, workspace.client, run_id) as response:
            return response.status_code == 200

    wait_for(freed)
