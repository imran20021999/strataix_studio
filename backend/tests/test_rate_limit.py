"""The request limiter is shared through Redis, so two API instances count together."""

import redis
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import create_app
from app.middleware import AUTH_LIMIT, RateLimitMiddleware


def limited_app() -> FastAPI:
    settings = get_settings().model_copy(update={"rate_limit_enabled": True})
    return create_app(settings)


def login_codes(client: TestClient, count: int) -> list[int]:
    return [
        client.post(
            "/api/auth/login", json={"email": "a@example.test", "password": "x"}
        ).status_code
        for _ in range(count)
    ]


def test_two_instances_share_one_count(app):
    redis.Redis.from_url(get_settings().redis_url).flushdb()
    first, second = TestClient(limited_app()), TestClient(limited_app())

    login_codes(first, AUTH_LIMIT - 1)
    codes = login_codes(second, 2)

    assert codes[-1] == 429
    assert codes[0] != 429


def test_the_limit_resets_in_the_next_window(app, monkeypatch):
    redis.Redis.from_url(get_settings().redis_url).flushdb()
    client = TestClient(limited_app())
    assert login_codes(client, AUTH_LIMIT + 1)[-1] == 429

    now = 1_000_000.0
    monkeypatch.setattr("app.middleware.time.time", lambda: now + 120)

    assert login_codes(client, 1)[0] != 429


def test_a_429_says_when_to_retry(app):
    redis.Redis.from_url(get_settings().redis_url).flushdb()
    client = TestClient(limited_app())
    login_codes(client, AUTH_LIMIT)

    response = client.post("/api/auth/login", json={"email": "a@example.test", "password": "x"})

    assert response.status_code == 429
    assert response.headers["retry-after"] == "60"
    assert response.json()["error"]["code"] == "RATE_LIMITED"


class BrokenStore:
    def pipeline(self):
        raise redis.ConnectionError("down")


def test_requests_pass_when_redis_is_down():
    app = FastAPI()

    @app.get("/api/ping")
    def ping() -> dict[str, bool]:
        return {"ok": True}

    app.add_middleware(RateLimitMiddleware, store=BrokenStore(), enabled=True)
    client = TestClient(app)

    assert [client.get("/api/ping").status_code for _ in range(200)] == [200] * 200
