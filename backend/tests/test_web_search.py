"""Provider-hosted web search: the Anthropic request, progress events, replay and pause_turn."""

from types import SimpleNamespace

import pytest
from anthropic.types import ServerToolUseBlock, TextBlock, WebSearchToolResultBlock
from helpers import add_key, create_agent, signup_client
from test_live_runs import install_gateway, run_agent

from app import llm
from app.llm import (
    AssistantTurn,
    Completed,
    HostedToolEnd,
    HostedToolStart,
    ProviderContent,
    TextDelta,
    ToolCall,
    ToolResultsTurn,
    Usage,
    UserTurn,
    build_gateway,
)
from app.llm_hosted import anthropic_hosted_tools, search_summary, web_search_type
from app.providers import PROVIDER_BY_ID
from app.services.live_runs import hosted_tools_for

SEARCH = ServerToolUseBlock.model_construct(
    type="server_tool_use", id="srvtoolu_1", name="web_search", input={"query": "weather"}
)
RESULTS = WebSearchToolResultBlock.model_construct(
    type="web_search_tool_result",
    tool_use_id="srvtoolu_1",
    content=[
        {
            "type": "web_search_result",
            "url": "https://a.test",
            "title": "A",
            "encrypted_content": "x",
        }
    ],
)
ANSWER = TextBlock.model_construct(type="text", text="It is sunny.")


@pytest.mark.parametrize(
    ("model", "expected"),
    [
        ("claude-opus-5-5", "web_search_20260209"),
        ("claude-sonnet-5-5", "web_search_20260209"),
        ("claude-sonnet-4-6", "web_search_20260209"),
        ("claude-fable-5-2", "web_search_20260209"),
        ("claude-opus-4-5", "web_search_20250305"),
        ("claude-haiku-5-5", "web_search_20250305"),
        ("claude-sonnet-4-5-20250929", "web_search_20250305"),
    ],
)
def test_tool_version_follows_the_model(model, expected):
    assert web_search_type(model) == expected


def test_hosted_tool_definitions():
    assert anthropic_hosted_tools("claude-opus-5-5", frozenset()) == []
    assert anthropic_hosted_tools("claude-opus-5-5", frozenset({"web_search"})) == [
        {"type": "web_search_20260209", "name": "web_search", "max_uses": 5}
    ]


def test_search_summary_handles_results_and_errors():
    assert search_summary([{}, {}]) == (True, "2 results")
    assert search_summary([{}]) == (True, "1 result")
    assert search_summary({"type": "x", "error_code": "max_uses_exceeded"}) == (
        False,
        "Search failed (max_uses_exceeded)",
    )


def test_only_providers_that_host_it_get_web_search():
    assert hosted_tools_for("anthropic", ["web_search", "http_request"]) == {"web_search"}
    assert hosted_tools_for("anthropic", ["http_request"]) == frozenset()
    assert hosted_tools_for("deepseek", ["web_search"]) == frozenset()
    assert hosted_tools_for("nope", ["web_search"]) == frozenset()


@pytest.fixture()
def fake_anthropic(monkeypatch):
    """A streaming client whose final message holds a search, its results and an answer."""
    state: dict = {"params": None, "content": [SEARCH, RESULTS, ANSWER], "stop": "end_turn"}

    class Stream:
        def __init__(self) -> None:
            self.current_message_snapshot = SimpleNamespace(content=state["content"])

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def __iter__(self):
            count = len(state["content"])
            events = [SimpleNamespace(type="content_block_stop", index=i) for i in range(count)]
            delta = SimpleNamespace(type="text_delta", text="It is sunny.")
            events.insert(count - 1, SimpleNamespace(type="content_block_delta", delta=delta))
            return iter(events)

        def get_final_message(self):
            usage = SimpleNamespace(input_tokens=10, output_tokens=5)
            return SimpleNamespace(content=state["content"], usage=usage, stop_reason=state["stop"])

    class Client:
        def __init__(self, **_):
            self.messages = SimpleNamespace(stream=self._stream)

        def _stream(self, **params):
            state["params"] = params
            return Stream()

    monkeypatch.setattr(llm.anthropic, "Anthropic", Client)
    return state


