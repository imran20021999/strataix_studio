"""Encrypted connections: per-workspace model keys and MCP servers, and encrypted tool headers.

Existing MCP tools move their URL and headers into an `mcp` connection. Existing tool headers are
encrypted, which needs `MASTER_ENCRYPTION_KEY` when there are rows to convert.
"""

import json
from typing import Any
from uuid import uuid4

from sqlalchemy import text

from alembic import op
from app.crypto import SecretBox, master_box

revision = "0008_add_connections"
down_revision = "0007_add_tenants_rls"
branch_labels = None
depends_on = None

APP_ROLE = "rand_app_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def _create_table() -> None:
    op.execute(
        f"""
        CREATE TABLE connections (
            id uuid PRIMARY KEY,
            tenant_id uuid NOT NULL DEFAULT {CURRENT_TENANT}
                REFERENCES tenants(id) ON DELETE CASCADE,
            kind varchar(10) NOT NULL CHECK (kind IN ('llm', 'mcp')),
            name varchar(80) NOT NULL,
            provider varchar(20),
            url text NOT NULL DEFAULT '',
            secret_encrypted bytea NOT NULL,
            secret_hint varchar(8) NOT NULL DEFAULT '',
            header_names jsonb NOT NULL DEFAULT '[]'::jsonb,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE UNIQUE INDEX connections_name_key ON connections (tenant_id, kind, name)")
    op.execute(
        "CREATE UNIQUE INDEX connections_provider_key ON connections (tenant_id, provider) "
        "WHERE kind = 'llm'"
    )
    op.execute("ALTER TABLE connections ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON connections "
        f"USING (tenant_id = {CURRENT_TENANT}) WITH CHECK (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON connections TO {APP_ROLE}")


def _tool_rows(columns: str) -> list[Any]:
    return list(op.get_bind().execute(text(f"SELECT {columns} FROM custom_tools")).mappings())


def _move_to_connection(box: SecretBox, row: Any) -> None:
    connection_id = uuid4()
    headers = row["headers"] or {}
    sealed = box.seal(json.dumps(headers), tenant_id=row["tenant_id"], row_id=connection_id)
    op.get_bind().execute(
        text(
            "INSERT INTO connections "
            "(id, tenant_id, kind, name, url, secret_encrypted, header_names) "
            "VALUES (:id, :tenant, 'mcp', :name, :url, :secret, cast(:names AS jsonb))"
        ),
        {
            "id": connection_id,
            "tenant": row["tenant_id"],
            "name": row["name"],
            "url": (row["config"] or {}).get("url", ""),
            "secret": sealed,
            "names": json.dumps(sorted(headers)),
        },
    )
    op.get_bind().execute(
        text("UPDATE custom_tools SET config = cast(:config AS jsonb) WHERE id = :id"),
        {"config": json.dumps({"connectionId": str(connection_id)}), "id": row["id"]},
    )


def _encrypt_headers(box: SecretBox, row: Any) -> None:
    sealed = box.seal(json.dumps(row["headers"]), tenant_id=row["tenant_id"], row_id=row["id"])
    op.get_bind().execute(
        text(
            "UPDATE custom_tools SET headers_encrypted = :sealed, "
            "header_names = cast(:names AS jsonb) WHERE id = :id"
        ),
        {"sealed": sealed, "names": json.dumps(sorted(row["headers"])), "id": row["id"]},
    )


def upgrade() -> None:
    _create_table()
    op.execute("ALTER TABLE custom_tools ADD COLUMN headers_encrypted bytea")
    op.execute(
        "ALTER TABLE custom_tools ADD COLUMN header_names jsonb NOT NULL DEFAULT '[]'::jsonb"
    )
    for row in _tool_rows("id, tenant_id, kind, name, headers, config"):
        if row["kind"] == "mcp":
            _move_to_connection(master_box(), row)
        elif row["headers"]:
            _encrypt_headers(master_box(), row)
    op.execute("ALTER TABLE custom_tools DROP COLUMN headers")


def _restore_headers(tool_id: Any, headers: dict[str, str]) -> None:
    op.get_bind().execute(
        text("UPDATE custom_tools SET headers = cast(:headers AS jsonb) WHERE id = :id"),
        {"headers": json.dumps(headers), "id": tool_id},
    )


def _restore_mcp(row: Any) -> None:
    connection_id = (row["config"] or {}).get("connectionId")
    found = (
        op.get_bind()
        .execute(
            text("SELECT id, tenant_id, url, secret_encrypted FROM connections WHERE id = :id"),
            {"id": connection_id},
        )
        .mappings()
        .first()
    )
    if found is None:
        return
    opened = master_box().open(
        bytes(found["secret_encrypted"]), tenant_id=found["tenant_id"], row_id=found["id"]
    )
    _restore_headers(row["id"], json.loads(opened))
    op.get_bind().execute(
        text("UPDATE custom_tools SET config = cast(:config AS jsonb) WHERE id = :id"),
        {"config": json.dumps({"url": found["url"]}), "id": row["id"]},
    )


def downgrade() -> None:
    op.execute("ALTER TABLE custom_tools ADD COLUMN headers jsonb NOT NULL DEFAULT '{}'::jsonb")
    for row in _tool_rows("id, tenant_id, kind, config, headers_encrypted"):
        if row["kind"] == "mcp":
            _restore_mcp(row)
        elif row["headers_encrypted"] is not None:
            opened = master_box().open(
                bytes(row["headers_encrypted"]), tenant_id=row["tenant_id"], row_id=row["id"]
            )
            _restore_headers(row["id"], json.loads(opened))
    op.execute("ALTER TABLE custom_tools DROP COLUMN headers_encrypted")
    op.execute("ALTER TABLE custom_tools DROP COLUMN header_names")
    op.execute("DROP TABLE connections")
