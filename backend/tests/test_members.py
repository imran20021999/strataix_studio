"""Workspaces with several users: sharing, role limits, members and invitations."""

from datetime import UTC, datetime, timedelta

import pytest
from db_owner import owner_engine
from fastapi.testclient import TestClient
from helpers import DEFAULT_PASSWORD, create_agent, create_workflow, signup_client
from members_helpers import Team, invite, join
from sqlalchemy import text


@pytest.fixture()
def team(app):
    return Team(app)


def test_the_people_in_a_workspace_share_what_it_holds(team):
    agent = create_agent(team.owner, name="Shared agent")
    workflow = create_workflow(team.owner, "Shared flow")

    for person in (team.member, team.viewer):
        assert [a["id"] for a in person.get("/api/agents").json()["agents"]] == [agent["id"]]
        assert person.get(f"/api/agents/{agent['id']}").status_code == 200
        assert person.get(f"/api/workflows/{workflow['id']}").status_code == 200


def test_another_workspace_sees_none_of_it(team, app):
    agent = create_agent(team.owner)
    stranger = signup_client(app, "stranger@example.com")

    assert stranger.get("/api/agents").json()["agents"] == []
    assert stranger.get(f"/api/agents/{agent['id']}").status_code == 404


def test_users_report_their_role_and_workspace(team):
    me = team.viewer.get("/api/auth/me").json()["user"]
    assert (me["role"], me["workspaceName"]) == ("viewer", "boss")
    assert team.owner.get("/api/auth/me").json()["user"]["role"] == "owner"


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("post", "/api/agents", {"name": "x", "model": "m", "systemPrompt": ""}),
        ("post", "/api/workflows", {"name": "x"}),
        ("post", "/api/tools", {"kind": "http", "name": "t", "urlTemplate": "https://a.example/x"}),
        ("post", "/api/connections", {"kind": "llm", "provider": "anthropic", "apiKey": "k"}),
        ("post", "/api/invites", {"email": "n@example.com", "role": "member"}),
        ("get", "/api/members", None),
    ],
)
def test_a_viewer_cannot_change_anything(team, method, path, body):
    response = getattr(team.viewer, method)(path, **({"json": body} if body else {}))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_a_viewer_cannot_edit_or_delete_what_exists(team):
    agent = create_agent(team.owner)
    workflow = create_workflow(team.owner)

    patch = team.viewer.patch(
        f"/api/agents/{agent['id']}", json={"name": "renamed", "version": agent["version"]}
    )
    assert patch.status_code == 403
    assert team.viewer.delete(f"/api/agents/{agent['id']}").status_code == 403
    assert team.viewer.post(f"/api/flows/{workflow['id']}/publish").status_code == 403
    assert team.owner.get(f"/api/agents/{agent['id']}").json()["agent"]["name"] == agent["name"]


def test_a_member_builds_but_cannot_manage(team):
    agent = create_agent(team.member, name="Member's agent")
    assert team.owner.get(f"/api/agents/{agent['id']}").status_code == 200
    assert (
        team.member.patch(
            f"/api/agents/{agent['id']}", json={"name": "Edited", "version": agent["version"]}
        ).status_code
        == 200
    )

    connection = team.member.post(
        "/api/connections", json={"kind": "llm", "provider": "anthropic", "apiKey": "k"}
    )
    assert connection.status_code == 403
    assert team.member.get("/api/connections").status_code == 200
    assert team.member.get("/api/members").status_code == 403
    assert (
        team.member.post(
            "/api/invites", json={"email": "n@example.com", "role": "viewer"}
        ).status_code
        == 403
    )


def test_every_role_can_start_runs_but_only_builders_publish(team):
    workflow = create_workflow(team.owner)
    for person in (team.owner, team.member, team.viewer):
        response = person.post(f"/api/flows/{workflow['id']}/runs", json={"input": "hi"})
        # Nothing is published yet, so the request is refused for that, never for the role.
        assert response.status_code != 403


def test_the_owner_lists_members_and_changes_roles(team):
    members = team.owner.get("/api/members").json()["members"]
    assert sorted(m["role"] for m in members) == ["member", "owner", "viewer"]

    viewer = next(m for m in members if m["role"] == "viewer")
    assert (
        team.owner.patch(f"/api/members/{viewer['id']}", json={"role": "member"}).status_code == 200
    )
    agent = team.viewer.post(
        "/api/agents", json={"name": "now allowed", "model": "m", "systemPrompt": ""}
    )
    assert agent.status_code == 201


def test_the_last_owner_cannot_be_demoted_or_removed(team):
    me = next(m for m in team.owner.get("/api/members").json()["members"] if m["role"] == "owner")

    demote = team.owner.patch(f"/api/members/{me['id']}", json={"role": "member"})
    remove = team.owner.delete(f"/api/members/{me['id']}")

    assert demote.status_code == 409 and demote.json()["error"]["code"] == "LAST_OWNER"
    assert remove.status_code == 409