def test_anthropic_requests_search_and_reports_its_progress(fake_anthropic):
    gateway = build_gateway(PROVIDER_BY_ID["anthropic"], "key")
    events = list(
        gateway.stream(
            model="claude-opus-5-5",
            system_prompt="",
            max_tokens=100,
            turns=[UserTurn("Weather?")],
            hosted_tools=frozenset({"web_search"}),
        )
    )

    assert fake_anthropic["params"]["tools"] == [
        {"type": "web_search_20260209", "name": "web_search", "max_uses": 5}
    ]
    assert events[:3] == [
        HostedToolStart("srvtoolu_1", "web_search", {"query": "weather"}),
        HostedToolEnd("srvtoolu_1", "web_search", True, "1 result"),
        TextDelta("It is sunny."),
    ]
    content = events[3]
    assert isinstance(content, ProviderContent)
    assert [block["type"] for block in content.blocks] == [
        "server_tool_use",
        "web_search_tool_result",
        "text",
    ]
    assert events[4:] == [Usage(10, 5), Completed("end_turn")]


def test_no_tools_are_sent_when_search_is_off(fake_anthropic):
    fake_anthropic["content"] = [ANSWER]
    gateway = build_gateway(PROVIDER_BY_ID["anthropic"], "key")
    events = list(
        gateway.stream(model="claude-opus-5-5", system_prompt="", max_tokens=10, turns=[])
    )
    assert "tools" not in fake_anthropic["params"]
    assert not any(isinstance(event, ProviderContent) for event in events)


def test_replayed_turns_use_the_provider_content(fake_anthropic):
    blocks = ({"type": "server_tool_use", "id": "s1", "name": "web_search", "input": {}},)
    turns = [UserTurn("Hi"), AssistantTurn("", (), blocks)]
    list(
        build_gateway(PROVIDER_BY_ID["anthropic"], "key").stream(
            model="claude-opus-5-5", system_prompt="", max_tokens=10, turns=turns
        )
    )
    assert fake_anthropic["params"]["messages"][1] == {"role": "assistant", "content": list(blocks)}


def test_run_streams_search_progress_and_asks_for_it(app):
    gateway = install_gateway(
        app,
        rounds=[
            [
                HostedToolStart("s1", "web_search", {"query": "news"}),
                HostedToolEnd("s1", "web_search", True, "3 results"),
                TextDelta("Here is the news."),
                Completed("end_turn"),
            ]
        ],
    )
    client = signup_client(app, "ws-run@example.com")
    add_key(client, "anthropic")
    agent = create_agent(client, tools=["web_search"])

    status, frames, _ = run_agent(client, agent["id"])

    assert status == 200
    assert gateway.calls[0]["hosted_tools"] == {"web_search"}
    assert frames[1] == (
        "tool:start",
        {"id": "s1", "name": "web_search", "input": {"query": "news"}},
    )
    assert frames[2] == (
        "tool:end",
        {"id": "s1", "name": "web_search", "ok": True, "summary": "3 results"},
    )
    assert frames[-1][0] == "done"


def test_paused_turn_is_resumed_with_its_content(app):
    blocks = ({"type": "server_tool_use", "id": "s1", "name": "web_search", "input": {}},)
    gateway = install_gateway(
        app,
        rounds=[
            [TextDelta("Searching. "), ProviderContent(blocks), Completed("pause_turn")],
            [TextDelta("Done."), Completed("end_turn")],
        ],
    )
    client = signup_client(app, "ws-pause@example.com")
    add_key(client, "anthropic")
    agent = create_agent(client, tools=["web_search"])

    status, frames, _ = run_agent(client, agent["id"])

    assert status == 200
    assert len(gateway.calls) == 2
    turns = gateway.calls[1]["turns"]
    assert isinstance(turns[-1], AssistantTurn)
    assert turns[-1].provider_content == blocks
    assert not any(isinstance(turn, ToolResultsTurn) for turn in turns)
    assert frames[-1][1]["status"] == "completed"


def test_search_content_is_kept_alongside_client_tool_calls(app):
    blocks = ({"type": "text", "text": "x"},)
    gateway = install_gateway(
        app,
        rounds=[
            [ToolCall("c1", "nope", {}), ProviderContent(blocks), Completed("tool_use")],
            [TextDelta("Ok."), Completed("end_turn")],
        ],
    )
    client = signup_client(app, "ws-mixed@example.com")
    add_key(client, "anthropic")
    agent = create_agent(client, tools=["web_search"])

    run_agent(client, agent["id"])

    assistant = gateway.calls[1]["turns"][1]
    assert assistant.provider_content == blocks
    assert assistant.tool_calls == (ToolCall("c1", "nope", {}),)


def test_other_providers_are_never_asked_to_search(app):
    gateway = install_gateway(app, rounds=[[TextDelta("Hi"), Completed("end_turn")]])
    client = signup_client(app, "ws-deepseek@example.com")
    add_key(client, "deepseek")
    agent = create_agent(client, model="deepseek-flash", tools=["web_search"])

    status, _, _ = run_agent(client, agent["id"])

    assert status == 200
    assert gateway.calls[0]["hosted_tools"] == frozenset()
