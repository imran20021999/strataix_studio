"""Provider SDK boundary for live agent runs.

Only this module talks to model providers. It exposes a small domain event stream so the
rest of the application never imports a provider SDK directly. Anthropic uses its own SDK;
DeepSeek, OpenAI, Google Gemini and Mistral share one OpenAI-compatible adapter.

Conversations are provider-neutral (`Turn`, `ToolSpec`, `ToolCall`, `ToolResult`). Each adapter
converts them to its own wire format, so the run loop never sees provider payloads.
"""

import json
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import islice
from typing import Any, Protocol

import anthropic
import openai

from .llm_hosted import (
    SERVER_BLOCK_TYPES,
    anthropic_hosted_tools,
    code_summary,
    hosted_tool_name,
    is_code_result,
    search_summary,
)
from .providers import MaxTokensField, ProviderModel, ProviderSpec

DISCOVERY_TIMEOUT_SECONDS = 5.0
MAX_DISCOVERED_MODELS = 300


@dataclass(frozen=True)
class TextDelta:
    """One incremental piece of the model's reply."""

    text: str


@dataclass(frozen=True)
class Usage:
    """Token accounting for one model round."""

    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class Completed:
    """The model finished a round. `refusal_category` is set only for safety refusals."""

    stop_reason: str | None
    refusal_category: str | None = None


@dataclass(frozen=True)
class ToolSpec:
    """A tool the model may call: its name, purpose and JSON-schema input."""

    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    """The model's request to run a tool. `id` links the result back to this request."""

    id: str
    name: str
    input: dict[str, Any]


@dataclass(frozen=True)
class ToolResult:
    """The output of a tool call, sent back to the model."""

    call_id: str
    content: str
    is_error: bool = False


@dataclass(frozen=True)
class HostedToolStart:
    """The provider started running one of its own tools, such as web search."""

    id: str
    name: str
    input: dict[str, Any]


@dataclass(frozen=True)
class HostedToolEnd:
    """A provider-run tool finished. Nothing for the server to execute."""

    id: str
    name: str
    ok: bool
    summary: str


@dataclass(frozen=True)
class ProviderContent:
    """The round's raw assistant content, for providers that need it replayed verbatim."""

    blocks: tuple[dict[str, Any], ...]


@dataclass(frozen=True)
class UserTurn:
    text: str


@dataclass(frozen=True)
class AssistantTurn:
    """What the model said in one round, including any tool calls it requested.

    `provider_content`, when set, is replayed as-is instead of being rebuilt from the text and
    tool calls (needed when the provider ran its own tools inside the round).
    """

    text: str
    tool_calls: tuple[ToolCall, ...] = ()
    provider_content: tuple[dict[str, Any], ...] = ()


@dataclass(frozen=True)
class ToolResultsTurn:
    results: tuple[ToolResult, ...]


Turn = UserTurn | AssistantTurn | ToolResultsTurn
StreamEvent = (
    TextDelta | ToolCall | Usage | Completed | HostedToolStart | HostedToolEnd | ProviderContent
)


class ModelError(Exception):
    """A safe, user-presentable failure from the model provider."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class ModelGateway(Protocol):
    """The seam services use; tests substitute a scripted implementation."""

    def stream(
        self,
        *,
        model: str,
        system_prompt: str,
        max_tokens: int,
        turns: Sequence[Turn],
        tools: Sequence[ToolSpec] = (),
        hosted_tools: frozenset[str] = frozenset(),
    ) -> Iterator[StreamEvent]:
        """Yield text deltas and tool calls, then usage, then completion for one model round.

        `hosted_tools` names provider-run tools (such as `web_search`); adapters whose provider
        lacks them ignore them.
        """
        ...


class Embedder(Protocol):
    """Turns text into vectors for knowledge search; tests substitute a fake."""

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Return one vector per input text, in order."""
        ...


EMBEDDING_MODEL = "text-embedding-3-small"
EMBED_BATCH = 100


