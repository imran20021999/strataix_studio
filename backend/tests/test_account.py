"""Password change, other devices, and the workspace's name and limits."""

import pytest
from fastapi.testclient import TestClient
from helpers import DEFAULT_PASSWORD, signup_client
from members_helpers import Team

NEW_PASSWORD = "another-long-passphrase"


def sign_in(app, email: str, password: str = DEFAULT_PASSWORD) -> TestClient:
    client = TestClient(app)
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return client


def change(client: TestClient, current: str = DEFAULT_PASSWORD, new: str = NEW_PASSWORD):
    return client.post(
        "/api/account/password", json={"currentPassword": current, "newPassword": new}
    )


def test_changing_the_password_signs_out_other_devices_only(app):
    phone = signup_client(app, "ada@example.com")
    laptop = sign_in(app, "ada@example.com")

    assert change(laptop).status_code == 204

    assert laptop.get("/api/auth/me").status_code == 200
    assert phone.get("/api/auth/me").status_code == 401


def test_the_new_password_works_and_the_old_one_does_not(app):
    client = signup_client(app, "ada@example.com")
    change(client)

    refused = TestClient(app).post(
        "/api/auth/login", json={"email": "ada@example.com", "password": DEFAULT_PASSWORD}
    )
    assert refused.status_code == 401
    sign_in(app, "ada@example.com", NEW_PASSWORD)


def test_a_wrong_current_password_changes_nothing_and_does_not_sign_out(app):
    client = signup_client(app, "ada@example.com")

    response = change(client, current="not-my-password")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "WRONG_PASSWORD"
    assert client.get("/api/auth/me").status_code == 200
    sign_in(app, "ada@example.com")


@pytest.mark.parametrize("new", ["short", DEFAULT_PASSWORD])
def test_a_weak_or_unchanged_new_password_is_refused(app, new):
    client = signup_client(app, "ada@example.com")
    assert change(client, new=new).status_code == 400


def test_another_users_sessions_are_left_alone(app):
    team = Team(app)
    change(team.owner)
    assert team.member.get("/api/auth/me").status_code == 200
    assert team.viewer.get("/api/auth/me").status_code == 200


def test_signing_out_other_devices_keeps_this_one(app):
    phone = signup_client(app, "ada@example.com")
    laptop = sign_in(app, "ada@example.com")

    assert laptop.post("/api/account/sessions/revoke-others").status_code == 204

    assert laptop.get("/api/auth/me").status_code == 200
    assert phone.get("/api/auth/me").status_code == 401


def test_account_routes_need_a_session(client):
    assert change(client).status_code == 401
    assert client.post("/api/account/sessions/revoke-others").status_code == 401


def test_every_role_reads_the_workspace_and_its_limits(app):
    team = Team(app)
    for person in (team.owner, team.member, team.viewer):
        workspace = person.get("/api/workspace").json()["workspace"]
        assert workspace["name"] == "boss"
        assert workspace["memberCount"] == 3
        assert workspace["maxConcurrentRuns"] == 5
        assert workspace["limits"] == {"steps": 25, "seconds": 300, "tokens": 100_000}


def test_the_owner_renames_the_workspace_for_everyone(app):
    team = Team(app)

    response = team.owner.patch("/api/workspace", json={"name": "  Acme Studio  "})

    assert response.status_code == 200
    assert response.json()["workspace"]["name"] == "Acme Studio"
    assert team.viewer.get("/api/auth/me").json()["user"]["workspaceName"] == "Acme Studio"


@pytest.mark.parametrize("role", ["member", "viewer"])
def test_only_owners_rename(app, role):
    team = Team(app)
    response = getattr(team, role).patch("/api/workspace", json={"name": "Mine"})
    assert response.status_code == 403
    assert team.owner.get("/api/workspace").json()["workspace"]["name"] == "boss"


@pytest.mark.parametrize("name", ["", "   ", "x" * 121])
def test_names_must_be_one_to_120_characters(app, name):
    owner = signup_client(app, "ada@example.com")
    assert owner.patch("/api/workspace", json={"name": name}).status_code == 400


def test_renaming_does_not_touch_another_workspace(app):
    first = signup_client(app, "ada@example.com")
    second = signup_client(app, "bob@example.com")

    first.patch("/api/workspace", json={"name": "Ada Co"})

    assert second.get("/api/workspace").json()["workspace"]["name"] == "bob"
