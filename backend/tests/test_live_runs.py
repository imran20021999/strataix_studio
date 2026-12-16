import json
import os
from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from helpers import add_key, create_agent, signup_client

from app import deps
from app.config import Settings, get_settings
from app.llm import (
    Completed,
    ModelError,
    StreamEvent,
    TextDelta,
    Usage,
    UserTurn,
)


class FakeGateway:
    """Scripted gateway: each model round replays the next script; calls are recorded."""

    def __init__(
        self,
        events: list[StreamEvent] | None = None,
        error: ModelError | None = None,
        rounds: list[list[StreamEvent]] | None = None,
    ) -> None:
        self.rounds = rounds if rounds is not None else [events or []]
        self.error = error
        self.calls: list[dict[str, object]] = []

    def stream(
        self,
        *,
        model: str,
        system_prompt: str,
        max_tokens: int,
        turns,
        tools=(),
        hosted_tools=frozenset(),
    ) -> Iterator[StreamEvent]:
        self.calls.append(
            {
                "model": model,
                "system_prompt": system_prompt,
                "max_tokens": max_tokens,
                "turns": list(turns),
                "tools": [tool.name for tool in tools],
                "hosted_tools": hosted_tools,
            }
        )
        script = self.rounds[min(len(self.calls) - 1, len(self.rounds) - 1)]
        yield from script
        if self.error is not None:
            raise self.error


def install_gateway(
    app,
    events: list[StreamEvent] | None = None,
    error: ModelError | None = None,
    rounds: list[list[StreamEvent]] | None = None,
):
    gateway = FakeGateway(events, error, rounds)
    app.dependency_overrides[deps.get_gateway] = lambda: gateway
    return gateway


def install_settings(app, **keys: str | None):
    url = os.environ["DATABASE_URL"]
    app.dependency_overrides[get_settings] = lambda: Settings(database_url=url, **keys)


@pytest.fixture(autouse=True)
def reset_overrides(app):
    yield
    app.dependency_overrides.pop(deps.get_gateway, None)
    app.dependency_overrides.pop(get_settings, None)


def parse_sse(body: str) -> list[tuple[str, dict]]:
    frames: list[tuple[str, dict]] = []
    for block in body.strip().split("\n\n"):
        name: str | None = None
        data: str | None = None
        for line in block.splitlines():
            if line.startswith("event: "):
                name = line.removeprefix("event: ")
            elif line.startswith("data: "):
                data = line.removeprefix("data: ")
        if name is not None and data is not None:
            frames.append((name, json.loads(data)))
    return frames


def run_agent(client: TestClient, agent_id: str, prompt: str = "Hello"):
    with client.stream("POST", f"/api/agents/{agent_id}/run", json={"prompt": prompt}) as resp:
        return resp.status_code, parse_sse(resp.read().decode()), resp.headers


