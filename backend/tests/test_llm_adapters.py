"""Unit tests for the provider adapters. No test reaches a real provider."""

from types import SimpleNamespace

import httpx
import openai
import pytest

from app import llm
from app.llm import (
    AnthropicGateway,
    AssistantTurn,
    Completed,
    ModelError,
    OpenAICompatibleGateway,
    TextDelta,
    ToolCall,
    ToolResult,
    ToolResultsTurn,
    ToolSpec,
    Usage,
    UserTurn,
    build_gateway,
)
from app.providers import PROVIDER_BY_ID, PROVIDERS

REQUEST = httpx.Request("POST", "https://provider.test/v1/chat/completions")


def _status_error(cls, status: int):
    response = httpx.Response(status, request=REQUEST)
    return cls("provider said no", response=response, body=None)


def _chunk(content=None, finish=None, usage=None):
    delta = SimpleNamespace(content=content)
    choices = [SimpleNamespace(delta=delta, finish_reason=finish)] if content or finish else []
    return SimpleNamespace(choices=choices, usage=usage)


class FakeCompletions:
    def __init__(self, chunks=None, error=None):
        self.chunks = chunks or []
        self.error = error
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return iter(self.chunks)


class FakeOpenAI:
    """Stands in for openai.OpenAI; records constructor args and the chat call."""

    instances: list["FakeOpenAI"] = []
    completions = FakeCompletions()

    def __init__(self, *, api_key, base_url=None, **_):
        self.api_key = api_key
        self.base_url = base_url
        self.chat = SimpleNamespace(completions=FakeOpenAI.completions)
        FakeOpenAI.instances.append(self)


@pytest.fixture()
def fake_openai(monkeypatch):
    FakeOpenAI.instances = []
    FakeOpenAI.completions = FakeCompletions()
    monkeypatch.setattr(llm.openai, "OpenAI", FakeOpenAI)
    return FakeOpenAI


def _run(gateway: OpenAICompatibleGateway, system: str = "Be brief.") -> list:
    return list(
        gateway.stream(model="m", system_prompt=system, max_tokens=321, turns=[UserTurn("Hi")])
    )


def test_registry_lists_five_providers_in_table_order():
    assert [spec.id for spec in PROVIDERS] == [
        "anthropic",
        "deepseek",
        "openai",
        "google",
        "mistral",
    ]
    assert PROVIDER_BY_ID["deepseek"].base_url == "https://api.deepseek.com/v1"
    assert PROVIDER_BY_ID["openai"].max_tokens_field == "max_completion_tokens"
    assert PROVIDER_BY_ID["deepseek"].stream_usage is True
    assert PROVIDER_BY_ID["google"].stream_usage is False
    assert PROVIDER_BY_ID["mistral"].stream_usage is False


def test_each_default_model_is_a_fallback_model():
    for spec in PROVIDERS:
        assert spec.default_model in spec.fallback_models


def test_build_gateway_picks_transport():
    assert isinstance(build_gateway(PROVIDER_BY_ID["anthropic"], "sk-test"), AnthropicGateway)
    assert isinstance(build_gateway(PROVIDER_BY_ID["deepseek"], "sk-test"), OpenAICompatibleGateway)


def test_client_uses_provider_base_url(fake_openai):
    build_gateway(PROVIDER_BY_ID["google"], "key-g")
    build_gateway(PROVIDER_BY_ID["mistral"], "key-m")
    assert [i.base_url for i in fake_openai.instances] == [
        "https://generativelanguage.googleapis.com/v1beta/openai/",
        "https://api.mistral.ai/v1",
    ]
    assert fake_openai.instances[0].api_key == "key-g"


def test_openai_sends_max_completion_tokens_and_streams_usage(fake_openai):
    fake_openai.completions = FakeCompletions(
        chunks=[
            _chunk(content="Hel"),
            _chunk(content="lo", finish="stop"),
            SimpleNamespace(
                choices=[], usage=SimpleNamespace(prompt_tokens=5, completion_tokens=2)
            ),
        ]
    )
    gateway = build_gateway(PROVIDER_BY_ID["openai"], "key")
    events = list(
        gateway.stream(
            model="gpt-5.4",
            system_prompt="Be brief.",
            max_tokens=321,
            turns=[UserTurn("Hi")],
        )
    )

    call = fake_openai.completions.calls[0]
    assert call["model"] == "gpt-5.4"
    assert call["stream"] is True
    assert call["max_completion_tokens"] == 321
    assert "max_tokens" not in call
    assert call["stream_options"] == {"include_usage": True}
    assert call["messages"] == [
        {"role": "system", "content": "Be brief."},
        {"role": "user", "content": "Hi"},
    ]
    assert events == [TextDelta("Hel"), TextDelta("lo"), Usage(5, 2), Completed("end_turn")]


