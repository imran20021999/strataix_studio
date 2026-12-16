"""Provider catalog: static facts about each model provider. No SDK imports here.

The table is the single source for ids, transports and fallback model lists.
Live discovery lives in `app.llm`, and `app.catalog` applies the chat-model filters.
"""

import re
from dataclasses import dataclass
from typing import Literal

Transport = Literal["anthropic", "openai"]
MaxTokensField = Literal["max_tokens", "max_completion_tokens"]


@dataclass(frozen=True)
class ProviderModel:
    """One chat model a provider offers, with a display label."""

    id: str
    label: str


@dataclass(frozen=True)
class ProviderSpec:
    """Static facts about one model provider. Keys come from the workspace's connections."""

    id: str
    label: str
    transport: Transport
    base_url: str | None
    fallback_models: tuple[str, ...]
    default_model: str
    max_tokens_field: MaxTokensField = "max_tokens"
    stream_usage: bool = False
    # Built-in tools the provider runs itself (no server-side execution).
    hosted_tools: frozenset[str] = frozenset()


PROVIDERS: tuple[ProviderSpec, ...] = (
    ProviderSpec(
        id="anthropic",
        label="Anthropic",
        transport="anthropic",
        base_url=None,
        fallback_models=("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"),
        default_model="claude-sonnet-5-5",
        hosted_tools=frozenset({"web_search", "code_interpreter"}),
    ),
    ProviderSpec(
        id="deepseek",
        label="DeepSeek",
        transport="openai",
        base_url="https://api.deepseek.com/v1",
        fallback_models=("deepseek-flash", "deepseek-v4-pro"),
        default_model="deepseek-flash",
        stream_usage=True,
    ),
    ProviderSpec(
        id="openai",
        label="OpenAI",
        transport="openai",
        base_url=None,
        fallback_models=("gpt-5.4", "gpt-5.4-mini", "gpt-4o"),
        default_model="gpt-5.4",
        max_tokens_field="max_completion_tokens",
        stream_usage=True,
    ),
    ProviderSpec(
        id="google",
        label="Google Gemini",
        transport="openai",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        fallback_models=("gemini-2.5-pro", "gemini-2.5-flash"),
        default_model="gemini-2.5-pro",
    ),
    ProviderSpec(
        id="mistral",
        label="Mistral",
        transport="openai",
        base_url="https://api.mistral.ai/v1",
        fallback_models=("mistral-large-latest", "mistral-medium-latest", "mistral-small-latest"),
        default_model="mistral-large-latest",
    ),
)

PROVIDER_BY_ID: dict[str, ProviderSpec] = {spec.id: spec for spec in PROVIDERS}


_PREFIXES: tuple[tuple[str, str], ...] = (
    ("claude", "anthropic"),
    ("deepseek", "deepseek"),
    ("chatgpt", "openai"),
    ("gpt", "openai"),
    ("gemini", "google"),
    ("mistral", "mistral"),
    ("magistral", "mistral"),
    ("codestral", "mistral"),
    ("ministral", "mistral"),
    ("devstral", "mistral"),
    ("open-mistral", "mistral"),
)
_OPENAI_REASONING = re.compile(r"o\d")


def provider_for_model(model: str) -> str:
    """Infer the provider from a model id; unknown ids default to Anthropic."""
    if _OPENAI_REASONING.match(model):
        return "openai"
    for prefix, provider_id in _PREFIXES:
        if model.startswith(prefix):
            return provider_id
    return "anthropic"
