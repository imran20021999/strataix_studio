from fastapi.testclient import TestClient
from helpers import create_agent, signup_client


def test_agents_require_a_session(app):
    client = TestClient(app)
    assert client.get("/api/agents").status_code == 401


def test_create_agent_applies_defaults(app):
    client = signup_client(app, "ada@example.com")

    response = client.post(
        "/api/agents", json={"name": "Triage agent", "model": "claude-sonnet-5-5"}
    )

    assert response.status_code == 201
    agent = response.json()["agent"]
    assert agent["name"] == "Triage agent"
    assert agent["temperature"] == 0.7
    assert agent["maxTokens"] == 1024
    assert agent["tools"] == []
    assert agent["systemPrompt"] == ""


def test_create_agent_rejects_invalid_input(app):
    client = signup_client(app, "ada@example.com")

    empty_name = client.post("/api/agents", json={"name": "   ", "model": "claude-sonnet-5-5"})
    bad_temperature = client.post(
        "/api/agents",
        json={"name": "Too hot", "model": "claude-sonnet-5-5", "temperature": 3},
    )
    blank_model = client.post("/api/agents", json={"name": "Unknown", "model": "   "})

    assert empty_name.status_code == 400
    assert bad_temperature.status_code == 400
    assert blank_model.status_code == 400


def test_agent_crud_round_trip(app):
    client = signup_client(app, "ada@example.com")
    agent = create_agent(client)

    patch = client.patch(
        f"/api/agents/{agent['id']}",
        json={
            "name": "Renamed",
            "temperature": 0.2,
            "tools": ["web_search"],
            "version": agent["version"],
        },
    )
    assert patch.status_code == 200
    assert patch.json()["agent"]["name"] == "Renamed"
    assert patch.json()["agent"]["temperature"] == 0.2
    assert patch.json()["agent"]["tools"] == ["web_search"]

    get = client.get(f"/api/agents/{agent['id']}")
    assert get.json()["agent"]["name"] == "Renamed"

    delete = client.delete(f"/api/agents/{agent['id']}")
    assert delete.status_code == 204
    assert client.get(f"/api/agents/{agent['id']}").status_code == 404


def test_agents_are_scoped_to_the_owner(app):
    ada = signup_client(app, "ada@example.com")
    grace = signup_client(app, "grace@example.com")
    create_agent(ada, name="Ada agent")
    create_agent(grace, name="Grace agent")

    response = ada.get("/api/agents")

    assert [agent["name"] for agent in response.json()["agents"]] == ["Ada agent"]


def test_other_users_agents_are_hidden_behind_404(app):
    ada = signup_client(app, "ada@example.com")
    grace = signup_client(app, "grace@example.com")
    agent = create_agent(ada)

    assert grace.get(f"/api/agents/{agent['id']}").status_code == 404
    assert (
        grace.patch(
            f"/api/agents/{agent['id']}",
            json={"name": "Stolen", "version": agent["version"]},
        ).status_code
        == 404
    )
    assert grace.delete(f"/api/agents/{agent['id']}").status_code == 404


def test_updates_require_the_current_version(app):
    client = signup_client(app, "ada@example.com")
    agent = create_agent(client)

    missing = client.patch(f"/api/agents/{agent['id']}", json={"name": "No version"})
    stale = client.patch(
        f"/api/agents/{agent['id']}", json={"name": "Stale", "version": agent["version"] + 1}
    )
    current = client.patch(
        f"/api/agents/{agent['id']}",
        json={"name": "Current", "version": agent["version"]},
    )

    assert missing.status_code == 400
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "VERSION_CONFLICT"
    assert current.status_code == 200
    assert current.json()["agent"]["version"] == agent["version"] + 1


def test_malformed_id_returns_404(app):
    client = signup_client(app, "ada@example.com")
    assert client.get("/api/agents/not-a-uuid").status_code == 404


def test_agents_are_paginated_with_a_cursor(app):
    client = signup_client(app, "ada@example.com")
    for index in range(3):
        create_agent(client, name=f"Agent {index}")

    first = client.get("/api/agents", params={"limit": 2})
    assert first.status_code == 200
    first_body = first.json()
    assert len(first_body["agents"]) == 2
    cursor = first_body["nextCursor"]
    assert cursor

    second = client.get("/api/agents", params={"limit": 2, "cursor": cursor})
    assert second.status_code == 200
    second_body = second.json()
    assert len(second_body["agents"]) == 1
    assert second_body["nextCursor"] is None

    ids = {agent["id"] for agent in first_body["agents"]} | {
        agent["id"] for agent in second_body["agents"]
    }
    assert len(ids) == 3


def test_invalid_cursor_is_a_client_error(app):
    client = signup_client(app, "ada@example.com")
    response = client.get("/api/agents", params={"cursor": "not-a-cursor"})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_CURSOR"


def test_provider_is_inferred_from_model_on_create(app):
    client = signup_client(app, "providers@example.com")
    cases = {
        "claude-haiku-5-5": "anthropic",
        "deepseek-flash": "deepseek",
        "gpt-5.4-mini": "openai",
        "o4-mini": "openai",
        "gemini-2.5-pro": "google",
        "mistral-large-latest": "mistral",
    }
    for model, provider in cases.items():
        agent = create_agent(client, model=model)
        assert agent["provider"] == provider, model


def test_explicit_provider_round_trips_and_updates_with_model(app):
    client = signup_client(app, "providers-update@example.com")
    agent = create_agent(client, provider="openai", model="gpt-4o")
    assert agent["provider"] == "openai"

    patch = client.patch(
        f"/api/agents/{agent['id']}",
        json={"version": agent["version"], "model": "deepseek-flash"},
    )
    assert patch.status_code == 200
    assert patch.json()["agent"]["provider"] == "deepseek"


def test_unknown_provider_is_rejected(app):
    client = signup_client(app, "providers-bad@example.com")
    response = client.post(
        "/api/agents",
        json={"name": "Odd", "provider": "llamaco", "model": "llama-3"},
    )
    assert response.status_code == 400
