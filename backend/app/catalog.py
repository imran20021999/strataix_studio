"""Chat-model filtering and the discovery cache.

Framework-free: the provider call is injected, so this module never imports an SDK.
"""

import hashlib
import logging
import re
import threading
import time
from collections.abc import Callable, Iterable

from .providers import ProviderModel, ProviderSpec

logger = logging.getLogger(__name__)

FetchModels = Callable[[ProviderSpec, str], list[ProviderModel]]

DEFAULT_TTL_SECONDS = 3600.0
MAX_CACHE_ENTRIES = 256
FAILURE_TTL_SECONDS = 60.0

_INCLUDE: dict[str, tuple[re.Pattern[str], ...]] = {
    "anthropic": (re.compile(r"claude-"),),
    "deepseek": (re.compile(r"deepseek-"),),
    "openai": (re.compile(r"gpt-"), re.compile(r"o\d"), re.compile(r"chatgpt-")),
    "google": (re.compile(r"gemini-"),),
    "mistral": (
        re.compile(r"(open-)?mistral-"),
        re.compile(r"(magistral|codestral|ministral|devstral)-"),
    ),
}

_EXCLUDE: dict[str, tuple[str, ...]] = {
    "openai": (
        "audio",
        "realtime",
        "tts",
        "transcribe",
        "image",
        "embedding",
        "search",
        "dall-e",
        "whisper",
        "moderation",
        "sora",
    ),
    "google": ("embedding", "image", "tts", "live", "audio", "imagen", "veo", "aqa"),
    "mistral": ("embed", "ocr", "moderation", "voxtral"),
}


def fallback_models(spec: ProviderSpec) -> list[ProviderModel]:
    """The static hint list, used only when discovery is unavailable."""
    return [ProviderModel(model_id, model_id) for model_id in spec.fallback_models]


def chat_models(provider_id: str, models: Iterable[ProviderModel]) -> list[ProviderModel]:
    """Keep chat-capable models, drop provider prefixes and duplicates, sort by id."""
    includes = _INCLUDE.get(provider_id, ())
    excludes = _EXCLUDE.get(provider_id, ())
    kept: dict[str, ProviderModel] = {}
    for model in models:
        model_id = model.id.removeprefix("models/")
        if not any(pattern.match(model_id) for pattern in includes):
            continue
        if any(term in model_id for term in excludes):
            continue
        kept.setdefault(model_id, ProviderModel(model_id, model.label))
    return [kept[model_id] for model_id in sorted(kept)]


def key_digest(api_key: str) -> str:
    """A stand-in for a key in cache keys, so caches never index by the key itself."""
    return hashlib.sha256(api_key.encode()).hexdigest()


class ModelCatalog:
    """Caches each provider's chat models; falls back to the static list on failure."""

    def __init__(
        self,
        fetch: FetchModels,
        *,
        ttl_seconds: float = DEFAULT_TTL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._fetch = fetch
        self._ttl = ttl_seconds
        self._clock = clock
        # Keyed by provider and key, so one workspace never sees another's model list.
        self._entries: dict[tuple[str, str], tuple[float, list[ProviderModel]]] = {}
        self._lock = threading.Lock()

    def models_for(self, spec: ProviderSpec, api_key: str) -> list[ProviderModel]:
        """Return live chat models for a configured provider, using the cache when fresh."""
        now = self._clock()
        cache_key = (spec.id, key_digest(api_key))
        with self._lock:
            entry = self._entries.get(cache_key)
            if entry is not None and entry[0] > now:
                return entry[1]

        try:
            models = chat_models(spec.id, self._fetch(spec, api_key))
        except Exception:
            logger.warning("Model discovery failed for provider %s", spec.id)
            models = []
        if models:
            self._store(cache_key, now + self._ttl, models)
            return models

        logger.warning("Model discovery returned no chat models for provider %s", spec.id)
        fallback = fallback_models(spec)
        self._store(cache_key, now + FAILURE_TTL_SECONDS, fallback)
        return fallback

    def _store(
        self, cache_key: tuple[str, str], expires_at: float, models: list[ProviderModel]
    ) -> None:
        with self._lock:
            self._entries.pop(cache_key, None)
            self._entries[cache_key] = (expires_at, models)
            while len(self._entries) > MAX_CACHE_ENTRIES:
                del self._entries[next(iter(self._entries))]
