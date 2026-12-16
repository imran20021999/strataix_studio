"""Add optimistic-locking version columns."""

from alembic import op

revision = "0002_add_version"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

UPGRADE = [
    "ALTER TABLE agents ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 1",
    "ALTER TABLE workflows ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 1",
    "ALTER TABLE agents DROP CONSTRAINT IF EXISTS agents_version_positive",
    "ALTER TABLE agents ADD CONSTRAINT agents_version_positive CHECK (version >= 1)",
    "ALTER TABLE workflows DROP CONSTRAINT IF EXISTS workflows_version_positive",
    "ALTER TABLE workflows ADD CONSTRAINT workflows_version_positive CHECK (version >= 1)",
]

DOWNGRADE = [
    "ALTER TABLE agents DROP COLUMN IF EXISTS version",
    "ALTER TABLE workflows DROP COLUMN IF EXISTS version",
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
