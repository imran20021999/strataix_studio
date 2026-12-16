"""Publishing, starting, reading and cancelling runs over HTTP, and the queue behind them."""

import pytest
import redis
from fastapi.testclient import TestClient
from flow_helpers import SECRET_HEADER, Workspace, add_node, flow
from helpers import TEST_KEY, signup_client
from mcp_helpers import use_in_process_server

from app.config import get_settings
from app.db import SessionLocal
from app.main import create_app
from app.queue import STREAM, RunQueue
from app.worker.consumer import handle
from app.worker.reaper import reap


@pytest.fixture(autouse=True)
def mcp_server(monkeypatch):
    use_in_process_server(monkeypatch)


@pytest.fixture()
def queue():
    client = redis.Redis.from_url(get_settings().redis_url)
    client.flushdb()
    queue = RunQueue(client)
    queue.create_group()
    return queue


@pytest.fixture()
def workspace(app, queue):
    return Workspace(app)


def document(workspace):
    return flow(add_node("sum", workspace.mcp_id, a=2, b="{{input}}"), output="{{nodes.sum}}")


def publish(workspace):
    return workspace.client.post(
        f"/api/flows/{workspace.flow_id}/publish", json={"flow": document(workspace)}
    )


def start(workspace, run_input="3", **headers):
    return workspace.client.post(
        f"/api/flows/{workspace.flow_id}/runs", json={"input": run_input}, headers=headers
    )


def queued_messages() -> int:
    return redis.Redis.from_url(get_settings().redis_url).xlen(STREAM)


def test_a_published_flow_is_queued_run_and_read_back(workspace, queue):
    version = publish(workspace)
    assert (version.status_code, version.json()["version"]["version"]) == (201, 1)

    started = start(workspace)
    assert (started.status_code, started.json()["run"]["status"]) == (201, "queued")
    worker = workspace.worker()
    for message in queue.read(worker.owner, 100):
        handle(queue, worker, message)

    response = workspace.client.get(f"/api/runs/{started.json()['run']['id']}")
    run = response.json()["run"]
    assert (run["status"], run["output"], run["error"]) == ("succeeded", "5", None)
    assert run["flowVersionId"] == version.json()["version"]["id"]
    assert SECRET_HEADER not in response.text and TEST_KEY not in response.text
    assert queued_messages() == 0


def test_the_same_idempotency_key_returns_the_same_run(workspace):
    publish(workspace)

    first, again = (start(workspace, **{"Idempotency-Key": "abc"}) for _ in range(2))
    different = start(workspace, "4", **{"Idempotency-Key": "abc"})

    assert first.json()["run"]["id"] == again.json()["run"]["id"]
    assert (different.status_code, different.json()["error"]["code"]) == (
        409,
        "IDEMPOTENCY_CONFLICT",
    )
    assert queued_messages() == 1


def test_a_flow_must_be_published_first(workspace):
    response = start(workspace)

    assert (response.status_code, response.json()["error"]["code"]) == (409, "NOT_PUBLISHED")


def test_bad_requests_are_refused(workspace):
    bad_flow = workspace.client.post(
        f"/api/flows/{workspace.flow_id}/publish", json={"flow": {"nodes": []}}
    )
    publish(workspace)

    assert (bad_flow.status_code, bad_flow.json()["error"]["code"]) == (400, "INVALID_FLOW")
    assert start(workspace, "").status_code == 400


def test_another_user_cannot_see_or_cancel_a_run(app, workspace):
    publish(workspace)
    run_id = start(workspace).json()["run"]["id"]
    stranger = signup_client(app, "stranger@example.com")

    assert stranger.get(f"/api/runs/{run_id}").status_code == 404
    assert stranger.post(f"/api/runs/{run_id}/cancel").status_code == 404
    assert (
        stranger.post(f"/api/flows/{workspace.flow_id}/runs", json={"input": "1"}).status_code
        == 404
    )
    assert TestClient(app).get(f"/api/runs/{run_id}").status_code == 401
    assert (
        workspace.client.post(f"/api/runs/{run_id}/cancel").json()["run"]["status"] == "cancelled"
    )


def test_the_reaper_queues_a_run_whose_message_was_lost(workspace, queue):
    publish(workspace)
    start(workspace)
    redis.Redis.from_url(get_settings().redis_url).flushdb()

    assert reap(SessionLocal, queue, queued_seconds=0) == 1

    assert queued_messages() == 1


def test_starting_runs_has_its_own_rate_limit(app, queue):
    settings = get_settings().model_copy(update={"rate_limit_enabled": True})
    client = TestClient(create_app(settings))

    codes = [client.post("/api/flows/x/runs", json={"input": "1"}).status_code for _ in range(21)]

    assert codes[-2:] == [401, 429]


def test_messages_a_dead_worker_never_acknowledged_are_dropped(workspace, queue):
    publish(workspace)
    start(workspace)
    assert len(queue.read("dead", 100)) == 1

    queue.discard_abandoned("reaper", idle_ms=0)

    assert queued_messages() == 0