def test_requires_authentication(app):
    with TestClient(app) as client:
        response = client.post(f"/api/agents/{uuid4()}/run", json={"prompt": "hi"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_unknown_agent_is_404(app):
    client = signup_client(app, "live-unknown@example.com")
    response = client.post(f"/api/agents/{uuid4()}/run", json={"prompt": "hi"})
    assert response.status_code == 404


def test_other_users_agent_is_404(app):
    owner = signup_client(app, "live-owner@example.com")
    agent = create_agent(owner)
    stranger = signup_client(app, "live-stranger@example.com")
    response = stranger.post(f"/api/agents/{agent['id']}/run", json={"prompt": "hi"})
    assert response.status_code == 404


def test_provider_without_key_points_to_connections(app):
    client = signup_client(app, "live-mock@example.com")
    agent = create_agent(client, model="gpt-5.4")
    response = client.post(f"/api/agents/{agent['id']}/run", json={"prompt": "hi"})
    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "LIVE_RUN_DISABLED"
    assert "Connections" in error["message"]


def test_gateway_is_selected_by_agent_provider(app, monkeypatch):
    built: list[tuple[str, str]] = []

    def fake_build(spec, api_key):
        built.append((spec.id, api_key))
        return FakeGateway([])

    monkeypatch.setattr(deps, "build_gateway", fake_build)
    deps._gateways.clear()
    client = signup_client(app, "live-select@example.com")
    add_key(client, "deepseek", "sk-ds")
    add_key(client, "mistral", "sk-mi")
    agent = create_agent(client, model="deepseek-flash")

    with client.stream("POST", f"/api/agents/{agent['id']}/run", json={"prompt": "hi"}) as resp:
        frames = parse_sse(resp.read().decode())

    assert built == [("deepseek", "sk-ds")]
    assert frames[0][1]["provider"] == "deepseek"
    deps._gateways.clear()


def test_rejects_blank_prompt(app):
    install_gateway(app, [])
    client = signup_client(app, "live-blank@example.com")
    agent = create_agent(client)
    response = client.post(f"/api/agents/{agent['id']}/run", json={"prompt": "   "})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_disabled_without_api_key(app):
    client = signup_client(app, "live-nokey@example.com")
    agent = create_agent(client)
    response = client.post(f"/api/agents/{agent['id']}/run", json={"prompt": "hi"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "LIVE_RUN_DISABLED"


def test_streams_text_usage_and_completion(app):
    gateway = install_gateway(
        app,
        [TextDelta("Hello "), TextDelta("world"), Usage(12, 2), Completed("end_turn")],
    )
    client = signup_client(app, "live-happy@example.com")
    agent = create_agent(client)

    status, frames, headers = run_agent(client, agent["id"], "Say hello")

    assert status == 200
    assert headers["content-type"].startswith("text/event-stream")
    assert headers["x-accel-buffering"] == "no"
    assert [name for name, _ in frames] == ["start", "delta", "delta", "usage", "done"]
    assert "".join(data["text"] for name, data in frames if name == "delta") == "Hello world"
    assert frames[0][1] == {
        "runId": frames[0][1]["runId"],
        "agentId": agent["id"],
        "provider": "anthropic",
        "model": "claude-sonnet-5-5",
        "startedAt": frames[0][1]["startedAt"],
    }
    assert frames[3][1] == {"inputTokens": 12, "outputTokens": 2}
    assert frames[4][1]["status"] == "completed"
    assert frames[4][1]["stopReason"] == "end_turn"
    assert "error" not in frames[4][1]

    # The gateway received exactly the saved agent configuration and the prompt.
    assert gateway.calls == [
        {
            "model": "claude-sonnet-5-5",
            "system_prompt": "Sort incoming requests.",
            "max_tokens": 1024,
            "turns": [UserTurn("Say hello")],
            "tools": [],
            "hosted_tools": frozenset(),
        }
    ]


def test_midstream_failure_becomes_a_terminal_event(app):
    install_gateway(
        app,
        [TextDelta("partial")],
        error=ModelError("MODEL_RATE_LIMITED", "The model is busy right now."),
    )
    client = signup_client(app, "live-error@example.com")
    agent = create_agent(client)

    status, frames, _ = run_agent(client, agent["id"])

    assert status == 200
    assert [name for name, _ in frames] == ["start", "delta", "done"]
    done = frames[-1][1]
    assert done["status"] == "failed"
    assert done["error"] == {
        "code": "MODEL_RATE_LIMITED",
        "message": "The model is busy right now.",
    }


def test_refusal_is_reported_as_failed(app):
    install_gateway(app, [Completed("refusal", "cyber")])
    client = signup_client(app, "live-refusal@example.com")
    agent = create_agent(client)

    _, frames, _ = run_agent(client, agent["id"])

    done = frames[-1][1]
    assert done["status"] == "failed"
    assert done["error"]["code"] == "MODEL_REFUSAL"


def test_max_tokens_is_a_completed_run(app):
    install_gateway(app, [TextDelta("cut off"), Completed("max_tokens")])
    client = signup_client(app, "live-truncated@example.com")
    agent = create_agent(client)

    _, frames, _ = run_agent(client, agent["id"])

    done = frames[-1][1]
    assert done["status"] == "completed"
    assert done["stopReason"] == "max_tokens"
