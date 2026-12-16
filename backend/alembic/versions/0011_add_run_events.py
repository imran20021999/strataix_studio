"""The events of a flow run, numbered per run so a reconnecting reader can resume.

Revision ID: 0011_add_run_events
Revises: 0010_add_run_queue
"""

from alembic import op

revision = "0011_add_run_events"
down_revision = "0010_add_run_queue"
branch_labels = None
depends_on = None

APP_ROLE = "rand_app_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    # Taking the next number locks the run row, so one run's events commit in order.
    op.execute("ALTER TABLE runs ADD COLUMN last_event_seq integer NOT NULL DEFAULT 0")
    op.execute(
        f"""
        CREATE TABLE run_events (
            run_id uuid NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
            seq integer NOT NULL,
            tenant_id uuid NOT NULL DEFAULT {CURRENT_TENANT}
                REFERENCES tenants(id) ON DELETE CASCADE,
            type varchar(20) NOT NULL,
            payload jsonb NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (run_id, seq)
        )
        """
    )
    op.execute("ALTER TABLE run_events ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON run_events "
        f"USING (tenant_id = {CURRENT_TENANT}) WITH CHECK (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON run_events TO {APP_ROLE}")


def downgrade() -> None:
    op.execute("DROP TABLE run_events")
    op.execute("ALTER TABLE runs DROP COLUMN last_event_seq")
