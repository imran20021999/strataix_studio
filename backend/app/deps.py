"""Request dependencies."""

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from uuid import UUID

import redis
from fastapi import Depends, Request
from sqlalchemy.orm import Session

from .catalog import ModelCatalog, key_digest
from .config import Settings, get_settings
from .db import SessionLocal, get_db
from .errors import ApiError
from .llm import Embedder, ModelGateway, OpenAIEmbedder, build_gateway, list_provider_models
from .models import User
from .providers import PROVIDER_BY_ID
from .queue import RunQueue
from .repositories import sessions as sessions_repo
from .security import COOKIE_NAME, hash_token
from .services import connections as connections_service
from .services import live_runs
from .services.knowledge_indexer import index_document
from .services.permissions import Action, can
from .services.tool_runtime import build_run_tools
from .tenancy import bind_tenant, tenant_sessions
from .tools import McpClient, RemoteMcpClient, ToolSet

# Gateways hold connection pools; reuse one per (provider, key). Routes run in a threadpool.
MAX_CLIENTS = 256
_gateways: dict[tuple[str, str], ModelGateway] = {}
_embedders: dict[str, Embedder] = {}
_gateway_lock = threading.Lock()
_catalog = ModelCatalog(list_provider_models)


def resolve_user(db: Session, request: Request) -> User:
    """Resolve the session cookie to a user, or raise 401."""
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise ApiError(401, "UNAUTHENTICATED", "Sign in to continue.")

    user = sessions_repo.find_user(db, hash_token(token))
    if user is None:
        raise ApiError(401, "UNAUTHENTICATED", "Sign in to continue.")
    bind_tenant(db, user.tenant_id)
    return user


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """FastAPI dependency wrapper around `resolve_user`."""
    return resolve_user(db, request)


def _require(action: Action) -> Callable[[User], User]:
    def check(user: User = Depends(get_current_user)) -> User:
        if not can(user.role, action):
            raise ApiError(403, "FORBIDDEN", "Your role cannot do that.")
        return user

    check.required_action = action  # type: ignore[attr-defined]  # read by a route test
    return check


# Write routes depend on one of these instead of `get_current_user`.
require_builder = _require(Action.BUILD)
require_manager = _require(Action.MANAGE)


def get_live_target(
    agent_id: str,
    request: Request,
    db: Session = Depends(get_db, scope="function"),
) -> live_runs.LiveRunTarget:
    """Authenticate and load an agent for a streaming run.

    `scope="function"` closes the session before the response is streamed, so a long
    generation never holds a pooled database connection.
    """
    user = resolve_user(db, request)
    return live_runs.prepare_live_run(db, user, agent_id)


def get_gateway(target: live_runs.LiveRunTarget = Depends(get_live_target)) -> ModelGateway:
    """Return the gateway for the agent's provider, or 503 when the workspace has no key."""
    spec = PROVIDER_BY_ID[target.provider]
    api_key = target.provider_keys.get(spec.id)
    if not api_key:
        raise ApiError(
            503,
            "LIVE_RUN_DISABLED",
            f"Live runs for {spec.label} need its API key in Connections.",
        )
    return _cached_gateway(spec.id, api_key)


_indexer = ThreadPoolExecutor(max_workers=2, thread_name_prefix="knowledge-indexer")


def get_embedder(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> Embedder | None:
    """The workspace's embedder for knowledge tools, or None without an OpenAI key."""
    return _cached_embedder(connections_service.provider_keys(db, user).get("openai"))


def get_run_embedder(
    target: live_runs.LiveRunTarget = Depends(get_live_target),
) -> Embedder | None:
    """The same, for searches during a live run."""
    return _cached_embedder(target.provider_keys.get("openai"))


def get_mcp_client(settings: Settings = Depends(get_settings)) -> McpClient:
    """Reaches MCP servers on the allowlist. Tests override this with a fake."""
    return RemoteMcpClient(settings.http_allowed_hosts)


@lru_cache
def _run_queue(redis_url: str) -> RunQueue:
    client = redis.Redis.from_url(redis_url, socket_timeout=3, socket_connect_timeout=3)
    return RunQueue(client)


def get_run_queue(settings: Settings = Depends(get_settings)) -> RunQueue:
    return _run_queue(settings.redis_url)


def get_tool_set(
    target: live_runs.LiveRunTarget = Depends(get_live_target),
    settings: Settings = Depends(get_settings),
    embedder: Embedder | None = Depends(get_run_embedder),
    mcp_client: McpClient = Depends(get_mcp_client),
) -> ToolSet:
    """The server-side tools this agent may use in this run."""

    def gateway_for(provider_id: str) -> ModelGateway | None:
        api_key = target.provider_keys.get(provider_id)
        return _cached_gateway(provider_id, api_key) if api_key else None

    return build_run_tools(target, settings, embedder, SessionLocal, gateway_for, mcp_client)


def get_knowledge_enqueue(
    embedder: Embedder | None = Depends(get_embedder),
    user: User = Depends(get_current_user),
) -> Callable[[UUID], None]:
    """Queue a document for background indexing. Tests override this to index inline."""

    def enqueue(doc_id: UUID) -> None:
        if embedder is not None:
            sessions = tenant_sessions(SessionLocal, user.tenant_id)
            _indexer.submit(index_document, sessions, embedder, doc_id)

    return enqueue


def _cached_gateway(provider_id: str, api_key: str) -> ModelGateway:
    cache_key = (provider_id, key_digest(api_key))
    with _gateway_lock:
        gateway = _gateways.get(cache_key)
        if gateway is None:
            gateway = build_gateway(PROVIDER_BY_ID[provider_id], api_key)
            _remember(_gateways, cache_key, gateway)
        return gateway


def _cached_embedder(api_key: str | None) -> Embedder | None:
    if not api_key:
        return None
    cache_key = key_digest(api_key)
    with _gateway_lock:
        embedder = _embedders.get(cache_key)
        if embedder is None:
            embedder = OpenAIEmbedder(api_key)
            _remember(_embedders, cache_key, embedder)
        return embedder


def _remember[K, V](cache: dict[K, V], key: K, value: V) -> None:
    """Add to a client cache, dropping the oldest once replaced keys pile up."""
    cache[key] = value
    while len(cache) > MAX_CLIENTS:
        del cache[next(iter(cache))]


def get_model_catalog() -> ModelCatalog:
    """Process-wide model catalog shared by every request."""
    return _catalog
