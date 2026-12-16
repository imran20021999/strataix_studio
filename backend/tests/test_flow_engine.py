"""Provider models, the MCP adapter's limits and the checkpoint schema."""

import pytest
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.postgres import PostgresSaver
from mcp_helpers import ALLOWED, SERVER_URL, use_in_process_server

from app.engine.chat_models import build_chat_model
from app.engine.mcp_adapter import AdapterMcpClient
from app.providers import PROVIDERS
from app.tools import McpError, McpServer

# Migration 0009 runs the library's migrations once. A newer library adding more needs a new
# Alembic migration that runs them and gives any new table a tenant column and a policy.
CHECKPOINT_MIGRATIONS = 10

URLS = {
    "anthropic": "https://api.anthropic.com",
    "deepseek": "https://api.deepseek.com/v1",
    "openai": "https://api.openai.com/v1",
    "google": "https://generativelanguage.googleapis.com/v1beta/openai/",
    "mistral": "https://api.mistral.ai/v1",
}


def test_the_checkpoint_library_has_no_new_migrations():
    assert len(PostgresSaver.MIGRATIONS) == CHECKPOINT_MIGRATIONS


@pytest.mark.parametrize("spec", PROVIDERS, ids=lambda spec: spec.id)
def test_each_provider_gets_its_key_endpoint_and_token_limit(spec, monkeypatch):
    # Environment variables must not be able to send a workspace's key elsewhere.
    for name in ("ANTHROPIC_BASE_URL", "ANTHROPIC_API_URL", "OPENAI_BASE_URL", "OPENAI_API_BASE"):
        monkeypatch.setenv(name, "https://elsewhere.example.com")

    model = build_chat_model(spec, "sk-secret", spec.default_model, 77)

    client = model._client if spec.transport == "anthropic" else model.root_client
    assert str(client.base_url).rstrip("/") == URLS[spec.id].rstrip("/")
    assert client.api_key == "sk-secret"
    assert "sk-secret" not in repr(model)
    payload = model._get_request_payload([HumanMessage("hi")])
    sent = {**payload, **payload.get("extra_body", {})}
    assert sent[spec.max_tokens_field] == 77
    assert "temperature" not in sent


def test_the_mcp_adapter_lists_and_calls_tools(monkeypatch):
    use_in_process_server(monkeypatch)
    client = AdapterMcpClient(ALLOWED)
    server = McpServer(url=SERVER_URL, headers={"Authorization": "Bearer abc"})

    names = [info.name for info in client.list_tools(server)]
    total = client.call_tool(server, "add", {"a": 2, "b": 2})
    echoed = client.call_tool(server, "whoami", {})
    bad = client.call_tool(server, "add", {"a": "no", "b": 2})

    assert names == ["add", "whoami"]
    assert (total.content, total.is_error) == ("4", False)
    assert echoed.content == "Bearer abc"
    assert bad.is_error


def test_the_mcp_adapter_refuses_hosts_off_the_allowlist():
    client = AdapterMcpClient(frozenset())
    server = McpServer(url=SERVER_URL)

    with pytest.raises(McpError):
        client.list_tools(server)
    assert client.call_tool(server, "add", {}).is_error