class OpenAIEmbedder:
    """OpenAI embeddings (1536 dimensions)."""

    def __init__(self, api_key: str) -> None:
        self._client = openai.OpenAI(api_key=api_key)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        try:
            for start in range(0, len(texts), EMBED_BATCH):
                batch = list(texts[start : start + EMBED_BATCH])
                response = self._client.embeddings.create(model=EMBEDDING_MODEL, input=batch)
                vectors.extend(item.embedding for item in response.data)
        except openai.AuthenticationError:
            raise ModelError("MODEL_AUTH_FAILED", "The server's OpenAI key was rejected.") from None
        except openai.RateLimitError:
            raise ModelError("MODEL_RATE_LIMITED", "The embedding service is busy.") from None
        except openai.APIConnectionError:
            raise ModelError(
                "MODEL_UNAVAILABLE", "Could not reach the embedding service."
            ) from None
        except openai.APIStatusError:
            raise ModelError("MODEL_ERROR", "The embedding service returned an error.") from None
        return vectors


# First match wins, so the more specific classes come before their parents.
_AUTH = (anthropic.AuthenticationError, openai.AuthenticationError)
_DENIED = (anthropic.PermissionDeniedError, openai.PermissionDeniedError)
_MISSING = (anthropic.NotFoundError, openai.NotFoundError)
_BUSY = (anthropic.RateLimitError, openai.RateLimitError)
_OFFLINE = (anthropic.APIConnectionError, openai.APIConnectionError)
_STATUS = (anthropic.APIStatusError, openai.APIStatusError)

_ERRORS: tuple[tuple[tuple[type[Exception], ...], str, str], ...] = (
    (_AUTH, "MODEL_AUTH_FAILED", "The server's model key was rejected."),
    (_DENIED, "MODEL_ACCESS_DENIED", "The server's model key cannot use this model."),
    (_MISSING, "MODEL_UNAVAILABLE", "This model is not available."),
    (_BUSY, "MODEL_RATE_LIMITED", "The model is busy right now. Try again in a moment."),
    (_OFFLINE, "MODEL_UNAVAILABLE", "Could not reach the model service."),
    ((openai.BadRequestError,), "MODEL_ERROR", "The model service rejected the request."),
    (_STATUS, "MODEL_ERROR", "The model service returned an error."),
)


def model_error_for(exc: Exception) -> ModelError | None:
    """The user-presentable form of a provider SDK failure, or None for anything else."""
    for kinds, code, message in _ERRORS:
        if isinstance(exc, kinds):
            return ModelError(code, message)
    return None


def build_gateway(spec: ProviderSpec, api_key: str) -> ModelGateway:
    """Create the adapter for a provider. Callers cache the result per key."""
    if spec.transport == "anthropic":
        return AnthropicGateway(api_key)
    return OpenAICompatibleGateway(
        api_key,
        base_url=spec.base_url,
        max_tokens_field=spec.max_tokens_field,
        stream_usage=spec.stream_usage,
    )


class AnthropicGateway:
    """Streams one model round through the official Anthropic SDK."""

    def __init__(self, api_key: str) -> None:
        self._client = anthropic.Anthropic(api_key=api_key)

    def stream(
        self,
        *,
        model: str,
        system_prompt: str,
        max_tokens: int,
        turns: Sequence[Turn],
        tools: Sequence[ToolSpec] = (),
        hosted_tools: frozenset[str] = frozenset(),
    ) -> Iterator[StreamEvent]:
        # Current Claude models reject temperature/top_p; adaptive thinking is the default,
        # so the request deliberately carries neither.
        params: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": _anthropic_messages(turns),
        }
        if system_prompt:
            params["system"] = system_prompt
        request_tools = [_anthropic_tool(spec) for spec in tools]
        request_tools += anthropic_hosted_tools(model, hosted_tools)
        if request_tools:
            params["tools"] = request_tools
        try:
            with self._client.messages.stream(**params) as stream:
                for event in stream:
                    if event.type == "content_block_delta" and event.delta.type == "text_delta":
                        yield TextDelta(event.delta.text)
                    elif event.type == "content_block_stop":
                        block = stream.current_message_snapshot.content[event.index]
                        hosted = _hosted_event(block.model_dump(mode="json", exclude_none=True))
                        if hosted is not None:
                            yield hosted
                final = stream.get_final_message()
        except anthropic.APIError as exc:
            raise model_error_for(exc) or exc from None

        for block in final.content:
            if block.type == "tool_use":
                yield ToolCall(block.id, block.name, _object_dict(block.input))
        if final.stop_reason == "pause_turn" or any(
            block.type in SERVER_BLOCK_TYPES for block in final.content
        ):
            yield ProviderContent(
                tuple(block.model_dump(mode="json", exclude_none=True) for block in final.content)
            )
        yield Usage(final.usage.input_tokens, final.usage.output_tokens)
        yield Completed(final.stop_reason, _refusal_category(final))


