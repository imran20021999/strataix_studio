import pytest
from fastapi.testclient import TestClient
from helpers import chain_graph, create_agent, create_workflow, signup_client


def test_workflows_require_a_session(app):
    client = TestClient(app)
    assert client.get("/api/workflows").status_code == 401


def test_create_workflow_has_an_empty_graph(app):
    client = signup_client(app, "ada@example.com")

    response = client.post("/api/workflows", json={"name": "Inbox triage"})

    assert response.status_code == 201
    workflow = response.json()["workflow"]
    assert workflow["graph"] == {"nodes": [], "edges": []}
    assert workflow["nodeCount"] == 0


def test_saves_and_reloads_a_graph(app):
    client = signup_client(app, "ada@example.com")
    agent = create_agent(client)
    workflow = create_workflow(client)
    graph = chain_graph(agent["id"])

    save = client.patch(
        f"/api/workflows/{workflow['id']}",
        json={"graph": graph, "version": workflow["version"]},
    )
    assert save.status_code == 200
    assert save.json()["workflow"]["nodeCount"] == 3

    reload = client.get(f"/api/workflows/{workflow['id']}")
    assert reload.status_code == 200
    assert reload.json()["workflow"]["graph"] == graph


def test_rejects_edges_pointing_at_missing_nodes(app):
    client = signup_client(app, "ada@example.com")
    workflow = create_workflow(client)

    response = client.patch(
        f"/api/workflows/{workflow['id']}",
        json={
            "version": workflow["version"],
            "graph": {
                "nodes": [{"id": "a", "type": "input", "position": {"x": 0, "y": 0}, "data": {}}],
                "edges": [{"id": "e1", "source": "a", "target": "ghost"}],
            },
        },
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_rejects_duplicate_node_ids(app):
    client = signup_client(app, "ada@example.com")
    workflow = create_workflow(client)

    response = client.patch(
        f"/api/workflows/{workflow['id']}",
        json={
            "version": workflow["version"],
            "graph": {
                "nodes": [
                    {"id": "dup", "type": "input", "position": {"x": 0, "y": 0}, "data": {}},
                    {"id": "dup", "type": "output", "position": {"x": 10, "y": 0}, "data": {}},
                ],
                "edges": [],
            },
        },
    )

    assert response.status_code == 400


def test_rejects_a_graph_over_the_size_cap(app):
    client = signup_client(app, "ada@example.com")
    workflow = create_workflow(client)

    nodes = [
        {
            "id": f"node-{index}",
            "type": "agent",
            "position": {"x": index, "y": index},
            "data": {"note": "x" * 1500},
        }
        for index in range(200)
    ]

    response = client.patch(
        f"/api/workflows/{workflow['id']}",
        json={"version": workflow["version"], "graph": {"nodes": nodes, "edges": []}},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "GRAPH_TOO_LARGE"


def test_other_users_workflows_are_hidden_behind_404(app):
    ada = signup_client(app, "ada@example.com")
    grace = signup_client(app, "grace@example.com")
    workflow = create_workflow(ada)

    assert grace.get(f"/api/workflows/{workflow['id']}").status_code == 404
    assert (
        grace.patch(
            f"/api/workflows/{workflow['id']}",
            json={"name": "Stolen", "version": workflow["version"]},
        ).status_code
        == 404
    )
    assert grace.delete(f"/api/workflows/{workflow['id']}").status_code == 404


def test_workflow_updates_require_the_current_version(app):
    client = signup_client(app, "ada@example.com")
    workflow = create_workflow(client)

    missing = client.patch(f"/api/workflows/{workflow['id']}", json={"name": "No version"})
    stale = client.patch(
        f"/api/workflows/{workflow['id']}",
        json={"name": "Stale", "version": workflow["version"] + 1},
    )
    current = client.patch(
        f"/api/workflows/{workflow['id']}",
        json={"name": "Current", "version": workflow["version"]},
    )

    assert missing.status_code == 400
    assert stale.status_code == 409
    assert current.status_code == 200
    assert current.json()["workflow"]["version"] == workflow["version"] + 1


def test_workflows_are_paginated_with_a_cursor(app):
    client = signup_client(app, "ada@example.com")
    for index in range(3):
        create_workflow(client, f"Workflow {index}")

    first = client.get("/api/workflows", params={"limit": 2})
    body = first.json()
    assert len(body["workflows"]) == 2
    assert body["nextCursor"]

    second = client.get("/api/workflows", params={"limit": 2, "cursor": body["nextCursor"]})
    assert len(second.json()["workflows"]) == 1
    assert second.json()["nextCursor"] is None


def test_a_draft_may_be_half_built_but_keeps_every_step_setting(app):
    client = signup_client(app, "ada@example.com")
    workflow = create_workflow(client)
    connection = "00000000-0000-4000-8000-000000000001"
    graph = {
        "nodes": [
            {"id": "in", "type": "input", "position": {"x": 0, "y": 0}, "data": {}},
            {
                "id": "ask",
                "type": "agent",
                "position": {"x": 240, "y": 0},
                "data": {
                    "agentSource": "inline",
                    "connectionId": connection,
                    "model": "claude-sonnet-5-5",
                    "systemPrompt": "Be brief.",
                    "prompt": "{{input}}",
                    "maxTokens": 500,
                    "tools": [{"connectionId": connection, "name": "search"}],
                },
            },
            {
                "id": "call",
                "type": "mcp_tool",
                "position": {"x": 480, "y": 0},
                "data": {"connectionId": connection, "toolName": "add", "arguments": {"a": 1}},
            },
            {
                "id": "out",
                "type": "output",
                "position": {"x": 720, "y": 0},
                "data": {"value": "{{nodes.ask}}"},
            },
        ],
        "edges": [
            {"id": "e1", "source": "in", "target": "ask"},
            {"id": "e2", "source": "ask", "target": "call"},
            {"id": "e3", "source": "call", "target": "out"},
        ],
    }

    save = client.patch(
        f"/api/workflows/{workflow['id']}", json={"graph": graph, "version": workflow["version"]}
    )

    assert save.status_code == 200, save.text
    assert client.get(f"/api/workflows/{workflow['id']}").json()["workflow"]["graph"] == graph


@pytest.mark.parametrize("old_type", ["start", "tool", "condition"])
def test_the_old_node_types_are_refused(app, old_type):
    client = signup_client(app, "ada@example.com")
    workflow = create_workflow(client)
    node = {"id": "n", "type": old_type, "position": {"x": 0, "y": 0}, "data": {}}

    response = client.patch(
        f"/api/workflows/{workflow['id']}",
        json={"graph": {"nodes": [node], "edges": []}, "version": workflow["version"]},
    )

    assert response.status_code == 400