def test_deepseek_uses_max_tokens_and_streams_usage(fake_openai):
    fake_openai.completions = FakeCompletions(chunks=[_chunk(content="x", finish="stop")])
    gateway = build_gateway(PROVIDER_BY_ID["deepseek"], "key")
    _run(gateway, system="")

    call = fake_openai.completions.calls[0]
    assert call["max_tokens"] == 321
    assert "max_completion_tokens" not in call
    assert call["stream_options"] == {"include_usage": True}
    assert call["messages"] == [{"role": "user", "content": "Hi"}]


@pytest.mark.parametrize("provider_id", ["google", "mistral"])
def test_gemini_and_mistral_omit_stream_options(fake_openai, provider_id):
    fake_openai.completions = FakeCompletions(chunks=[_chunk(content="x", finish="stop")])
    gateway = build_gateway(PROVIDER_BY_ID[provider_id], "key")
    _run(gateway)

    call = fake_openai.completions.calls[0]
    assert call["max_tokens"] == 321
    assert "stream_options" not in call


def test_missing_usage_never_fails_the_run(fake_openai):
    fake_openai.completions = FakeCompletions(chunks=[_chunk(content="ok", finish="stop")])
    events = _run(build_gateway(PROVIDER_BY_ID["mistral"], "key"))
    assert events == [TextDelta("ok"), Completed("end_turn")]


def test_length_finish_maps_to_max_tokens(fake_openai):
    fake_openai.completions = FakeCompletions(chunks=[_chunk(content="cut", finish="length")])
    events = _run(build_gateway(PROVIDER_BY_ID["mistral"], "key"))
    assert events[-1] == Completed("max_tokens")


def test_content_filter_maps_to_refusal(fake_openai):
    fake_openai.completions = FakeCompletions(chunks=[_chunk(finish="content_filter")])
    events = _run(build_gateway(PROVIDER_BY_ID["mistral"], "key"))
    assert events == [Completed("refusal", "content_filter")]


def test_unknown_finish_reason_maps_to_end_turn(fake_openai):
    fake_openai.completions = FakeCompletions(chunks=[_chunk(content="a", finish="weird_reason")])
    events = _run(build_gateway(PROVIDER_BY_ID["mistral"], "key"))
    assert events[-1] == Completed("end_turn")


def test_reasoning_only_chunks_produce_no_text(fake_openai):
    chunk = SimpleNamespace(
        choices=[SimpleNamespace(delta=SimpleNamespace(content=None), finish_reason=None)],
        usage=None,
    )
    fake_openai.completions = FakeCompletions(chunks=[chunk, _chunk(finish="stop")])
    events = _run(build_gateway(PROVIDER_BY_ID["deepseek"], "key"))
    assert events == [Completed("end_turn")]


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (lambda: _status_error(openai.AuthenticationError, 401), "MODEL_AUTH_FAILED"),
        (lambda: _status_error(openai.PermissionDeniedError, 403), "MODEL_ACCESS_DENIED"),
        (lambda: _status_error(openai.RateLimitError, 429), "MODEL_RATE_LIMITED"),
        (lambda: _status_error(openai.NotFoundError, 404), "MODEL_UNAVAILABLE"),
        (lambda: _status_error(openai.BadRequestError, 400), "MODEL_ERROR"),
        (lambda: _status_error(openai.InternalServerError, 500), "MODEL_ERROR"),
        (
            lambda: openai.APIConnectionError(request=REQUEST),
            "MODEL_UNAVAILABLE",
        ),
    ],
)
def test_provider_errors_map_to_safe_codes(fake_openai, error, code):
    fake_openai.completions = FakeCompletions(error=error())
    with pytest.raises(ModelError) as caught:
        _run(build_gateway(PROVIDER_BY_ID["openai"], "key"))
    assert caught.value.code == code


SPEC = ToolSpec(
    "http_request",
    "Fetch a URL.",
    {"type": "object", "properties": {"url": {"type": "string"}}},
)


def _tool_chunk(index, *, id=None, name=None, arguments=None, finish=None):
    function = SimpleNamespace(name=name, arguments=arguments)
    call = SimpleNamespace(index=index, id=id, function=function)
    delta = SimpleNamespace(content=None, tool_calls=[call])
    return SimpleNamespace(choices=[SimpleNamespace(delta=delta, finish_reason=finish)], usage=None)


