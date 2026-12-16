"""Killing a worker mid-run must not repeat a completed tool call (milestone 5's done-when)."""

import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
import redis
from flow_helpers import Workspace, add_node, agent_node, flow
from worker_process import LEASE_SECONDS, build_worker

from app.config import get_settings
from app.db import SessionLocal
from app.queue import RunQueue
from app.worker.consumer import consume, handle
from app.worker.reaper import reap

TESTS = Path(__file__).parent
STREAM = "studio:test:recovery"


@pytest.fixture()
def queue():
    client = redis.Redis.from_url(get_settings().redis_url)
    client.flushdb()
    queue = RunQueue(client, STREAM)
    queue.create_group()
    return queue


@pytest.fixture()
def workspace(app):
    return Workspace(app)


def agent_flow(workspace):
    step = agent_node(
        "work",
        llm_connection_id=workspace.llm_id,
        model="claude-sonnet-5-5",
        prompt="{{input}}",
        tools=[{"connection_id": workspace.mcp_id, "name": "record"}],
    )
    return flow(step, output="{{nodes.work}}")


def tool_node_flow(workspace):
    node = add_node("work", workspace.mcp_id)
    node["config"]["tool"] = "record"
    return flow(node, output="tool said {{nodes.work}}")


def kill_a_worker(workspace, queue, tmp_path, document, hang_at, read_only=False):
    """Start a worker process on the run, and SIGKILL it once it reaches the hang point."""
    run_id = workspace.start(document)
    queue.add(workspace.tenant_id, run_id)
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(TESTS.parent), str(TESTS)])}
    script = str(TESTS / "worker_process.py")
    process = subprocess.Popen(
        [sys.executable, script, str(tmp_path), hang_at, "1" if read_only else "0", STREAM],
        cwd=TESTS,
        env=env,
    )
    try:
        deadline = time.monotonic() + 60
        while not (tmp_path / "ready").exists():
            assert process.poll() is None, "the worker exited early"
            run = workspace.run(run_id)
            assert time.monotonic() < deadline, f"hang point not reached: {run.status} {run.error}"
            time.sleep(0.05)
    finally:
        process.send_signal(signal.SIGKILL)
        process.wait()
    assert workspace.run(run_id).status == "running"
    return run_id


def recover(workspace, queue, tmp_path, run_id, read_only=False):
    """The reaper finds the dead worker's run, and a second worker takes it from the queue."""
    time.sleep(LEASE_SECONDS + 0.5)
    assert reap(SessionLocal, queue, queued_seconds=3600) == 1
    worker = build_worker(tmp_path, "nowhere", read_only)
    for _ in range(2):  # the dead worker's message was never acknowledged, so only ours is new
        for message in queue.read(worker.owner, 100):
            handle(queue, worker, message)
    return workspace.run(run_id)


def check_events(workspace, run_id, *, tool_ends: int = 1) -> None:
    """Numbering carried on across both workers, and no tool call was announced twice."""
    events = workspace.events(run_id)
    types = [event.type for event in events]
    assert [event.seq for event in events] == list(range(1, len(events) + 1))
    assert (types.count("start"), types.count("done"), types[-1]) == (2, 1, "done")
    assert (types.count("tool:start"), types.count("tool:end")) == (1, tool_ends)


def calls(tmp_path) -> int:
    return len((tmp_path / "calls").read_text().splitlines())


@pytest.mark.parametrize(
    ("document", "hang_at"),
    [
        (agent_flow, "next_model_call"),
        (agent_flow, "after_tool"),
        (tool_node_flow, "after_tool"),
    ],
)
def test_a_completed_tool_call_is_not_repeated(workspace, queue, tmp_path, document, hang_at):
    run_id = kill_a_worker(workspace, queue, tmp_path, document(workspace), hang_at)

    run = recover(workspace, queue, tmp_path, run_id)

    assert (run.status, run.output, run.attempts) == ("succeeded", "tool said recorded", 2)
    assert calls(tmp_path) == 1
    check_events(workspace, run_id)


@pytest.mark.parametrize("document", [agent_flow, tool_node_flow])
def test_a_cut_off_read_only_call_is_made_again(workspace, queue, tmp_path, document):
    run_id = kill_a_worker(
        workspace, queue, tmp_path, document(workspace), "during_tool", read_only=True
    )

    run = recover(workspace, queue, tmp_path, run_id, read_only=True)

    assert run.status == "succeeded"
    assert calls(tmp_path) == 2
    check_events(workspace, run_id)


@pytest.mark.parametrize("document", [agent_flow, tool_node_flow])
def test_a_cut_off_call_that_changes_things_needs_review(workspace, queue, tmp_path, document):
    run_id = kill_a_worker(workspace, queue, tmp_path, document(workspace), "during_tool")

    run = recover(workspace, queue, tmp_path, run_id)

    assert run.status == "needs_review"
    assert "may already have happened" in run.error
    assert calls(tmp_path) == 1
    check_events(workspace, run_id, tool_ends=0)


def test_two_workers_on_one_queue_run_every_run_exactly_once(workspace, queue, tmp_path):
    """Replicas share the queue: each run is taken by one worker and its tool call happens once."""
    run_ids = [workspace.start(tool_node_flow(workspace)) for _ in range(4)]
    for run_id in run_ids:
        queue.add(workspace.tenant_id, run_id)
    workers = [
        build_worker(tmp_path, "nowhere", True, owner=f"replica-{number}") for number in (1, 2)
    ]
    threads = [
        threading.Thread(target=consume, args=(queue, worker), daemon=True) for worker in workers
    ]
    for thread in threads:
        thread.start()
    try:
        deadline = time.monotonic() + 60
        while any(workspace.run(run_id).status != "succeeded" for run_id in run_ids):
            assert time.monotonic() < deadline, [workspace.run(r).status for r in run_ids]
            time.sleep(0.1)
    finally:
        for worker in workers:
            worker.stop.set()
        for thread in threads:
            thread.join(10)

    assert calls(tmp_path) == len(run_ids)
    for run_id in run_ids:
        types = [event.type for event in workspace.events(run_id)]
        assert (types.count("start"), types.count("done")) == (1, 1)
