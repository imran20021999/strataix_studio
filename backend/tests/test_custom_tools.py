"""Custom tool CRUD: validation, versioned edits, ownership, and agent references."""

from helpers import create_agent, signup_client

PARAM = {"name": "order_id", "type": "string", "description": "Order id", "required": True}


def tool_body(**overrides):
    body = {
        "name": "order_status",
        "description": "Look up an order's status.",
        "urlTemplate": "https://api.example.com/orders/{order_id}",
        "parameters": [PARAM],
        **overrides,
    }
    return body


def create_tool(client, **overrides):
    response = client.post("/api/tools", json=tool_body(**overrides))
    assert response.status_code == 201, response.text
    return response.json()["tool"]


def test_create_get_list_and_delete(app):
    client = signup_client(app, "tools-crud@example.com")
    tool = create_tool(client)

    assert tool["name"] == "order_status"
    assert tool["version"] == 1
    assert tool["parameters"][0]["name"] == "order_id"

    assert client.get(f"/api/tools/{tool['id']}").json()["tool"]["id"] == tool["id"]
    listing = client.get("/api/tools").json()
    assert [item["id"] for item in listing["tools"]] == [tool["id"]]
    assert listing["nextCursor"] is None

    assert client.delete(f"/api/tools/{tool['id']}").status_code == 204
    assert client.get(f"/api/tools/{tool['id']}").status_code == 404


def test_patch_bumps_version_and_rejects_stale_edits(app):
    client = signup_client(app, "tools-patch@example.com")
    tool = create_tool(client)

    response = client.patch(
        f"/api/tools/{tool['id']}",
        json={"version": 1, "description": "Updated description."},
    )
    assert response.status_code == 200
    assert response.json()["tool"]["version"] == 2

    stale = client.patch(f"/api/tools/{tool['id']}", json={"version": 1, "description": "Late."})
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "VERSION_CONFLICT"


def test_rejects_unsafe_or_inconsistent_definitions(app):
    client = signup_client(app, "tools-validate@example.com")

    plain_http = client.post(
        "/api/tools", json=tool_body(urlTemplate="http://api.example.com/orders")
    )
    assert plain_http.status_code == 400
    assert "url_template" in plain_http.json()["error"]["fields"]

    unknown_placeholder = client.post(
        "/api/tools", json=tool_body(urlTemplate="https://api.example.com/orders/{ref}")
    )
    assert "url_template" in unknown_placeholder.json()["error"]["fields"]

    builtin_name = client.post("/api/tools", json=tool_body(name="http_request"))
    assert builtin_name.status_code == 400
    assert "name" in builtin_name.json()["error"]["fields"]

    duplicate_inputs = client.post("/api/tools", json=tool_body(parameters=[PARAM, PARAM]))
    assert "parameters" in duplicate_inputs.json()["error"]["fields"]


def test_names_are_unique_per_user(app):
    client = signup_client(app, "tools-names@example.com")
    create_tool(client)

    response = client.post("/api/tools", json=tool_body())
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "NAME_TAKEN"


def test_other_users_tools_are_not_visible(app):
    owner = signup_client(app, "tools-owner@example.com")
    other = signup_client(app, "tools-other@example.com")
    tool = create_tool(owner)

    assert other.get(f"/api/tools/{tool['id']}").status_code == 404
    assert other.get("/api/tools").json()["tools"] == []
    assert other.delete(f"/api/tools/{tool['id']}").status_code == 404


def test_agents_may_reference_only_their_owners_tools(app):
    owner = signup_client(app, "tools-ref-owner@example.com")
    other = signup_client(app, "tools-ref-other@example.com")
    tool = create_tool(owner)
    ref = f"custom:{tool['id']}"

    assert create_agent(owner, tools=[ref, "web_search"])["tools"] == [ref, "web_search"]

    refused = other.post(
        "/api/agents",
        json={"name": "Thief", "model": "claude-sonnet-5-5", "tools": [ref]},
    )
    assert refused.status_code == 400
    assert "tools" in refused.json()["error"]["fields"]
