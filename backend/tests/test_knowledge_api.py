"""Knowledge tools: documents are uploaded, indexed, listed, re-indexed and deleted."""

import io

import httpx
import pytest
from db_owner import OwnerSession, owner_engine
from helpers import signup_client
from knowledge_helpers import (
    FakeEmbedder,
    create_knowledge_tool,
    install_knowledge,
    reset_knowledge,
)
from sqlalchemy import text

from app.db import SessionLocal
from app.models import KnowledgeDocument
from app.services.knowledge import recover_interrupted
from app.tools import http_request


@pytest.fixture(autouse=True)
def reset(app):
    yield
    reset_knowledge(app)


def upload(client, tool_id, name="notes.txt", data=b"alpha alpha text"):
    return client.post(
        f"/api/tools/{tool_id}/documents", files={"file": (name, io.BytesIO(data), "text/plain")}
    )


def chunk_total() -> int:
    with owner_engine.begin() as connection:
        return connection.execute(text("select count(*) from knowledge_chunks")).scalar_one()


def test_knowledge_tool_has_a_kind_and_needs_no_url(app):
    client = signup_client(app, "k-kind@example.com")
    tool = create_knowledge_tool(client)
    assert tool["kind"] == "knowledge"
    assert tool["urlTemplate"] == ""

    changed = client.patch(f"/api/tools/{tool['id']}", json={"version": 1, "kind": "http"})
    assert changed.status_code == 400
    assert "kind" in changed.json()["error"]["fields"]


def test_upload_is_indexed_and_listed(app):
    embedder = install_knowledge(app)
    client = signup_client(app, "k-upload@example.com")
    tool = create_knowledge_tool(client)

    response = upload(client, tool["id"])
    assert response.status_code == 202, response.text

    documents = client.get(f"/api/tools/{tool['id']}/documents").json()["documents"]
    assert len(documents) == 1
    assert documents[0]["name"] == "notes.txt"
    assert documents[0]["status"] == "ready"
    assert documents[0]["chunkCount"] == 1
    assert embedder.calls and chunk_total() == 1


def test_bad_files_are_rejected_or_fail_with_a_reason(app):
    install_knowledge(app)
    client = signup_client(app, "k-bad@example.com")
    tool = create_knowledge_tool(client)

    assert upload(client, tool["id"], name="malware.exe").status_code == 400
    assert upload(client, tool["id"], data=b"").status_code == 400

    upload(client, tool["id"], name="blank.txt", data=b"   \n  ")
    document = client.get(f"/api/tools/{tool['id']}/documents").json()["documents"][0]
    assert document["status"] == "failed"
    assert document["error"]


def test_uploads_need_an_openai_key(app):
    client = signup_client(app, "k-nokey@example.com")
    tool = create_knowledge_tool(client)

    response = upload(client, tool["id"])
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "KNOWLEDGE_DISABLED"
    assert "Connections" in response.json()["error"]["message"]


def test_http_tools_refuse_documents(app):
    install_knowledge(app)
    client = signup_client(app, "k-http@example.com")
    tool = client.post(
        "/api/tools",
        json={"name": "plain", "description": "d", "urlTemplate": "https://api.example.com/x"},
    ).json()["tool"]

    assert upload(client, tool["id"]).status_code == 400
    assert client.get(f"/api/tools/{tool['id']}/documents").status_code == 400


def test_other_users_cannot_see_or_change_documents(app):
    install_knowledge(app)
    owner = signup_client(app, "k-owner@example.com")
    tool = create_knowledge_tool(owner)
    doc_id = upload(owner, tool["id"]).json()["document"]["id"]

    other = signup_client(app, "k-other@example.com")
    assert other.get(f"/api/tools/{tool['id']}/documents").status_code == 404
    assert upload(other, tool["id"]).status_code == 404
    assert other.delete(f"/api/tools/{tool['id']}/documents/{doc_id}").status_code == 404
    assert other.post(f"/api/tools/{tool['id']}/documents/{doc_id}/reindex").status_code == 404


def test_delete_removes_chunks_and_deleting_the_tool_cascades(app):
    install_knowledge(app)
    client = signup_client(app, "k-delete@example.com")
    tool = create_knowledge_tool(client)
    doc_id = upload(client, tool["id"]).json()["document"]["id"]
    assert chunk_total() == 1

    assert client.delete(f"/api/tools/{tool['id']}/documents/{doc_id}").status_code == 204
    assert chunk_total() == 0

    upload(client, tool["id"])
    assert chunk_total() == 1
    assert client.delete(f"/api/tools/{tool['id']}").status_code == 204
    assert chunk_total() == 0


def test_reindex_rebuilds_from_the_stored_original(app):
    install_knowledge(app)
    client = signup_client(app, "k-reindex@example.com")
    tool = create_knowledge_tool(client)
    doc_id = upload(client, tool["id"]).json()["document"]["id"]

    response = client.post(f"/api/tools/{tool['id']}/documents/{doc_id}/reindex")
    assert response.status_code == 202
    document = client.get(f"/api/tools/{tool['id']}/documents").json()["documents"][0]
    assert document["status"] == "ready"
    assert chunk_total() == 1


def test_url_source_uses_the_allowlist(app, monkeypatch):
    install_knowledge(app, hosts="docs.example.com")
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, content=b"<html><p>beta page</p></html>")

    monkeypatch.setattr(
        http_request,
        "_client",
        lambda: httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False),
    )
    client = signup_client(app, "k-url@example.com")
    tool = create_knowledge_tool(client)
    path = f"/api/tools/{tool['id']}/documents/url"

    refused = client.post(path, json={"url": "https://evil.example.org/page"})
    assert refused.status_code == 400
    assert seen == []

    accepted = client.post(path, json={"url": "https://docs.example.com/page"})
    assert accepted.status_code == 202
    document = client.get(f"/api/tools/{tool['id']}/documents").json()["documents"][0]
    assert document["source"] == "url"
    assert document["status"] == "ready"


def test_restart_marks_pending_documents_failed(app):
    install_knowledge(app, embedder=FakeEmbedder())
    client = signup_client(app, "k-restart@example.com")
    tool = create_knowledge_tool(client)
    upload(client, tool["id"])
    with OwnerSession() as db:
        document = db.query(KnowledgeDocument).one()
        document.status = "pending"
        db.commit()
    with SessionLocal() as db:
        assert recover_interrupted(db) == 1

    document = client.get(f"/api/tools/{tool['id']}/documents").json()["documents"][0]
    assert document["status"] == "failed"
    assert "interrupted" in document["error"]
