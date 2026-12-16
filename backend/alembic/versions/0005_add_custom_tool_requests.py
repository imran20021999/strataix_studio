"""Let user-defined HTTP tools use any method, headers and a JSON body."""

from alembic import op

revision = "0005_add_custom_tool_requests"
down_revision = "0004_add_custom_tools"
branch_labels = None
depends_on = None

UPGRADE = [
    """
    ALTER TABLE custom_tools
        ADD COLUMN IF NOT EXISTS method varchar(10) NOT NULL DEFAULT 'GET',
        ADD COLUMN IF NOT EXISTS headers jsonb NOT NULL DEFAULT '{}'::jsonb,
        ADD COLUMN IF NOT EXISTS body jsonb NOT NULL DEFAULT '{}'::jsonb
    """,
]

DOWNGRADE = [
    """
    ALTER TABLE custom_tools
        DROP COLUMN IF EXISTS method,
        DROP COLUMN IF EXISTS headers,
        DROP COLUMN IF EXISTS body
    """,
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
