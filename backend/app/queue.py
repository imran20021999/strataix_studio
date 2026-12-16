"""The run queue: a Redis Stream naming the runs that need a worker.

A message holds ids only. The database is the source of truth, so a lost or repeated message is
harmless: the reaper adds missing ones, and claiming a run is atomic.
"""

import logging
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import redis

logger = logging.getLogger(__name__)

STREAM = "studio:runs"
GROUP = "workers"
# Old entries are trimmed; anything still unfinished is queued again by the reaper.
MAX_ENTRIES = 10_000


@dataclass(frozen=True)
class Message:
    id: str
    tenant_id: UUID
    run_id: UUID


def channel(run_id: UUID) -> str:
    """Where "this run has new events" is published. The message itself carries nothing."""
    return f"studio:run:{run_id}"


class RunQueue:
    def __init__(self, client: redis.Redis, stream: str = STREAM) -> None:
        self._client = client
        self._stream = stream

    def add(self, tenant_id: UUID, run_id: UUID) -> None:
        fields: dict[Any, Any] = {"tenant": str(tenant_id), "run": str(run_id)}
        self._client.xadd(self._stream, fields, maxlen=MAX_ENTRIES, approximate=True)

    def notify(self, run_id: UUID) -> None:
        """Best effort: a lost notice only delays a stream until its next check."""
        try:
            self._client.publish(channel(run_id), "new")
        except redis.RedisError:
            logger.warning("Could not announce events of run %s", run_id, exc_info=True)

    def read(self, consumer: str, block_ms: int) -> list[Message]:
        """Wait for the next message not yet given to any consumer."""
        try:
            reply = self._read(consumer, block_ms)
        except redis.ResponseError as exc:
            if "NOGROUP" not in str(exc):
                raise
            self.create_group()
            reply = self._read(consumer, block_ms)
        messages: list[Message] = []
        for _, entries in reply or []:
            for entry_id, fields in entries:
                message = self._parse(entry_id, fields)
                if message is not None:
                    messages.append(message)
        return messages

    def ack(self, message_id: str) -> None:
        self._client.xack(self._stream, GROUP, message_id)
        self._client.xdel(self._stream, message_id)

    def discard_abandoned(self, consumer: str, idle_ms: int) -> None:
        """Drop messages a dead worker never acknowledged; their runs are queued again."""
        reply = self._client.xautoclaim(self._stream, GROUP, consumer, idle_ms, justid=True)
        for entry_id in reply:
            self.ack(entry_id.decode())

    def create_group(self) -> None:
        try:
            self._client.xgroup_create(self._stream, GROUP, id="0", mkstream=True)
        except redis.ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    def _read(self, consumer: str, block_ms: int) -> Any:
        reply = self._client.xreadgroup(
            GROUP, consumer, {self._stream: ">"}, count=1, block=block_ms
        )
        return reply

    def _parse(self, entry_id: bytes, fields: dict[bytes, bytes]) -> Message | None:
        try:
            tenant_id = UUID(fields[b"tenant"].decode())
            run_id = UUID(fields[b"run"].decode())
        except (KeyError, ValueError):
            logger.warning("Dropping a malformed queue message")
            self.ack(entry_id.decode())
            return None
        return Message(entry_id.decode(), tenant_id, run_id)
