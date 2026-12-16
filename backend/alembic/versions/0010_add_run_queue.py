"""Leases, limits and idempotency for queued runs, and the tool call ledger.

Revision ID: 0010_add_run_queue
Revises: 0009_add_flow_runs
"""

from alembic import op

revision = "0010_add_run_queue"
down_revision = "0009_add_flow_runs"
branch_labels = None
depends_on = None

APP_ROLE = "rand_app_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"
RUN_COLUMNS = {
    "lease_owner": "varchar(200)",
    "lease_expires_at": "timestamptz",
    "attempts": "integer NOT NULL DEFAULT 0",
    "cancel_requested": "boolean NOT NULL DEFAULT false",
    "active_seconds": "double precision NOT NULL DEFAULT 0",
    "steps_used": "integer NOT NULL DEFAULT 0",
    "idempotency_key": "varchar(200)",
}
# The reaper has no tenant: it may learn which runs need attention, and nothing about them.
STALE_RUNS = "stale_runs(integer, integer)"


def upgrade() -> None:
    for name, definition in RUN_COLUMNS.items():
        op.execute(f"ALTER TABLE runs ADD COLUMN {name} {definition}")
    op.execute("CREATE UNIQUE INDEX runs_idempotency_idx ON runs (user_id, idempotency_key)")
    op.execute(
        "CREATE INDEX runs_unfinished_idx ON runs (created_at) "
        "WHERE status IN ('queued', 'running')"
    )
    op.execute(
        f"""
        CREATE TABLE tool_calls (
            run_id uuid NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
            node_id varchar(64) NOT NULL,
            call_id varchar(200) NOT NULL,
            tenant_id uuid NOT NULL DEFAULT {CURRENT_TENANT}
                REFERENCES tenants(id) ON DELETE CASCADE,
            tool_name varchar(200) NOT NULL,
            status varchar(20) NOT NULL DEFAULT 'started'
                CHECK (status IN ('started', 'succeeded', 'failed')),
            result text,
            created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (run_id, node_id, call_id)
        )
        """
    )
    op.execute("ALTER TABLE tool_calls ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON tool_calls "
        f"USING (tenant_id = {CURRENT_TENANT}) WITH CHECK (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON tool_calls TO {APP_ROLE}")
    op.execute(
        """
        CREATE FUNCTION stale_runs(p_queued_seconds integer, p_limit integer)
        RETURNS TABLE (tenant_id uuid, run_id uuid)
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS
        $$ SELECT r.tenant_id, r.id FROM runs r
           WHERE (r.status = 'running'
                  AND (r.lease_expires_at IS NULL OR r.lease_expires_at < now()))
              OR (r.status = 'queued'
                  AND r.updated_at <= now() - make_interval(secs => p_queued_seconds))
           ORDER BY r.created_at LIMIT p_limit $$
        """
    )
    op.execute(f"REVOKE ALL ON FUNCTION {STALE_RUNS} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {STALE_RUNS} TO {APP_ROLE}")


def downgrade() -> None:
    op.execute(f"DROP FUNCTION {STALE_RUNS}")
    op.execute("DROP TABLE tool_calls")
    op.execute("DROP INDEX runs_unfinished_idx")
    op.execute("DROP INDEX runs_idempotency_idx")
    for name in RUN_COLUMNS:
        op.execute(f"ALTER TABLE runs DROP COLUMN {name}")
