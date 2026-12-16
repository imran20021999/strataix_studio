"""Add the model provider to agents, backfilled from each model id's prefix."""

from alembic import op

revision = "0003_add_agent_provider"
down_revision = "0002_add_version"
branch_labels = None
depends_on = None

PROVIDERS = ("anthropic", "deepseek", "openai", "google", "mistral")

UPGRADE = [
    "ALTER TABLE agents ADD COLUMN IF NOT EXISTS provider varchar(20) NOT NULL DEFAULT 'anthropic'",
    "UPDATE agents SET provider = 'deepseek' WHERE provider = 'anthropic' "
    "AND model LIKE 'deepseek%'",
    "UPDATE agents SET provider = 'openai' WHERE provider = 'anthropic' "
    "AND (model LIKE 'gpt%' OR model ~ '^o[0-9]')",
    "UPDATE agents SET provider = 'google' WHERE provider = 'anthropic' AND model LIKE 'gemini%'",
    "UPDATE agents SET provider = 'mistral' WHERE provider = 'anthropic' AND ("
    "model LIKE 'mistral%' OR model LIKE 'magistral%' OR model LIKE 'codestral%' "
    "OR model LIKE 'ministral%' OR model LIKE 'devstral%')",
    "ALTER TABLE agents DROP CONSTRAINT IF EXISTS agents_provider_check",
    "ALTER TABLE agents ADD CONSTRAINT agents_provider_check CHECK (provider IN ("
    + ", ".join(f"'{p}'" for p in PROVIDERS)
    + "))",
]

DOWNGRADE = [
    "ALTER TABLE agents DROP CONSTRAINT IF EXISTS agents_provider_check",
    "ALTER TABLE agents DROP COLUMN IF EXISTS provider",
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
