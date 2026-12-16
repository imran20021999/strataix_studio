"""Initial schema.

The statements are idempotent so this baseline can adopt an existing database
(created by the previous Node API) as well as migrate a fresh one.
"""

from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS users (
      id            uuid PRIMARY KEY,
      email         text NOT NULL,
      password_hash text NOT NULL,
      created_at    timestamptz NOT NULL DEFAULT now()
    )
    """,
    "CREATE UNIQUE INDEX IF NOT EXISTS users_email_lower_idx ON users (lower(email))",
    """
    CREATE TABLE IF NOT EXISTS sessions (
      id         uuid PRIMARY KEY,
      user_id    uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      token_hash text NOT NULL UNIQUE,
      created_at timestamptz NOT NULL DEFAULT now(),
      expires_at timestamptz NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS sessions_user_idx ON sessions (user_id)",
    "CREATE INDEX IF NOT EXISTS sessions_expiry_idx ON sessions (expires_at)",
    """
    CREATE TABLE IF NOT EXISTS agents (
      id            uuid PRIMARY KEY,
      user_id       uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      name          varchar(120) NOT NULL,
      description   text NOT NULL DEFAULT '',
      model         varchar(80) NOT NULL,
      system_prompt text NOT NULL DEFAULT '',
      temperature   numeric(3, 2) NOT NULL DEFAULT 0.70
                    CHECK (temperature >= 0 AND temperature <= 2),
      max_tokens    integer NOT NULL DEFAULT 1024
                    CHECK (max_tokens BETWEEN 1 AND 32000),
      tools         jsonb NOT NULL DEFAULT '[]'::jsonb
                    CHECK (jsonb_typeof(tools) = 'array'),
      created_at    timestamptz NOT NULL DEFAULT now(),
      updated_at    timestamptz NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX IF NOT EXISTS agents_user_idx ON agents (user_id, updated_at DESC)",
    """
    CREATE TABLE IF NOT EXISTS workflows (
      id          uuid PRIMARY KEY,
      user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      name        varchar(120) NOT NULL,
      description text NOT NULL DEFAULT '',
      graph       jsonb NOT NULL DEFAULT '{"nodes": [], "edges": []}'::jsonb,
      created_at  timestamptz NOT NULL DEFAULT now(),
      updated_at  timestamptz NOT NULL DEFAULT now(),
      CHECK (jsonb_typeof(graph) = 'object'),
      CHECK (pg_column_size(graph) < 262144)
    )
    """,
    "CREATE INDEX IF NOT EXISTS workflows_user_idx ON workflows (user_id, updated_at DESC)",
    """
    CREATE TABLE IF NOT EXISTS workflow_runs (
      id          uuid PRIMARY KEY,
      workflow_id uuid NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
      user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      status      text NOT NULL CHECK (status IN ('completed', 'failed', 'cancelled')),
      events      jsonb NOT NULL,
      started_at  timestamptz NOT NULL,
      finished_at timestamptz NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS runs_workflow_idx ON workflow_runs (workflow_id, started_at DESC)",
]

DOWN = [
    "DROP TABLE IF EXISTS workflow_runs CASCADE",
    "DROP TABLE IF EXISTS workflows CASCADE",
    "DROP TABLE IF EXISTS agents CASCADE",
    "DROP TABLE IF EXISTS sessions CASCADE",
    "DROP TABLE IF EXISTS users CASCADE",
]


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWN:
        op.execute(statement)
