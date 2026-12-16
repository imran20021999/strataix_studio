"""Tool kinds and the knowledge base (documents and vector chunks)."""

from alembic import op

revision = "0006_add_knowledge_tools"
down_revision = "0005_add_custom_tool_requests"
branch_labels = None
depends_on = None

UPGRADE = [
    "CREATE EXTENSION IF NOT EXISTS vector",
    """
    ALTER TABLE custom_tools
        ADD COLUMN IF NOT EXISTS kind varchar(20) NOT NULL DEFAULT 'http',
        ADD COLUMN IF NOT EXISTS config jsonb NOT NULL DEFAULT '{}'::jsonb
    """,
    """
    CREATE TABLE IF NOT EXISTS knowledge_documents (
        id uuid PRIMARY KEY,
        tool_id uuid NOT NULL REFERENCES custom_tools(id) ON DELETE CASCADE,
        user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        source varchar(10) NOT NULL,
        name varchar(300) NOT NULL,
        mime varchar(120) NOT NULL DEFAULT '',
        size_bytes integer NOT NULL DEFAULT 0,
        original bytea NOT NULL,
        status varchar(10) NOT NULL DEFAULT 'pending',
        error text NOT NULL DEFAULT '',
        chunk_count integer NOT NULL DEFAULT 0,
        created_at timestamptz NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX IF NOT EXISTS knowledge_documents_tool_idx ON knowledge_documents (tool_id)",
    """
    CREATE TABLE IF NOT EXISTS knowledge_chunks (
        id uuid PRIMARY KEY,
        document_id uuid NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
        tool_id uuid NOT NULL REFERENCES custom_tools(id) ON DELETE CASCADE,
        position integer NOT NULL,
        content text NOT NULL,
        embedding vector(1536) NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS knowledge_chunks_tool_idx ON knowledge_chunks (tool_id)",
    """
    CREATE INDEX IF NOT EXISTS knowledge_chunks_embedding_idx
        ON knowledge_chunks USING hnsw (embedding vector_cosine_ops)
    """,
]

DOWNGRADE = [
    "DROP TABLE IF EXISTS knowledge_chunks",
    "DROP TABLE IF EXISTS knowledge_documents",
    "ALTER TABLE custom_tools DROP COLUMN IF EXISTS kind, DROP COLUMN IF EXISTS config",
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
