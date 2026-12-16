"""Provider status and model discovery. Every provider call is a fake."""

from helpers import add_key, signup_client

from app import deps
from app.catalog import ModelCatalog, chat_models
from app.providers import PROVIDER_BY_ID, ProviderModel, ProviderSpec


class FakeFetch:
    """Records discovery calls and returns scripted models per provider."""

    def __init__(self, models: dict[str, list[ProviderModel]] | None = None, error=None):
        self.models = models or {}
        self.error = error
        self.calls: list[str] = []

    def __call__(self, spec: ProviderSpec, api_key: str) -> list[ProviderModel]:
        self.calls.append(spec.id)
        if self.error is not None:
            raise self.error
        return self.models.get(spec.id, [])


def install(app, fetch: FakeFetch):
    catalog = ModelCatalog(fetch)
    app.dependency_overrides[deps.get_model_catalog] = lambda: catalog
    return catalog


def teardown(app):
    app.dependency_overrides.pop(deps.get_model_catalog, None)


def test_requires_authentication(app):
    from fastapi.testclient import TestClient

    with TestClient(app) as anonymous:
        response = anonymous.get("/api/providers")
    assert response.status_code == 401


def test_lists_five_providers_with_fallbacks_when_unconfigured(app):
    install(app, FakeFetch())
    client = signup_client(app, "providers-none@example.com")
    try:
        providers = client.get("/api/providers").json()["providers"]
    finally:
        teardown(app)

    assert [p["id"] for p in providers] == ["anthropic", "deepseek", "openai", "google", "mistral"]
    assert all(p["configured"] is False for p in providers)
    deepseek = next(p for p in providers if p["id"] == "deepseek")
    assert [m["id"] for m in deepseek["models"]] == ["deepseek-flash", "deepseek-v4-pro"]
    assert deepseek["defaultModel"] == "deepseek-flash"
    assert deepseek["hostedTools"] == []
    anthropic = next(p for p in providers if p["id"] == "anthropic")
    assert anthropic["hostedTools"] == ["code_interpreter", "web_search"]


def test_configured_flag_follows_saved_keys(app):
    install(app, FakeFetch())
    client = signup_client(app, "providers-flag@example.com")
    add_key(client, "deepseek", "sk-ds")
    try:
        providers = {p["id"]: p for p in client.get("/api/providers").json()["providers"]}
    finally:
        teardown(app)

    assert providers["deepseek"]["configured"] is True
    assert providers["openai"]["configured"] is False


def test_discovered_models_are_used_for_configured_provider(app):
    fetch = FakeFetch(
        {
            "deepseek": [
                ProviderModel("deepseek-flash", "deepseek-flash"),
                ProviderModel("deepseek-v4-pro", "deepseek-v4-pro"),
                ProviderModel("deepseek-embed-x", "deepseek-embed-x"),
            ]
        }
    )
    install(app, fetch)
    client = signup_client(app, "providers-disc@example.com")
    add_key(client, "deepseek", "sk-ds")
    try:
        providers = {p["id"]: p for p in client.get("/api/providers").json()["providers"]}
    finally:
        teardown(app)

    assert fetch.calls == ["deepseek"]
    assert [m["id"] for m in providers["deepseek"]["models"]] == [
        "deepseek-embed-x",
        "deepseek-flash",
        "deepseek-v4-pro",
    ]
    assert providers["openai"]["models"] == [
        {"id": "gpt-5.4", "label": "gpt-5.4"},
        {"id": "gpt-5.4-mini", "label": "gpt-5.4-mini"},
        {"id": "gpt-4o", "label": "gpt-4o"},
    ]


def test_discovery_failure_falls_back_to_static_list(app):
    install(app, FakeFetch(error=RuntimeError("network down")))
    client = signup_client(app, "providers-fail@example.com")
    add_key(client, "mistral", "sk-mi")
    try:
        providers = {p["id"]: p for p in client.get("/api/providers").json()["providers"]}
    finally:
        teardown(app)

    assert providers["mistral"]["configured"] is True
    assert [m["id"] for m in providers["mistral"]["models"]] == [
        "mistral-large-latest",
        "mistral-medium-latest",
        "mistral-small-latest",
    ]


def test_cache_avoids_a_second_provider_call(app):
    fetch = FakeFetch({"openai": [ProviderModel("gpt-5.4", "gpt-5.4")]})
    install(app, fetch)
    client = signup_client(app, "providers-cache@example.com")
    add_key(client, "openai", "sk-oa")
    try:
        client.get("/api/providers")
        client.get("/api/providers")
    finally:
        teardown(app)

    assert fetch.calls.count("openai") == 1


def test_cache_entries_expire_after_ttl():
    spec = PROVIDER_BY_ID["openai"]
    now = [0.0]
    fetch = FakeFetch({"openai": [ProviderModel("gpt-5.4", "gpt-5.4")]})
    catalog = ModelCatalog(fetch, ttl_seconds=100.0, clock=lambda: now[0])

    catalog.models_for(spec, "sk")
    now[0] = 50.0
    catalog.models_for(spec, "sk")
    now[0] = 150.0
    catalog.models_for(spec, "sk")

    assert fetch.calls == ["openai", "openai"]


def test_chat_filters_drop_non_chat_ids():
    openai_ids = [
        ProviderModel("gpt-5.4", "a"),
        ProviderModel("o3-mini", "b"),
        ProviderModel("gpt-4o-audio-preview", "c"),
        ProviderModel("gpt-image-2", "d"),
        ProviderModel("text-embedding-3", "e"),
        ProviderModel("whisper-1", "f"),
    ]
    assert [m.id for m in chat_models("openai", openai_ids)] == ["gpt-5.4", "o3-mini"]

    gemini_ids = [
        ProviderModel("models/gemini-2.5-pro", "a"),
        ProviderModel("gemini-embedding-001", "b"),
        ProviderModel("imagen-4", "c"),
        ProviderModel("gemini-2.5-flash-image", "d"),
    ]
    assert [m.id for m in chat_models("google", gemini_ids)] == ["gemini-2.5-pro"]

    mistral_ids = [
        ProviderModel("mistral-large-latest", "a"),
        ProviderModel("mistral-embed", "b"),
        ProviderModel("codestral-latest", "c"),
        ProviderModel("voxtral-mini", "d"),
    ]
    assert [m.id for m in chat_models("mistral", mistral_ids)] == [
        "codestral-latest",
        "mistral-large-latest",
    ]


def test_model_lists_are_not_shared_between_keys():
    spec = PROVIDER_BY_ID["openai"]
    fetch = FakeFetch({"openai": [ProviderModel("gpt-5.4", "gpt-5.4")]})
    catalog = ModelCatalog(fetch)

    catalog.models_for(spec, "sk-first-workspace")
    catalog.models_for(spec, "sk-second-workspace")

    assert fetch.calls == ["openai", "openai"]