def test_a_second_owner_can_be_demoted(team):
    members = team.owner.get("/api/members").json()["members"]
    maker = next(m for m in members if m["role"] == "member")
    team.owner.patch(f"/api/members/{maker['id']}", json={"role": "owner"})
    assert team.member.get("/api/members").status_code == 200
    assert (
        team.member.patch(f"/api/members/{maker['id']}", json={"role": "viewer"}).status_code == 200
    )


def test_removing_a_member_signs_them_out_and_keeps_their_work(team):
    agent = create_agent(team.member, name="Kept")
    members = team.owner.get("/api/members").json()["members"]
    maker = next(m for m in members if m["role"] == "member")

    assert team.owner.delete(f"/api/members/{maker['id']}").status_code == 204

    assert team.member.get("/api/auth/me").status_code == 401
    assert team.owner.get(f"/api/agents/{agent['id']}").json()["agent"]["name"] == "Kept"
    assert len(team.owner.get("/api/members").json()["members"]) == 2


def test_an_invite_link_joins_a_new_account_once(app):
    owner = signup_client(app, "boss@example.com")
    token = invite(owner, "new@example.com", "viewer")

    preview = TestClient(app).get(f"/api/invite-links/{token}").json()["invite"]
    assert preview == {"email": "new@example.com", "role": "viewer", "workspaceName": "boss"}

    joined = TestClient(app)
    accepted = joined.post(f"/api/invite-links/{token}/accept", json={"password": DEFAULT_PASSWORD})
    assert accepted.status_code == 201
    assert accepted.json()["user"]["role"] == "viewer"
    assert joined.get("/api/auth/me").status_code == 200

    again = TestClient(app).post(
        f"/api/invite-links/{token}/accept", json={"password": "other-password"}
    )
    assert again.status_code == 404 and again.json()["error"]["code"] == "INVALID_INVITE"
    assert TestClient(app).get(f"/api/invite-links/{token}").status_code == 404


def test_the_invitee_can_sign_in_later_with_their_password(app):
    owner = signup_client(app, "boss@example.com")
    join(app, owner, "later@example.com", "member")

    login = TestClient(app).post(
        "/api/auth/login", json={"email": "later@example.com", "password": DEFAULT_PASSWORD}
    )
    assert login.status_code == 200 and login.json()["user"]["role"] == "member"


def test_unknown_expired_and_revoked_links_all_look_the_same(app):
    owner = signup_client(app, "boss@example.com")
    expired = invite(owner, "old@example.com", "member")
    revoked = invite(owner, "gone@example.com", "member")
    with owner_engine.begin() as connection:
        connection.execute(
            text("update invites set expires_at = :past where email = 'old@example.com'"),
            {"past": datetime.now(UTC) - timedelta(minutes=1)},
        )
    pending = owner.get("/api/invites").json()["invites"]
    assert [i["email"] for i in pending] == ["gone@example.com"]
    assert owner.delete(f"/api/invites/{pending[0]['id']}").status_code == 204

    anonymous = TestClient(app)
    bodies = [
        anonymous.post(f"/api/invite-links/{token}/accept", json={"password": DEFAULT_PASSWORD})
        for token in (expired, revoked, "not-a-real-token")
    ]
    assert {r.status_code for r in bodies} == {404}
    assert len({r.text for r in bodies}) == 1


def test_an_email_that_already_has_an_account_cannot_be_invited(app):
    owner = signup_client(app, "boss@example.com")
    signup_client(app, "taken@example.com")

    response = owner.post("/api/invites", json={"email": "Taken@Example.com", "role": "member"})

    assert response.status_code == 409 and response.json()["error"]["code"] == "EMAIL_TAKEN"


def test_the_token_is_shown_once_and_never_stored(app):
    owner = signup_client(app, "boss@example.com")
    token = invite(owner, "new@example.com", "member")

    assert token not in owner.get("/api/invites").text
    with owner_engine.connect() as connection:
        rows = connection.execute(text("select token_hash from invites")).scalars().all()
    assert rows and token not in rows


def test_a_new_invite_replaces_the_old_one_for_that_email(app):
    owner = signup_client(app, "boss@example.com")
    first = invite(owner, "new@example.com", "member")
    second = invite(owner, "new@example.com", "viewer")

    assert TestClient(app).get(f"/api/invite-links/{first}").status_code == 404
    assert TestClient(app).get(f"/api/invite-links/{second}").json()["invite"]["role"] == "viewer"
    assert len(owner.get("/api/invites").json()["invites"]) == 1


def test_other_workspaces_cannot_see_or_revoke_invites(app):
    owner = signup_client(app, "boss@example.com")
    invite(owner, "new@example.com", "member")
    other = signup_client(app, "other@example.com")

    assert other.get("/api/invites").json()["invites"] == []
    pending = owner.get("/api/invites").json()["invites"][0]
    assert other.delete(f"/api/invites/{pending['id']}").status_code == 404
