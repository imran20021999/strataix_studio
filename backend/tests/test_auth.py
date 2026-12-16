from db_owner import owner_engine
from fastapi.testclient import TestClient
from helpers import DEFAULT_PASSWORD, signup, signup_client
from sqlalchemy import text


def test_signup_creates_user_and_http_only_cookie(app):
    client = TestClient(app)
    response = signup(client, "Ada@Example.com")

    assert response.status_code == 201
    assert response.json()["user"]["email"] == "ada@example.com"
    assert "password" not in response.text

    cookie = response.headers["set-cookie"].lower()
    assert "sx_session=" in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "path=/" in cookie


def test_signup_rejects_duplicate_email_case_insensitively(app):
    client = signup_client(app, "ada@example.com")
    response = signup(client, "ADA@example.com", "another-password")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_TAKEN"


def test_signup_rejects_short_password(app):
    client = TestClient(app)
    response = signup(client, "ada@example.com", "short")

    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["error"]["fields"]["password"]


def test_signup_rejects_malformed_email(app):
    client = TestClient(app)
    response = signup(client, "not-an-email")

    assert response.status_code == 400
    assert response.json()["error"]["fields"]["email"]


def test_login_rotates_the_session(app):
    client = signup_client(app, "ada@example.com")
    original = client.cookies.get("sx_session")

    response = client.post(
        "/api/auth/login",
        json={"email": "ada@example.com", "password": DEFAULT_PASSWORD},
    )

    assert response.status_code == 200
    rotated = client.cookies.get("sx_session")
    assert rotated and rotated != original

    stale = TestClient(app)
    stale.cookies.set("sx_session", original)
    assert stale.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me").status_code == 200


def test_login_has_the_same_generic_error_for_every_failure(app):
    client = signup_client(app, "ada@example.com")

    wrong_password = client.post(
        "/api/auth/login",
        json={"email": "ada@example.com", "password": "definitely-wrong"},
    )
    unknown_email = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": DEFAULT_PASSWORD},
    )
    malformed_body = client.post("/api/auth/login", json={})

    assert wrong_password.status_code == 401
    assert unknown_email.status_code == 401
    assert malformed_body.status_code == 401
    assert wrong_password.json() == unknown_email.json()


def test_me_requires_a_session(app):
    client = TestClient(app)
    assert client.get("/api/auth/me").status_code == 401


def test_expired_session_is_rejected(app):
    client = signup_client(app, "ada@example.com")
    with owner_engine.begin() as connection:
        connection.execute(text("update sessions set expires_at = now() - interval '1 day'"))

    assert client.get("/api/auth/me").status_code == 401


def test_logout_clears_the_session(app):
    client = signup_client(app, "ada@example.com")

    response = client.post("/api/auth/logout")
    assert response.status_code == 204
    assert client.get("/api/auth/me").status_code == 401

    with owner_engine.connect() as connection:
        assert connection.execute(text("select count(*) from sessions")).scalar() == 0


def test_foreign_origin_writes_are_rejected(app):
    client = TestClient(app)
    response = client.post(
        "/api/auth/signup",
        headers={"origin": "https://evil.example"},
        json={"email": "ada@example.com", "password": DEFAULT_PASSWORD},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN_ORIGIN"


def test_configured_origin_is_allowed(app):
    client = TestClient(app)
    response = client.post(
        "/api/auth/signup",
        headers={"origin": "http://localhost:5173"},
        json={"email": "ada@example.com", "password": DEFAULT_PASSWORD},
    )

    assert response.status_code == 201
