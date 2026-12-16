"""Tenants, row-level security and the restricted role the application connects as.

Alembic runs as the database owner; the API and worker connect as `rand_app_app`, which owns
nothing and cannot bypass row-level security. A transaction sees rows only after it sets
`app.tenant_id`. The few lookups that happen before a tenant is known go through the
`SECURITY DEFINER` functions below.
"""

import os

from alembic import op

revision = "0007_add_tenants_rls"
down_revision = "0006_add_knowledge_tools"
branch_labels = None
depends_on = None

APP_ROLE = "rand_app_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"

# Tables that carry `tenant_id`; each row copies it from its owning user.
OWNED_BY_USER = (
    "sessions",
    "agents",
    "custom_tools",
    "knowledge_documents",
    "workflows",
    "workflow_runs",
)
TENANT_TABLES = ("users", *OWNED_BY_USER, "knowledge_chunks")

FUNCTIONS = {
    "auth_find_user_by_email(text)": """
        CREATE OR REPLACE FUNCTION auth_find_user_by_email(p_email text)
        RETURNS SETOF users LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = public, pg_temp AS
        $$ SELECT * FROM users WHERE lower(email) = lower(p_email) $$
    """,
    "auth_find_session_user(text)": """
        CREATE OR REPLACE FUNCTION auth_find_session_user(p_token_hash text)
        RETURNS SETOF users LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = public, pg_temp AS
        $$ SELECT u.* FROM users u JOIN sessions s ON s.user_id = u.id
           WHERE s.token_hash = p_token_hash AND s.expires_at > now() $$
    """,
    "auth_delete_session(text)": """
        CREATE OR REPLACE FUNCTION auth_delete_session(p_token_hash text)
        RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS
        $$ DELETE FROM sessions WHERE token_hash = p_token_hash $$
    """,
    "auth_delete_expired_sessions()": """
        CREATE OR REPLACE FUNCTION auth_delete_expired_sessions()
        RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS
        $$ DELETE FROM sessions WHERE expires_at < now() $$
    """,
    "recover_interrupted_documents(text)": """
        CREATE OR REPLACE FUNCTION recover_interrupted_documents(p_reason text)
        RETURNS integer LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS
        $$ WITH failed AS (
               UPDATE knowledge_documents SET status = 'failed', error = p_reason
               WHERE status = 'pending' RETURNING 1
           )
           SELECT count(*)::integer FROM failed $$
    """,
}


def _create_tenants() -> None:
    op.execute(
        """
        CREATE TABLE tenants (
            id uuid PRIMARY KEY,
            name varchar(120) NOT NULL,
            max_concurrent_runs integer NOT NULL DEFAULT 5,
            created_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("ALTER TABLE users ADD COLUMN tenant_id uuid")
    op.execute("ALTER TABLE users ADD COLUMN role varchar(20) NOT NULL DEFAULT 'owner'")
    # One workspace per existing account.
    op.execute("UPDATE users SET tenant_id = gen_random_uuid()")
    op.execute(
        "INSERT INTO tenants (id, name) "
        "SELECT tenant_id, left(split_part(email, '@', 1), 120) FROM users"
    )


def _backfill() -> None:
    for table in OWNED_BY_USER:
        op.execute(f"ALTER TABLE {table} ADD COLUMN tenant_id uuid")
        op.execute(
            f"UPDATE {table} t SET tenant_id = u.tenant_id FROM users u WHERE u.id = t.user_id"
        )
    op.execute("ALTER TABLE knowledge_chunks ADD COLUMN tenant_id uuid")
    op.execute(
        "UPDATE knowledge_chunks c SET tenant_id = d.tenant_id "
        "FROM knowledge_documents d WHERE d.id = c.document_id"
    )
    for table in TENANT_TABLES:
        op.execute(
            f"ALTER TABLE {table} "
            f"ALTER COLUMN tenant_id SET DEFAULT {CURRENT_TENANT}, "
            f"ALTER COLUMN tenant_id SET NOT NULL, "
            f"ADD CONSTRAINT {table}_tenant_fk "
            f"FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE"
        )
        op.execute(f"CREATE INDEX {table}_tenant_idx ON {table} (tenant_id)")


def _enable_rls() -> None:
    for table, column in (("tenants", "id"), *((name, "tenant_id") for name in TENANT_TABLES)):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            f"USING ({column} = {CURRENT_TENANT}) WITH CHECK ({column} = {CURRENT_TENANT})"
        )


def _create_app_role() -> None:
    password = os.environ.get("APP_DB_PASSWORD", APP_ROLE).replace("'", "''")
    # Roles are cluster-wide, so another database may already have created it.
    op.get_bind().exec_driver_sql(
        f"""
        DO $$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
                CREATE ROLE {APP_ROLE} LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
            END IF;
        END $$
        """
    )
    op.get_bind().exec_driver_sql(f"ALTER ROLE {APP_ROLE} PASSWORD '{password}'".replace("%", "%%"))
    op.execute(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}")
    tables = ", ".join(("tenants", "knowledge_chunks", "users", *OWNED_BY_USER))
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {tables} TO {APP_ROLE}")


def upgrade() -> None:
    _create_tenants()
    _backfill()
    _enable_rls()
    _create_app_role()
    for signature, definition in FUNCTIONS.items():
        op.execute(definition)
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {signature} TO {APP_ROLE}")


def downgrade() -> None:
    for signature in FUNCTIONS:
        op.execute(f"DROP FUNCTION IF EXISTS {signature}")
    for table in ("tenants", *TENANT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} DROP COLUMN tenant_id")
    op.execute("ALTER TABLE users DROP COLUMN role")
    op.execute("DROP TABLE tenants")
