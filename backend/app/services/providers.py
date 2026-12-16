"""Provider status: which providers have keys and which chat models they offer."""

from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from ..catalog import ModelCatalog, fallback_models
from ..providers import PROVIDERS, ProviderModel, ProviderSpec

MAX_DISCOVERY_WORKERS = 5


@dataclass(frozen=True)
class ProviderStatus:
    id: str
    label: str
    configured: bool
    models: list[ProviderModel]
    default_model: str
    hosted_tools: frozenset[str] = frozenset()


def list_providers(keys: Mapping[str, str], catalog: ModelCatalog) -> list[ProviderStatus]:
    """Every provider in table order. Those the workspace has a key for are discovered."""
    configured = [spec for spec in PROVIDERS if keys.get(spec.id)]
    discovered = _discover(configured, {spec.id: keys[spec.id] for spec in configured}, catalog)

    statuses: list[ProviderStatus] = []
    for spec in PROVIDERS:
        is_configured = bool(keys.get(spec.id))
        models = discovered[spec.id] if is_configured else fallback_models(spec)
        statuses.append(
            ProviderStatus(
                id=spec.id,
                label=spec.label,
                configured=is_configured,
                models=models,
                default_model=spec.default_model,
                hosted_tools=spec.hosted_tools,
            )
        )
    return statuses


def _discover(
    specs: list[ProviderSpec], keys: dict[str, str], catalog: ModelCatalog
) -> dict[str, list[ProviderModel]]:
    if not specs:
        return {}
    with ThreadPoolExecutor(max_workers=min(MAX_DISCOVERY_WORKERS, len(specs))) as pool:
        results = pool.map(lambda spec: catalog.models_for(spec, keys[spec.id]), specs)
        return {spec.id: models for spec, models in zip(specs, results, strict=True)}
