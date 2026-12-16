"""The LangGraph checkpointer, on its own connection scoped to one tenant."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import DictRow, dict_row


@contextmanager
def open_checkpointer(database_url: str, tenant_id: UUID) -> Iterator[PostgresSaver]:
    """A saver that can only see this tenant's checkpoints.

    The connection is closed afterwards, so the tenant setting can stay on it for its lifetime.
    The tables come from migration 0009; `setup()` is never called here.
    """
    url = database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    connection: psycopg.Connection[DictRow] = psycopg.Connection[Any].connect(
        url, autocommit=True, prepare_threshold=0, row_factory=dict_row
    )
    with connection:
        connection.execute("select set_config('app.tenant_id', %s, false)", (str(tenant_id),))
        yield PostgresSaver(connection)
