"""Shared fakes for knowledge tests: a keyword embedder and an inline indexer."""

from fastapi import Depends

from app import deps
from app.config import get_settings
from app.db import SessionLocal
from app.models import EMBEDDING_DIMENSIONS, User
from app.services.knowledge_indexer import index_document
from app.tenancy import tenant_sessions

KEYWORDS = ("alpha", "beta", "gamma")


class FakeEmbedder:
    """One dimension per keyword, so ranking is predictable and never a zero vector."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def embed(self, texts):
        self.calls.append(list(texts))
        vectors = []
        for text in texts:
            vector = [0.0] * EMBEDDING_DIMENSIONS
            lowered = text.lower()
            for index, word in enumerate(KEYWORDS):
                vector[index] = float(lowered.count(word))
            vector[-1] = 0.01
            vectors.append(vector)
        return vectors


def install_knowledge(app, *, embedder=None, hosts: str = ""):
    """Enable knowledge with a fake embedder and run indexing inline."""
    embedder = embedder or FakeEmbedder()
    base = get_settings()
    app.dependency_overrides[deps.get_embedder] = lambda: embedder
    app.dependency_overrides[deps.get_run_embedder] = lambda: embedder

    def enqueue_factory(user: User = Depends(deps.get_current_user)):
        sessions = tenant_sessions(SessionLocal, user.tenant_id)
        return lambda doc_id: index_document(sessions, embedder, doc_id)

    app.dependency_overrides[deps.get_knowledge_enqueue] = enqueue_factory
    if hosts:
        app.dependency_overrides[get_settings] = lambda: base.model_copy(
            update={"tool_http_allowed_hosts": hosts}
        )
    return embedder


def reset_knowledge(app) -> None:
    for dependency in (
        deps.get_embedder,
        deps.get_run_embedder,
        deps.get_knowledge_enqueue,
        get_settings,
    ):
        app.dependency_overrides.pop(dependency, None)


def create_knowledge_tool(client, name: str = "docs"):
    response = client.post(
        "/api/tools",
        json={"kind": "knowledge", "name": name, "description": "Search the product docs."},
    )
    assert response.status_code == 201, response.text
    return response.json()["tool"]
