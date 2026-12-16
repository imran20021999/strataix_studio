"""What the canvas reads: a flow's latest published version and its run history."""

import pytest
from fastapi.testclient import TestClient
from flow_helpers import Workspace, add_node, flow
from helpers import signup_client
from mcp_helpers import use_in_process_server


@pytest.fixture(autouse=True)
def mcp_server(monkeypatch):
    use_in_process_server(monkeypatch)


@pytest.fixture()
def workspace(app):
    return Workspace(app, "reads@example.com")


def document(workspace, output="{{input}}"):
    return flow(add_node("sum", workspace.mcp_id, a=2, b=3), output=output)


def publish(workspace, **kwargs):
    response = workspace.client.post(
        f"/api/flows/{workspace.flow_id}/publish", json={"flow": document(workspace, **kwargs)}
    )
    assert response.status_code == 201, response.text
    return response.json()["version"]


def start(workspace, run_input="1"):
    response = workspace.client.post(
        f"/api/flows/{workspace.flow_id}/runs", json={"input": run_input}
    )
    assert response.status_code == 201, response.text
    return response.json()["run"]


def test_nothing_is_published_at_first(workspace):
    response = workspace.client.get(f"/api/flows/{workspace.flow_id}/published")

    assert (response.status_code, response.json()) == (200, {"version": None, "flow": None})


def test_the_latest_published_version_comes_back_with_its_flow(workspace):
    publish(workspace)
    second = publish(workspace, output="Total {{nodes.sum}}")

    body = workspace.client.get(f"/api/flows/{workspace.flow_id}/published").json()

    assert body["version"]["version"] == 2
    assert body["version"]["id"] == second["id"]
    assert body["flow"]["nodes"][-1]["config"]["value"] == "Total {{nodes.sum}}"
    assert body["flow"]["schema_version"] == 1


def test_runs_are_listed_newest_first_with_their_version_number(workspace):
    publish(workspace)
    first = start(workspace, "first")
    publish(workspace)
    second = start(workspace, "second")

    body = workspace.client.get(f"/api/flows/{workspace.flow_id}/runs").json()

    assert [(run["id"], run["version"]) for run in body["runs"]] == [
        (second["id"], 2),
        (first["id"], 1),
    ]
    assert body["runs"][0]["input"] == "second"
    assert body["nextCursor"] is None


def test_the_run_list_is_paginated(workspace):
    publish(workspace)
    ids = [start(workspace, str(number))["id"] for number in range(3)]

    page = workspace.client.get(f"/api/flows/{workspace.flow_id}/runs", params={"limit": 2}).json()
    rest = workspace.client.get(
        f"/api/flows/{workspace.flow_id}/runs", params={"limit": 2, "cursor": page["nextCursor"]}
    ).json()

    assert [run["id"] for run in page["runs"] + rest["runs"]] == ids[::-1]
    assert page["nextCursor"] is not None and rest["nextCursor"] is None


def test_another_user_sees_neither_the_flow_nor_its_runs(app, workspace):
    publish(workspace)
    start(workspace)
    other = signup_client(app, "someone-else@example.com")

    assert other.get(f"/api/flows/{workspace.flow_id}/published").status_code == 404
    assert other.get(f"/api/flows/{workspace.flow_id}/runs").status_code == 404


def test_the_reads_need_a_session(app, workspace):
    anonymous = TestClient(app)

    assert anonymous.get(f"/api/flows/{workspace.flow_id}/published").status_code == 401
    assert anonymous.get(f"/api/flows/{workspace.flow_id}/runs").status_code == 401


def test_a_bad_cursor_is_a_client_error(workspace):
    response = workspace.client.get(
        f"/api/flows/{workspace.flow_id}/runs", params={"cursor": "nonsense"}
    )

    assert response.status_code == 400
