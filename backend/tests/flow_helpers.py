"""A scripted chat model and the pieces a flow run needs, for engine tests."""

from typing import Any
from uuid import UUID

from db_owner import owner_engine
from fastapi.testclient import TestClient
from helpers import add_key, create_workflow, signup_client
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from mcp_helpers import ALLOWED, SERVER_URL
from sqlalchemy import text

from app.config import get_settings
from app.db import SessionLocal
from app.engine.mcp_adapter import AdapterMcpClient
from app.models import Run, User
from app.repositories import users as users_repo
from app.services import flow_runs, flow_versions
from app.services.flow_steps import FlowDeps
from app.services.run_events import StoredEvent, read_batch
from app.services.run_execution import Worker, execute_run
from app.tenancy import bind_tenant

SECRET_HEADER = "Bearer flow-header-secret"


class ScriptedModel(BaseChatModel):
    """Returns the scripted replies in order; an exception in the script is raised instead."""

    script: list[Any] = []
    seen: list[list[BaseMessage]] = []
    offered: list[list[Any]] = []

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "ScriptedModel":
        self.offered.append(list(tools))
        return self

    def _generate(self, messages: Any, stop: Any = None, run_manager: Any = None, **kw: Any):
        self.seen.append(list(messages))
        reply = self.script.pop(0)
        if callable(reply):
            reply = reply()  # something happens while the model "thinks"
        if isinstance(reply, BaseException):
            raise reply
        return ChatResult(generations=[ChatGeneration(message=reply)])


def says(
    text: str, *, tool: tuple[str, dict[str, Any]] | None = None, **metadata: Any
) -> AIMessage:
    calls = [{"name": tool[0], "args": tool[1], "id": f"call-{text}{tool[0]}"}] if tool else []
    return AIMessage(
        content=text,
        tool_calls=calls,
        response_metadata=metadata,
        usage_metadata={"input_tokens": 10, "output_tokens": 3, "total_tokens": 13},
    )


class Workspace:
    """A signed-up user with a model key, an MCP connection and an empty flow."""

    def __init__(self, app, email: str = "flows@example.com") -> None:
        self.client: TestClient = signup_client(app, email)
        self.llm_id = add_key(self.client)["id"]
        response = self.client.post(
            "/api/connections",
            json={
                "kind": "mcp",
                "name": "calc",
                "url": SERVER_URL,
                "headers": {"Authorization": SECRET_HEADER},
            },
        )
        assert response.status_code == 201, response.text
        self.mcp_id = response.json()["connection"]["id"]
        self.flow_id = create_workflow(self.client)["id"]
        self.model = ScriptedModel()
        self.keys_used: list[str] = []
        with SessionLocal() as db:
            found = users_repo.get_by_email(db, email)
            assert found is not None
            self.tenant_id: UUID = found.tenant_id
            self.user_id: UUID = found.id

    def deps(self) -> FlowDeps:
        def chat_model(spec, key, model, max_tokens):
            self.keys_used.append(key)
            return self.model

        return FlowDeps(
            settings=get_settings(),
            chat_model=chat_model,
            mcp_client=AdapterMcpClient(ALLOWED),
            gateway_for=lambda keys: lambda provider: None,
            embedder_for=lambda key: None,
        )

    def session(self):
        db = SessionLocal()
        bind_tenant(db, self.tenant_id)
        return db

    def user(self, db) -> User:
        return db.get(User, self.user_id)

    def publish(self, document: dict[str, Any]):
        with self.session() as db:
            return flow_versions.publish_version(db, self.user(db), self.flow_id, document)

    def start(self, document: dict[str, Any], run_input: str = "2 and 3") -> UUID:
        version = self.publish(document)
        with self.session() as db:
            return flow_runs.create_run(db, self.user(db), version, run_input).id

    def worker(self, owner: str = "test-worker", **overrides: Any) -> Worker:
        return Worker(
            session_factory=SessionLocal,
            deps=self.deps(),
            database_url=get_settings().database_url,
            owner=owner,
            **overrides,
        )

    def execute(self, run_id: UUID, **overrides: Any) -> str:
        return execute_run(self.worker(**overrides), self.tenant_id, run_id).status

    def expire_lease(self, run_id: UUID) -> None:
        """What time does to the lease of a worker that died."""
        sql_as_owner("update runs set lease_expires_at = now() - interval '1 s'", run_id)

    def events(self, run_id: UUID) -> list[StoredEvent]:
        return read_batch(SessionLocal, self.tenant_id, run_id, 0).events

    def run(self, run_id: UUID) -> Run:
        with self.session() as db:
            return db.get(Run, run_id)


def sql_as_owner(statement: str, run_id: UUID) -> None:
    with owner_engine.begin() as connection:
        connection.execute(text(f"{statement} where id = :id"), {"id": run_id})


def flow(*middle: dict[str, Any], output: str) -> dict[str, Any]:
    """input → the middle nodes in order → output."""
    nodes = [
        {"id": "start", "type": "input", "config": {}},
        *middle,
        {"id": "end", "type": "output", "config": {"value": output}},
    ]
    return {
        "schema_version": 1,
        "nodes": nodes,
        "edges": [[a["id"], b["id"]] for a, b in zip(nodes, nodes[1:], strict=False)],
        "layout": {},
    }


def agent_node(node_id: str, **config: Any) -> dict[str, Any]:
    return {"id": node_id, "type": "agent", "config": config}


def add_node(node_id: str, connection_id: str, **arguments: Any) -> dict[str, Any]:
    config = {"connection_id": connection_id, "tool": "add", "arguments": arguments}
    return {"id": node_id, "type": "mcp_tool", "config": config}