def _anthropic_messages(turns: Sequence[Turn]) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = []
    for turn in turns:
        if isinstance(turn, UserTurn):
            messages.append({"role": "user", "content": turn.text})
        elif isinstance(turn, AssistantTurn):
            content = list(turn.provider_content) or _anthropic_blocks(turn)
            messages.append({"role": "assistant", "content": content})
        else:
            results = [
                {
                    "type": "tool_result",
                    "tool_use_id": result.call_id,
                    "content": result.content,
                    "is_error": result.is_error,
                }
                for result in turn.results
            ]
            messages.append({"role": "user", "content": results})
    return messages


def _anthropic_blocks(turn: AssistantTurn) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = [{"type": "text", "text": turn.text}] if turn.text else []
    for call in turn.tool_calls:
        blocks.append({"type": "tool_use", "id": call.id, "name": call.name, "input": call.input})
    return blocks


def _anthropic_tool(spec: ToolSpec) -> dict[str, Any]:
    return {"name": spec.name, "description": spec.description, "input_schema": spec.input_schema}


def _hosted_event(block: dict[str, Any]) -> HostedToolStart | HostedToolEnd | None:
    """Progress events for blocks the provider ran itself; None for every other block."""
    if block.get("type") == "server_tool_use":
        name = hosted_tool_name(str(block.get("name", "")))
        return HostedToolStart(str(block.get("id", "")), name, _object_dict(block.get("input")))
    block_id = str(block.get("tool_use_id", ""))
    if block.get("type") == "web_search_tool_result":
        ok, summary = search_summary(block.get("content"))
        return HostedToolEnd(block_id, "web_search", ok, summary)
    if is_code_result(str(block.get("type", ""))):
        ok, summary = code_summary(block.get("content"))
        return HostedToolEnd(block_id, "code_interpreter", ok, summary)
    return None


def _object_dict(value: object) -> dict[str, Any]:
    return dict(value) if isinstance(value, dict) else {}


def _refusal_category(message: anthropic.types.Message) -> str | None:
    """Return the safety category for a refusal, when the API supplies one."""
    if message.stop_reason != "refusal":
        return None
    details = message.stop_details
    return details.category if details is not None else None


class OpenAICompatibleGateway:
    """Streams one model round through the official OpenAI SDK against any compatible API.

    Provider differences are flags: the max-tokens argument name and whether streamed usage
    is requested. Missing usage never fails a run.
    """

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str | None,
        max_tokens_field: MaxTokensField,
        stream_usage: bool,
    ) -> None:
        self._client = openai.OpenAI(api_key=api_key, base_url=base_url)
        self._max_tokens_field = max_tokens_field
        self._stream_usage = stream_usage

    def stream(
        self,
        *,
        model: str,
        system_prompt: str,
        max_tokens: int,
        turns: Sequence[Turn],
        tools: Sequence[ToolSpec] = (),
        hosted_tools: frozenset[str] = frozenset(),
    ) -> Iterator[StreamEvent]:
        options: dict[str, Any] = {
            **_request_options(self._max_tokens_field, max_tokens, self._stream_usage),
            "messages": _openai_messages(system_prompt, turns),
        }
        if tools:
            options["tools"] = [_openai_tool(spec) for spec in tools]
        partial_calls: dict[int, _PartialCall] = {}
        try:
            response = self._client.chat.completions.create(model=model, stream=True, **options)
            finish_reason: str | None = None
            usage: openai.types.CompletionUsage | None = None
            for chunk in response:
                if chunk.usage is not None:
                    usage = chunk.usage
                for choice in chunk.choices:
                    if choice.delta.content:
                        yield TextDelta(choice.delta.content)
                    for partial in getattr(choice.delta, "tool_calls", None) or []:
                        _merge_partial(partial_calls, partial)
                    if choice.finish_reason:
                        finish_reason = choice.finish_reason
        except openai.APIError as exc:
            raise model_error_for(exc) or exc from None

        yield from _finished_calls(partial_calls)
        if usage is not None:
            yield Usage(usage.prompt_tokens or 0, usage.completion_tokens or 0)
        yield _completion_from_finish(finish_reason)


