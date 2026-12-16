"""Builds a worker with the real model, tool and MCP clients."""

import threading

from ..config import get_settings
from ..db import SessionLocal
from ..engine.chat_models import build_chat_model
from ..engine.mcp_adapter import AdapterMcpClient
from ..llm import ModelGateway, OpenAIEmbedder, build_gateway
from ..providers import PROVIDER_BY_ID
from ..services.flow_steps import FlowDeps
from ..services.run_control import RunLimits
from ..services.run_events import Notify
from ..services.run_execution import Worker
from ..services.sub_agent import GatewayFor


def _gateways(keys: dict[str, str]) -> GatewayFor:
    def gateway_for(provider_id: str) -> ModelGateway | None:
        key = keys.get(provider_id)
        return build_gateway(PROVIDER_BY_ID[provider_id], key) if key else None

    return gateway_for


def default_deps() -> FlowDeps:
    settings = get_settings()
    return FlowDeps(
        settings=settings,
        chat_model=build_chat_model,
        mcp_client=AdapterMcpClient(settings.http_allowed_hosts),
        gateway_for=_gateways,
        embedder_for=lambda key: OpenAIEmbedder(key) if key else None,
    )


def build_worker(deps: FlowDeps, owner: str, stop: threading.Event, notify: Notify) -> Worker:
    settings = get_settings()
    return Worker(
        session_factory=SessionLocal,
        deps=deps,
        database_url=settings.database_url,
        owner=owner,
        limits=RunLimits(
            max_steps=settings.run_max_steps,
            timeout_seconds=settings.run_timeout_seconds,
            max_tokens=settings.run_max_tokens,
        ),
        stop=stop,
        notify=notify,
    )
