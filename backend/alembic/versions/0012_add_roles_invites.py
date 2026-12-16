"""Roles and invitations: workspaces can have several users.

Revision ID: 0012_add_roles_invites
Revises: 0011_add_run_events
"""

from alembic import op

revision = "0012_add_roles_invites"
down_revision = "0011_add_run_events"
branch_labels = None
depends_on = None

APP_ROLE = "rand_app_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT users_role_check "
        "CHECK (role IN ('owner', 'member', 'viewer'))"
    )
    # Tool names are unique per workspace now, not per creator.
    op.execute("ALTER TABLE custom_tools DROP CONSTRAINT custom_tools_user_name_key")
    op.execute(
        "ALTER TABLE custom_tools ADD CONSTRAINT custom_tools_tenant_name_key "
        "UNIQUE (tenant_id, name)"
    )
    op.execute(
        f"""
        CREATE TABLE invites (
            id uuid PRIMARY KEY,
            tenant_id uuid NOT NULL DEFAULT {CURRENT_TENANT}
                REFERENCES tenants(id) ON DELETE CASCADE,
            email text NOT NULL,
            role varchar(20) NOT NULL CHECK (role IN ('member', 'viewer')),
            token_hash text NOT NULL UNIQUE,
            created_by uuid REFERENCES users(id) ON DELETE SET NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            expires_at timestamptz NOT NULL,
            accepted_at timestamptz
        )
        """
    )
    op.execute("CREATE INDEX invites_tenant_idx ON invites (tenant_id)")
    op.execute("ALTER TABLE invites ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON invites "
        f"USING (tenant_id = {CURRENT_TENANT}) WITH CHECK (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON invites TO {APP_ROLE}")
    # An invitee has no workspace yet, so the lookup by token hash bypasses row-level security.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION auth_find_invite(p_token_hash text)
        RETURNS SETOF invites LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = public, pg_temp AS
        $$ SELECT * FROM invites WHERE token_hash = p_token_hash $$
        """
    )
    op.execute(f"GRANT EXECUTE ON FUNCTION auth_find_invite(text) TO {APP_ROLE}")


def downgrade() -> None:
    op.execute("DROP FUNCTION auth_find_invite(text)")
    op.execute("DROP TABLE invites")
    op.execute("ALTER TABLE custom_tools DROP CONSTRAINT custom_tools_tenant_name_key")
    op.execute(
        "ALTER TABLE custom_tools ADD CONSTRAINT custom_tools_user_name_key UNIQUE (user_id, name)"
    )
    op.execute("ALTER TABLE users DROP CONSTRAINT users_role_check")
