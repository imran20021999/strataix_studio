"""A knowledge tool in a live run: real pgvector ranking with a fake embedder."""

import pytest
from helpers import create_agent, signup_client
from knowledge_helpers import create_knowledge_tool, install_knowledge, reset_knowledge
from test_knowledge_api import upload
from test_live_runs import install_gateway, run_agent

from app import deps
from app.config import get_settings
from app.llm import Completed, TextDelta, ToolCall, ToolResultsTurn


@pytest.fixture(autouse=True)
def reset(app):
    yield
    reset_knowledge(app)
    app.dependency_overrides.pop(deps.get_gateway, None)
    app.dependency_overrides.pop(get_settings, None)


def _setup(app, email):
    install_knowledge(app)
    client = signup_client(app, email)
    tool = create_knowledge_tool(client)
    upload(client, tool["id"], name="alpha.txt", data=b"alpha alpha alpha facts")
    upload(client, tool["id"], name="beta.txt", data=b"beta beta beta facts")
    agent = create_agent(client, tools=[f"custom:{tool['id']}"])
    return client, agent


def test_search_returns_the_closest_passage_first(app):
    gateway = install_gateway(
        app,
        rounds=[
            [ToolCall("c1", "docs", {"query": "tell me about beta"}), Completed("tool_use")],
            [TextDelta("Done."), Completed("end_turn")],
        ],
    )
    client, agent = _setup(app, "k-run@example.com")

    status, frames, _ = run_agent(client, agent["id"])

    assert status == 200
    assert [name for name, _ in frames][:3] == ["start", "tool:start", "tool:end"]
    assert frames[2][1]["ok"] is True
    assert frames[2][1]["summary"] == "2 passages"
    result_turn = gateway.calls[1]["turns"][-1]
    assert isinstance(result_turn, ToolResultsTurn)
    content = result_turn.results[0].content
    assert content.index("beta.txt") < content.index("alpha.txt")
    assert gateway.calls[0]["tools"] == ["docs"]


def test_knowledge_tool_is_omitted_without_an_embedder(app):
    gateway = install_gateway(app, rounds=[[TextDelta("Hi."), Completed("end_turn")]])
    client, agent = _setup(app, "k-run-nokey@example.com")
    reset_knowledge(app)

    status, _, _ = run_agent(client, agent["id"])

    assert status == 200
    assert gateway.calls[0]["tools"] == []