@dataclass
class _PartialCall:
    """A tool call being assembled from streamed fragments."""

    id: str = ""
    name: str = ""
    arguments: str = ""


def _merge_partial(calls: dict[int, _PartialCall], partial: Any) -> None:
    entry = calls.setdefault(partial.index, _PartialCall())
    if partial.id:
        entry.id = partial.id
    function = partial.function
    if function is not None:
        if function.name:
            entry.name = function.name
        if function.arguments:
            entry.arguments += function.arguments


def _finished_calls(calls: dict[int, _PartialCall]) -> Iterator[ToolCall]:
    for index, call in sorted(calls.items()):
        yield ToolCall(call.id or f"call_{index}", call.name, _parse_arguments(call.arguments))


def _parse_arguments(raw: str) -> dict[str, Any]:
    """Arguments arrive as a JSON string. Malformed JSON becomes empty input."""
    try:
        value = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def _openai_messages(system_prompt: str, turns: Sequence[Turn]) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    for turn in turns:
        if isinstance(turn, UserTurn):
            messages.append({"role": "user", "content": turn.text})
        elif isinstance(turn, AssistantTurn):
            messages.append(_openai_assistant(turn))
        else:
            for result in turn.results:
                messages.append(
                    {"role": "tool", "tool_call_id": result.call_id, "content": _tool_text(result)}
                )
    return messages


def _openai_assistant(turn: AssistantTurn) -> dict[str, Any]:
    message: dict[str, Any] = {"role": "assistant", "content": turn.text or None}
    if turn.tool_calls:
        message["tool_calls"] = [
            {
                "id": call.id,
                "type": "function",
                "function": {"name": call.name, "arguments": json.dumps(call.input)},
            }
            for call in turn.tool_calls
        ]
    return message


def _tool_text(result: ToolResult) -> str:
    return f"Error: {result.content}" if result.is_error else result.content


def _openai_tool(spec: ToolSpec) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": spec.name,
            "description": spec.description,
            "parameters": spec.input_schema,
        },
    }


def _request_options(field: MaxTokensField, max_tokens: int, stream_usage: bool) -> dict[str, Any]:
    """Per-provider request options that are flags, not separate code paths."""
    options: dict[str, Any] = {field: max_tokens}
    if stream_usage:
        options["stream_options"] = {"include_usage": True}
    return options


def _completion_from_finish(finish_reason: str | None) -> Completed:
    """Map OpenAI finish reasons onto the Anthropic vocabulary the service already uses."""
    if finish_reason == "length":
        return Completed("max_tokens")
    if finish_reason == "content_filter":
        return Completed("refusal", "content_filter")
    if finish_reason == "tool_calls":
        return Completed("tool_use")
    return Completed("end_turn")


def list_provider_models(spec: ProviderSpec, api_key: str) -> list[ProviderModel]:
    """Fetch a provider's model list. Raw ids are filtered by `app.catalog`."""
    if spec.transport == "anthropic":
        anthropic_client = anthropic.Anthropic(
            api_key=api_key, timeout=DISCOVERY_TIMEOUT_SECONDS, max_retries=0
        )
        return [
            ProviderModel(model.id, model.display_name or model.id)
            for model in islice(anthropic_client.models.list(), MAX_DISCOVERED_MODELS)
        ]
    openai_client = openai.OpenAI(
        api_key=api_key,
        base_url=spec.base_url,
        timeout=DISCOVERY_TIMEOUT_SECONDS,
        max_retries=0,
    )
    return [
        ProviderModel(model.id, model.id)
        for model in islice(openai_client.models.list(), MAX_DISCOVERED_MODELS)
    ]
