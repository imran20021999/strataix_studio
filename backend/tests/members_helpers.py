"""A workspace with an owner plus a member and a viewer who joined by invite."""

from fastapi.testclient import TestClient
from helpers import DEFAULT_PASSWORD, signup_client


def invite(owner: TestClient, email: str, role: str) -> str:
    response = owner.post("/api/invites", json={"email": email, "role": role})
    assert response.status_code == 201, response.text
    return response.json()["invite"]["token"]


def join(app, owner: TestClient, email: str, role: str) -> TestClient:
    token = invite(owner, email, role)
    client = TestClient(app)
    response = client.post(f"/api/invite-links/{token}/accept", json={"password": DEFAULT_PASSWORD})
    assert response.status_code == 201, response.text
    return client


class Team:
    def __init__(self, app) -> None:
        self.app = app
        self.owner = signup_client(app, "boss@example.com")
        self.member = join(app, self.owner, "maker@example.com", "member")
        self.viewer = join(app, self.owner, "reader@example.com", "viewer")
