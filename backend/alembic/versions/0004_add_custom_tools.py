"""Add user-defined HTTP tools."""

from alembic import op

revision = "0004_add_custom_tools"
down_revision = "0003_add_agent_provider"
branch_labels = None
depends_on = None

UPGRADE = [
    """
    CREATE TABLE IF NOT EXISTS custom_tools (
        id uuid PRIMARY KEY,
        user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        name varchar(64) NOT NULL,
        description text NOT NULL DEFAULT '',
        url_template text NOT NULL,
        parameters jsonb NOT NULL DEFAULT '[]'::jsonb,
        version integer NOT NULL DEFAULT 1,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT custom_tools_user_name_key UNIQUE (user_id, name)
    )
    """,
]

DOWNGRADE = ["DROP TABLE IF EXISTS custom_tools"]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