def test_openai_sends_tools_and_assembles_streamed_tool_calls(fake_openai):
    fake_openai.completions = FakeCompletions(
        chunks=[
            _tool_chunk(0, id="call_a", name="http_request", arguments='{"url":'),
            _tool_chunk(0, arguments=' "https://api.example.com/x"}'),
            _tool_chunk(0, finish="tool_calls"),
        ]
    )
    gateway = build_gateway(PROVIDER_BY_ID["openai"], "key")
    events = list(
        gateway.stream(
            model="gpt-5.4", system_prompt="", max_tokens=50, turns=[UserTurn("Hi")], tools=[SPEC]
        )
    )

    assert fake_openai.completions.calls[0]["tools"] == [
        {
            "type": "function",
            "function": {
                "name": "http_request",
                "description": "Fetch a URL.",
                "parameters": SPEC.input_schema,
            },
        }
    ]
    assert events == [
        ToolCall("call_a", "http_request", {"url": "https://api.example.com/x"}),
        Completed("tool_use"),
    ]


def test_openai_serializes_the_tool_round_trip(fake_openai):
    fake_openai.completions = FakeCompletions(chunks=[_chunk(content="ok", finish="stop")])
    turns = [
        UserTurn("Hi"),
        AssistantTurn("", (ToolCall("call_a", "http_request", {"url": "https://x"}),)),
        ToolResultsTurn((ToolResult("call_a", "boom", is_error=True),)),
    ]
    list(
        build_gateway(PROVIDER_BY_ID["openai"], "key").stream(
            model="m", system_prompt="", max_tokens=5, turns=turns, tools=[SPEC]
        )
    )

    assert fake_openai.completions.calls[0]["messages"] == [
        {"role": "user", "content": "Hi"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "call_a",
                    "type": "function",
                    "function": {"name": "http_request", "arguments": '{"url": "https://x"}'},
                }
            ],
        },
        {"role": "tool", "tool_call_id": "call_a", "content": "Error: boom"},
    ]


@pytest.fixture()
def fake_anthropic(monkeypatch):
    """Replace the Anthropic client; tests set `final` and read the request `params`."""
    state: dict = {"final": None, "params": None}

    class Stream:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def __iter__(self):
            delta = SimpleNamespace(type="text_delta", text="Let me check.")
            return iter([SimpleNamespace(type="content_block_delta", delta=delta)])

        def get_final_message(self):
            return state["final"]

    class Client:
        def __init__(self, **_):
            self.messages = SimpleNamespace(stream=self._stream)

        def _stream(self, **params):
            state["params"] = params
            return Stream()

    monkeypatch.setattr(llm.anthropic, "Anthropic", Client)
    return state


def _anthropic_final(content, stop_reason):
    usage = SimpleNamespace(input_tokens=3, output_tokens=4)
    return SimpleNamespace(content=content, usage=usage, stop_reason=stop_reason)


def test_anthropic_sends_tools_and_yields_tool_use_blocks(fake_anthropic):
    block = SimpleNamespace(
        type="tool_use", id="toolu_1", name="http_request", input={"url": "https://x"}
    )
    fake_anthropic["final"] = _anthropic_final([block], "tool_use")
    gateway = build_gateway(PROVIDER_BY_ID["anthropic"], "key")

    events = list(
        gateway.stream(
            model="claude-sonnet-5-5",
            system_prompt="Be brief.",
            max_tokens=100,
            turns=[UserTurn("Hi")],
            tools=[SPEC],
        )
    )

    params = fake_anthropic["params"]
    assert params["tools"] == [
        {"name": "http_request", "description": "Fetch a URL.", "input_schema": SPEC.input_schema}
    ]
    assert params["system"] == "Be brief."
    assert "temperature" not in params
    assert events == [
        TextDelta("Let me check."),
        ToolCall("toolu_1", "http_request", {"url": "https://x"}),
        Usage(3, 4),
        Completed("tool_use"),
    ]


def test_anthropic_serializes_the_tool_round_trip(fake_anthropic):
    fake_anthropic["final"] = _anthropic_final([], "end_turn")
    turns = [
        UserTurn("Hi"),
        AssistantTurn("Checking.", (ToolCall("toolu_1", "http_request", {"url": "https://x"}),)),
        ToolResultsTurn((ToolResult("toolu_1", "HTTP 200", is_error=False),)),
    ]
    list(
        build_gateway(PROVIDER_BY_ID["anthropic"], "key").stream(
            model="claude-sonnet-5-5", system_prompt="", max_tokens=5, turns=turns
        )
    )

    assert fake_anthropic["params"]["messages"] == [
        {"role": "user", "content": "Hi"},
        {
            "role": "assistant",
            "content": [
                {"type": "text", "text": "Checking."},
                {
                    "type": "tool_use",
                    "id": "toolu_1",
                    "name": "http_request",
                    "input": {"url": "https://x"},
                },
            ],
        },
        {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": "toolu_1",
                    "content": "HTTP 200",
                    "is_error": False,
                }
            ],
        },
    ]
