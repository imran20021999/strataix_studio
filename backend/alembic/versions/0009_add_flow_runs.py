"""Flow versions, flow runs and the LangGraph checkpoint tables.

The checkpoint tables are created by the library's own `setup()`, then given a tenant column,
row-level security and grants. `setup()` builds indexes concurrently, so it runs outside the
migration's transaction; it is safe to repeat if a later statement fails.

Revision ID: 0009_add_flow_runs
Revises: 0008_add_connections
"""

from typing import Any, cast

from langgraph.checkpoint.postgres import PostgresSaver

from alembic import op

revision = "0009_add_flow_runs"
down_revision = "0008_add_connections"
branch_labels = None
depends_on = None

APP_ROLE = "rand_app_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"
CHECKPOINT_TABLES = ("checkpoints", "checkpoint_blobs", "checkpoint_writes")
TENANT_COLUMN = (
    f"tenant_id uuid NOT NULL DEFAULT {CURRENT_TENANT} REFERENCES tenants(id) ON DELETE CASCADE"
)


def _isolate(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON {table} "
        f"USING (tenant_id = {CURRENT_TENANT}) WITH CHECK (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO {APP_ROLE}")


def _create_checkpoint_tables() -> None:
    with op.get_context().autocommit_block():
        raw = op.get_bind().connection.dbapi_connection
        PostgresSaver(cast(Any, raw)).setup()


def upgrade() -> None:
    _create_checkpoint_tables()
    op.execute(
        f"""
        CREATE TABLE flow_versions (
            id uuid PRIMARY KEY,
            {TENANT_COLUMN},
            workflow_id uuid NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
            version integer NOT NULL,
            spec_json jsonb NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (workflow_id, version)
        )
        """
    )
    op.execute(
        f"""
        CREATE TABLE runs (
            id uuid PRIMARY KEY,
            {TENANT_COLUMN},
            user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            flow_version_id uuid NOT NULL REFERENCES flow_versions(id) ON DELETE CASCADE,
            status varchar(20) NOT NULL DEFAULT 'queued' CHECK (status IN
                ('queued', 'running', 'succeeded', 'failed', 'cancelled', 'needs_review')),
            input text NOT NULL,
            output text,
            tokens_in integer NOT NULL DEFAULT 0,
            tokens_out integer NOT NULL DEFAULT 0,
            error text,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX runs_version_idx ON runs (flow_version_id, created_at DESC)")
    for table in ("flow_versions", "runs"):
        _isolate(table)
    for table in CHECKPOINT_TABLES:
        op.execute(f"ALTER TABLE {table} ADD COLUMN {TENANT_COLUMN}")
        _isolate(table)
    deletes = " ".join(
        f"DELETE FROM {t} WHERE thread_id = OLD.id::text;" for t in CHECKPOINT_TABLES
    )
    op.execute(
        "CREATE FUNCTION delete_run_checkpoints() RETURNS trigger LANGUAGE plpgsql AS "
        f"$$ BEGIN {deletes} RETURN OLD; END $$"
    )
    op.execute(
        "CREATE TRIGGER runs_delete_checkpoints AFTER DELETE ON runs "
        "FOR EACH ROW EXECUTE FUNCTION delete_run_checkpoints()"
    )


def downgrade() -> None:
    op.execute("DROP TABLE runs")
    op.execute("DROP FUNCTION delete_run_checkpoints()")
    op.execute("DROP TABLE flow_versions")
    for table in (*CHECKPOINT_TABLES, "checkpoint_migrations"):
        op.execute(f"DROP TABLE {table}")
