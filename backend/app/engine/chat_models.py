"""LangChain chat models for flow steps. The only module that imports the provider packages.

Keys and endpoints are always passed explicitly, so environment variables cannot redirect a
workspace's key to another host. No sampling settings are sent (current models reject them).
"""

from typing import Any

from langchain_anthropic import ChatAnthropic
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from ..providers import ProviderSpec

ANTHROPIC_URL = "https://api.anthropic.com"
OPENAI_URL = "https://api.openai.com/v1"
# A run has 300 seconds in all, so one call may not take longer.
TIMEOUT_SECONDS = 300.0
MAX_RETRIES = 1


def build_chat_model(
    spec: ProviderSpec, api_key: str, model: str, max_tokens: int
) -> BaseChatModel:
    params: dict[str, Any] = {
        "model": model,
        "api_key": SecretStr(api_key),
        "max_retries": MAX_RETRIES,
        "timeout": TIMEOUT_SECONDS,
    }
    if spec.transport == "anthropic":
        return ChatAnthropic(base_url=ANTHROPIC_URL, max_tokens_to_sample=max_tokens, **params)
    # LangChain renames `max_tokens`, which the other OpenAI-compatible services do not accept.
    if spec.max_tokens_field == "max_completion_tokens":
        params["max_tokens"] = max_tokens
    else:
        params["extra_body"] = {spec.max_tokens_field: max_tokens}
    return ChatOpenAI(base_url=spec.base_url or OPENAI_URL, use_responses_api=False, **params)
