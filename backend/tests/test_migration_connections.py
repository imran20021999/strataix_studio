"""Migration 0008 keeps existing MCP servers and tool headers, now encrypted."""

import json
from uuid import uuid4

from alembic.config import Config
from conftest import API_DIR
from db_owner import owner_engine
from sqlalchemy import text

from alembic import command
from app.crypto import master_box

PREVIOUS = "0007_add_tenants_rls"


def _config() -> Config:
    config = Config(str(API_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(API_DIR / "alembic"))
    return config


def _seed_old_tools(ids: dict[str, str]) -> None:
    tool = (
        "insert into custom_tools (id, tenant_id, user_id, name, kind, url_template, headers, "
        "config) values (:id, :tenant, :user, :name, :kind, '', cast(:headers as jsonb), "
        "cast(:config as jsonb))"
    )
    with owner_engine.begin() as connection:
        connection.execute(text("insert into tenants (id, name) values (:tenant, 't')"), ids)
        connection.execute(
            text(
                "insert into users (id, tenant_id, email, password_hash) "
                "values (:user, :tenant, 'm@example.com', 'x')"
            ),
            ids,
        )
        for key, kind, config in (
            ("mcp", "mcp", {"url": "https://tools.example.com/mcp"}),
            ("http", "http", {}),
        ):
            connection.execute(
                text(tool),
                {
                    "id": ids[key],
                    "tenant": ids["tenant"],
                    "user": ids["user"],
                    "name": f"{key}_tool",
                    "kind": kind,
                    "headers": json.dumps({"Authorization": f"Bearer {key}"}),
                    "config": json.dumps(config),
                },
            )


def _open(sealed: bytes, tenant_id: object, row_id: object) -> dict[str, str]:
    return json.loads(master_box().open(bytes(sealed), tenant_id=tenant_id, row_id=row_id))


def test_existing_tool_secrets_survive_encrypted_and_can_be_restored():
    ids = {key: str(uuid4()) for key in ("tenant", "user", "mcp", "http")}
    command.downgrade(_config(), PREVIOUS)
    try:
        _seed_old_tools(ids)
        command.upgrade(_config(), "head")
        with owner_engine.connect() as connection:
            server = connection.execute(text("select * from connections")).mappings().one()
            tools = {
                row["name"]: row
                for row in connection.execute(text("select * from custom_tools")).mappings()
            }
        assert server["name"] == "mcp_tool"
        assert server["url"] == "https://tools.example.com/mcp"
        assert server["header_names"] == ["Authorization"]
        assert _open(server["secret_encrypted"], server["tenant_id"], server["id"]) == {
            "Authorization": "Bearer mcp"
        }
        assert tools["mcp_tool"]["config"] == {"connectionId": str(server["id"])}
        http = tools["http_tool"]
        assert _open(http["headers_encrypted"], http["tenant_id"], http["id"]) == {
            "Authorization": "Bearer http"
        }

        command.downgrade(_config(), PREVIOUS)
        with owner_engine.connect() as connection:
            restored = connection.execute(
                text("select name, headers, config from custom_tools order by name")
            ).all()
        assert restored[0].headers == {"Authorization": "Bearer http"}
        assert restored[1].config == {"url": "https://tools.example.com/mcp"}
    finally:
        command.upgrade(_config(), "head")
