"""Row-level security: one tenant can never read or write another tenant's rows."""

from uuid import uuid4

import pytest
from db_owner import owner_engine
from helpers import signup_client
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db import SessionLocal, engine
from app.tenancy import bind_tenant

TABLES = (
    "tenants",
    "users",
    "sessions",
    "connections",
    "agents",
    "custom_tools",
    "knowledge_documents",
    "knowledge_chunks",
    "workflows",
    "workflow_runs",
    "flow_versions",
    "runs",
    "tool_calls",
    "run_events",
    "invites",
    "checkpoints",
    "checkpoint_blobs",
    "checkpoint_writes",
)
VECTOR = "[" + ",".join(["1"] * 1536) + "]"


def _column(table: str) -> str:
    return "id" if table == "tenants" else "tenant_id"


def _seed_tenant() -> dict[str, str]:
    """One row in every table, written by the owner."""
    ids = {
        name: str(uuid4())
        for name in ("tenant", "user", "agent", "tool", "document", "workflow", "version", "run")
    }
    ids |= {"email": f"{ids['user']}@example.com", "token": ids["user"]}
    statements = [
        "insert into tenants (id, name) values (:tenant, 't')",
        "insert into users (id, tenant_id, email, password_hash) "
        "values (:user, :tenant, :email, 'x')",
        "insert into sessions (id, tenant_id, user_id, token_hash, expires_at) "
        "values (gen_random_uuid(), :tenant, :user, :token, now() + interval '1 day')",
        "insert into agents (id, tenant_id, user_id, name, model, temperature, max_tokens) "
        "values (:agent, :tenant, :user, 'a', 'm', 0, 100)",
        "insert into custom_tools (id, tenant_id, user_id, name, url_template) "
        "values (:tool, :tenant, :user, 'tool', '')",
        "insert into connections (id, tenant_id, kind, name, secret_encrypted) "
        "values (gen_random_uuid(), :tenant, 'mcp', 'c', ''::bytea)",
        "insert into knowledge_documents (id, tenant_id, tool_id, user_id, source, name, original) "
        "values (:document, :tenant, :tool, :user, 'file', 'd', ''::bytea)",
        "insert into knowledge_chunks "
        "(id, tenant_id, document_id, tool_id, position, content, embedding) "
        "values (gen_random_uuid(), :tenant, :document, :tool, 0, 'c', cast(:vector as vector))",
        "insert into workflows (id, tenant_id, user_id, name) "
        "values (:workflow, :tenant, :user, 'w')",
        "insert into workflow_runs "
        "(id, tenant_id, workflow_id, user_id, status, events, started_at, finished_at) "
        "values (gen_random_uuid(), :tenant, :workflow, :user, "
        "'completed', '[]'::jsonb, now(), now())",
        "insert into flow_versions (id, tenant_id, workflow_id, version, spec_json) "
        "values (:version, :tenant, :workflow, 1, '{}'::jsonb)",
        "insert into runs (id, tenant_id, user_id, flow_version_id, input) "
        "values (:run, :tenant, :user, :version, 'i')",
        "insert into tool_calls (tenant_id, run_id, node_id, call_id, tool_name) "
        "values (:tenant, :run, 'n', 'c', 't')",
        "insert into run_events (tenant_id, run_id, seq, type, payload) "
        "values (:tenant, :run, 1, 't', '{}'::jsonb)",
        "insert into invites (id, tenant_id, email, role, token_hash, expires_at) "
        "values (gen_random_uuid(), :tenant, :email, 'member', :token, now() + interval '1 day')",
        "insert into checkpoints (tenant_id, thread_id, checkpoint_id, checkpoint) "
        "values (:tenant, :run, '1', '{}'::jsonb)",
        "insert into checkpoint_blobs (tenant_id, thread_id, channel, version, type) "
        "values (:tenant, :run, 'c', '1', 'empty')",
        "insert into checkpoint_writes "
        "(tenant_id, thread_id, checkpoint_id, task_id, idx, channel, blob) "
        "values (:tenant, :run, '1', 't', 0, 'c', ''::bytea)",
    ]
    with owner_engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement), {**ids, "vector": VECTOR})
    return ids


def test_the_application_role_cannot_bypass_row_level_security():
    with engine.connect() as connection:
        role = connection.execute(
            text(
                "select current_user, rolsuper, rolbypassrls from pg_roles "
                "where rolname = current_user"
            )
        ).one()
        owned = connection.scalar(
            text("select count(*) from pg_tables where tableowner = current_user")
        )

    assert role == ("rand_app_app", False, False)
    assert owned == 0


def test_every_table_with_a_tenant_column_has_row_level_security():
    with owner_engine.connect() as connection:
        unprotected = connection.scalars(
            text(
                "select c.table_name from information_schema.columns c "
                "join pg_class p on p.oid = c.table_name::regclass "
                "where c.table_schema = 'public' and c.column_name = 'tenant_id' "
                "and not p.relrowsecurity"
            )
        ).all()

    assert unprotected == []


@pytest.mark.parametrize("table", TABLES)
def test_a_tenant_sees_and_changes_only_its_own_rows(table):
    mine, theirs = _seed_tenant(), _seed_tenant()
    column = _column(table)

    with SessionLocal() as db:
        bind_tenant(db, mine["tenant"])
        visible = db.scalars(text(f"select {column}::text from {table}")).all()
        updated = db.execute(
            text(f"update {table} set {column} = {column} where {column} = :other"),
            {"other": theirs["tenant"]},
        )
        deleted = db.execute(
            text(f"delete from {table} where {column} = :other"), {"other": theirs["tenant"]}
        )
        assert visible == [mine["tenant"]]
        assert updated.rowcount == 0
        assert deleted.rowcount == 0
        db.rollback()


@pytest.mark.parametrize("table", TABLES)
def test_without_a_tenant_no_rows_are_visible(table):
    _seed_tenant()

    with SessionLocal() as db:
        assert db.scalar(text(f"select count(*) from {table}")) == 0


def test_a_tenant_cannot_insert_rows_for_another_tenant():
    mine, theirs = _seed_tenant(), _seed_tenant()

    with SessionLocal() as db:
        bind_tenant(db, mine["tenant"])
        with pytest.raises(DBAPIError, match="row-level security"):
            db.execute(
                text(
                    "insert into workflows (id, tenant_id, user_id, name) "
                    "values (gen_random_uuid(), :tenant, :user, 'w')"
                ),
                theirs,
            )


def test_a_pooled_connection_keeps_no_tenant():
    mine = _seed_tenant()

    with engine.connect() as connection:
        with SessionLocal(bind=connection) as db:
            bind_tenant(db, mine["tenant"])
            assert db.scalar(text("select count(*) from agents")) == 1
            db.commit()
        assert connection.scalar(text("select count(*) from agents")) == 0


def test_the_tenant_survives_a_commit_within_one_session():
    mine = _seed_tenant()

    with SessionLocal() as db:
        bind_tenant(db, mine["tenant"])
        db.commit()
        assert db.scalar(text("select count(*) from agents")) == 1


def test_each_signup_gets_its_own_workspace(app):
    ada = signup_client(app, "ada@example.com")
    bob = signup_client(app, "bob@example.com")
    created = ada.post("/api/workflows", json={"name": "Ada's flow"})
    assert created.status_code == 201, created.text
    workflow_id = created.json()["workflow"]["id"]

    assert bob.get(f"/api/workflows/{workflow_id}").status_code == 404
    assert bob.get("/api/workflows").json()["workflows"] == []
    with owner_engine.connect() as connection:
        assert connection.scalar(text("select count(*) from tenants")) == 2
