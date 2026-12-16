"""Workspace connections: secrets are stored encrypted and never returned."""

import json

import pytest
from db_owner import owner_engine
from helpers import add_key, signup_client
from sqlalchemy import text

KEY = "sk-live-abcdefghijklmnop1234"
TOKEN = "Bearer mcp-token-xyz"


def _mcp(client, **overrides):
    body = {
        "kind": "mcp",
        "name": "tools",
        "url": "https://tools.example.com/mcp",
        "headers": {"Authorization": TOKEN},
        **overrides,
    }
    return client.post("/api/connections", json=body)


def _stored(column: str = "secret_encrypted") -> bytes:
    with owner_engine.connect() as connection:
        return bytes(connection.scalar(text(f"select {column} from connections")))


def test_a_model_key_is_encrypted_and_never_returned(app):
    client = signup_client(app, "c-key@example.com")

    created = add_key(client, "anthropic", KEY)
    listed = client.get("/api/connections")

    assert created["name"] == "Anthropic"
    assert created["secretHint"] == "1234"
    assert KEY not in json.dumps(created) + listed.text
    assert KEY.encode() not in _stored()
    assert listed.json()["connections"][0]["id"] == created["id"]


def test_mcp_header_values_are_never_returned(app):
    client = signup_client(app, "c-mcp@example.com")

    response = _mcp(client)

    assert response.status_code == 201, response.text
    assert response.json()["connection"]["headerNames"] == ["Authorization"]
    assert TOKEN not in response.text + client.get("/api/connections").text
    assert TOKEN.encode() not in _stored()


def test_one_model_connection_per_provider(app):
    client = signup_client(app, "c-twice@example.com")
    add_key(client, "openai")

    again = client.post(
        "/api/connections",
        json={"kind": "llm", "provider": "openai", "name": "Second", "apiKey": "sk-other"},
    )

    assert again.status_code == 409


@pytest.mark.parametrize(
    "body",
    [
        {"kind": "llm", "provider": "nope", "apiKey": "sk"},
        {"kind": "llm", "provider": "openai"},
        {"kind": "llm", "provider": "openai", "apiKey": "has space inside"},
        {"kind": "mcp", "url": "https://tools.example.com/mcp"},
    ],
)
def test_invalid_connections_are_rejected(app, body):
    client = signup_client(app, "c-invalid@example.com")

    response = client.post("/api/connections", json=body)

    assert response.status_code == 400
    assert "has space" not in response.text


def test_replacing_a_key(app):
    client = signup_client(app, "c-replace@example.com")
    created = add_key(client, "anthropic", KEY)
    before = _stored()

    response = client.patch(
        f"/api/connections/{created['id']}", json={"apiKey": "sk-new-key-000000009999"}
    )

    assert response.status_code == 200, response.text
    assert response.json()["connection"]["secretHint"] == "9999"
    assert _stored() != before


def test_a_new_url_needs_the_header_values_again(app):
    client = signup_client(app, "c-move@example.com")
    connection = _mcp(client).json()["connection"]
    path = f"/api/connections/{connection['id']}"
    elsewhere = "https://elsewhere.example.com/mcp"

    silent = client.patch(path, json={"url": elsewhere})
    masked = client.patch(path, json={"url": elsewhere, "headers": {"Authorization": "********"}})
    kept = client.patch(path, json={"headers": {"Authorization": "********"}})
    retyped = client.patch(path, json={"url": elsewhere, "headers": {"Authorization": "Bearer 2"}})

    assert silent.status_code == 400
    assert masked.status_code == 400
    assert kept.status_code == 200, kept.text
    assert retyped.json()["connection"]["url"] == elsewhere


def test_other_workspaces_cannot_see_or_change_a_connection(app):
    owner = signup_client(app, "c-owner@example.com")
    created = add_key(owner)
    other = signup_client(app, "c-other@example.com")
    path = f"/api/connections/{created['id']}"

    assert other.get("/api/connections").json()["connections"] == []
    assert other.patch(path, json={"name": "Mine now"}).status_code == 404
    assert other.delete(path).status_code == 404


def test_a_connection_in_use_cannot_be_deleted(app):
    client = signup_client(app, "c-used@example.com")
    connection = _mcp(client).json()["connection"]
    tool = client.post(
        "/api/tools",
        json={"kind": "mcp", "connectionId": connection["id"], "name": "t", "description": "d"},
    ).json()["tool"]
    path = f"/api/connections/{connection['id']}"

    refused = client.delete(path)
    client.delete(f"/api/tools/{tool['id']}")

    assert refused.status_code == 409
    assert client.delete(path).status_code == 204


def test_connections_require_sign_in(app):
    from fastapi.testclient import TestClient

    with TestClient(app) as anonymous:
        assert anonymous.get("/api/connections").status_code == 401


def test_the_list_is_paginated(app):
    client = signup_client(app, "c-page@example.com")
    add_key(client, "openai")
    add_key(client, "mistral")

    first = client.get("/api/connections?limit=1").json()
    second = client.get(f"/api/connections?limit=1&cursor={first['nextCursor']}").json()

    assert len(first["connections"]) == len(second["connections"]) == 1
    assert first["connections"][0]["id"] != second["connections"][0]["id"]
    assert second["nextCursor"] is None


def test_an_unreadable_secret_can_be_typed_again(app):
    client = signup_client(app, "c-broken@example.com")
    connection = _mcp(client).json()["connection"]
    path = f"/api/connections/{connection['id']}"
    with owner_engine.begin() as db:
        db.execute(text("update connections set secret_encrypted = decode('0100', 'hex')"))

    unreadable = client.patch(path, json={"headers": {"Authorization": "********"}})
    retyped = client.patch(path, json={"headers": {"Authorization": "Bearer again"}})

    assert unreadable.status_code == 503
    assert unreadable.json()["error"]["code"] == "SECRET_UNREADABLE"
    assert retyped.status_code == 200, retyped.text
