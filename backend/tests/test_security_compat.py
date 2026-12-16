from datetime import UTC, datetime, timedelta
from uuid import uuid4

from db_owner import OwnerSession
from fastapi.testclient import TestClient
from helpers import DEFAULT_PASSWORD

from app.models import SessionRecord, Tenant, User
from app.security import hash_password, hash_token, needs_rehash, verify_password

# Produced by the previous Node API's hashPassword() for "correct-horse-battery".
NODE_PASSWORD_HASH = (
    "scrypt$16384$8$1$wLAZQ8daZix017gTBFwUZA==$"
    "TcQWovoPPMAj7Z1KykccF/75uZtALEtAduYop93Y8dWbP4C/s8M5/yaohYPvVqMKtxuLwfhajIaW1tV3njIiKA=="
)


def _plain_client(app) -> TestClient:
    return TestClient(app)


def _legacy_user(db) -> User:
    """An account as it existed before Argon2, with its own workspace."""
    tenant = Tenant(id=uuid4(), name="legacy")
    db.add(tenant)
    db.flush()
    user = User(
        id=uuid4(),
        tenant_id=tenant.id,
        email="legacy@example.com",
        password_hash=NODE_PASSWORD_HASH,
    )
    db.add(user)
    db.flush()
    return user


def test_verifies_a_hash_created_by_the_node_api():
    assert verify_password(DEFAULT_PASSWORD, NODE_PASSWORD_HASH)
    assert not verify_password("wrong-password", NODE_PASSWORD_HASH)


def test_login_works_for_an_account_created_by_the_node_api(app):
    with OwnerSession() as db:
        _legacy_user(db)
        db.commit()

    client = _plain_client(app)
    credentials = {"email": "legacy@example.com", "password": DEFAULT_PASSWORD}
    response = client.post("/api/auth/login", json=credentials)

    assert response.status_code == 200
    assert response.json()["user"]["email"] == "legacy@example.com"
    with OwnerSession() as db:
        stored = db.query(User).one().password_hash
    assert stored.startswith("$argon2id$")
    assert client.post("/api/auth/login", json=credentials).status_code == 200


def test_new_hashes_use_argon2_and_need_no_rehash():
    stored = hash_password(DEFAULT_PASSWORD)

    assert stored.startswith("$argon2id$")
    assert verify_password(DEFAULT_PASSWORD, stored)
    assert not verify_password("wrong-password", stored)
    assert not verify_password(DEFAULT_PASSWORD, "$argon2id$broken")
    assert not needs_rehash(stored)
    assert needs_rehash(NODE_PASSWORD_HASH)


def test_accepts_a_session_token_hashed_by_the_node_api(app):
    with OwnerSession() as db:
        user = _legacy_user(db)
        db.add(
            SessionRecord(
                id=uuid4(),
                tenant_id=user.tenant_id,
                user_id=user.id,
                token_hash=hash_token("legacy-token"),
                expires_at=datetime.now(UTC) + timedelta(days=1),
            )
        )
        db.commit()

    client = _plain_client(app)
    client.cookies.set("sx_session", "legacy-token")

    response = client.get("/api/auth/me")
    assert response.status_code == 200
    assert response.json()["user"]["email"] == "legacy@example.com"


def test_validation_errors_use_the_shared_envelope(app):
    client = _plain_client(app)
    response = client.post("/api/auth/signup", json={"email": "ada@example.com"})

    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["error"]["message"]
    assert body["error"]["fields"]["password"]


def test_unknown_routes_use_the_shared_envelope(app):
    client = _plain_client(app)
    response = client.get("/api/nope")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_openapi_and_swagger_are_served(app):
    client = _plain_client(app)

    docs = client.get("/api/docs")
    schema = client.get("/api/openapi.json")

    assert docs.status_code == 200
    assert "text/html" in docs.headers["content-type"]
    assert schema.status_code == 200
    paths = schema.json()["paths"]
    assert "/api/auth/login" in paths
    assert "/api/workflows/{workflow_id}" in paths
