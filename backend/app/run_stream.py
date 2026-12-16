"""Turns a run's stored events into a live stream that can be resumed.

Waiting is asynchronous, so a watcher holds no thread, and no database session, between reads.
"""

import asyncio
import logging
import threading
import time
from collections.abc import AsyncIterator, Callable
from uuid import UUID

import redis
import redis.asyncio
from redis.asyncio.client import PubSub
from starlette.concurrency import run_in_threadpool

from . import sse
from .queue import channel
from .services.run_events import Batch

logger = logging.getLogger(__name__)

# Events are re-read this often even without a notice.
POLL_SECONDS = 5.0
PING_SECONDS = 15.0
# The client reconnects with Last-Event-ID, which also checks its sign-in again.
MAX_SECONDS = 300.0
MAX_STREAMS_PER_USER = 5


class StreamSlots:
    """Open streams per user, within this API process."""

    def __init__(self, limit: int = MAX_STREAMS_PER_USER) -> None:
        self._limit = limit
        self._open: dict[UUID, int] = {}
        self._lock = threading.Lock()

    def take(self, user_id: UUID) -> bool:
        with self._lock:
            if self._open.get(user_id, 0) >= self._limit:
                return False
            self._open[user_id] = self._open.get(user_id, 0) + 1
            return True

    def give_back(self, user_id: UUID) -> None:
        with self._lock:
            left = self._open.get(user_id, 0) - 1
            if left > 0:
                self._open[user_id] = left
            else:
                self._open.pop(user_id, None)


async def run_frames(
    redis_url: str, run_id: UUID, after: int, read: Callable[[int], Batch]
) -> AsyncIterator[str]:
    """Every event after `after`, then new ones as they come, until the run is done."""
    client = redis.asyncio.Redis.from_url(redis_url, socket_connect_timeout=3)
    try:
        # Subscribe before the first read, so nothing falls between the two.
        notices = await _subscribe(client, run_id)
        deadline = time.monotonic() + MAX_SECONDS
        quiet_since = time.monotonic()
        while time.monotonic() < deadline:
            batch = await run_in_threadpool(read, after)
            for event in batch.events:
                after = event.seq
                yield sse.frame(event.type, event.payload, event.seq)
                if event.type == "done":
                    return
            if batch.events:
                quiet_since = time.monotonic()
                continue
            if batch.finished:
                return
            await _wait(notices, POLL_SECONDS)
            if time.monotonic() - quiet_since >= PING_SECONDS:
                quiet_since = time.monotonic()
                yield sse.PING
    finally:
        await client.aclose()


async def _subscribe(client: redis.asyncio.Redis, run_id: UUID) -> PubSub | None:
    try:
        notices = client.pubsub(ignore_subscribe_messages=True)
        await notices.subscribe(channel(run_id))
        return notices
    except redis.RedisError:
        logger.warning("No notices for run %s; polling instead", run_id, exc_info=True)
        return None


async def _wait(notices: PubSub | None, seconds: float) -> None:
    """Until a notice arrives or the time is up."""
    if notices is not None:
        try:
            await notices.get_message(timeout=seconds)
            return
        except redis.RedisError:
            logger.warning("Waiting for notices failed", exc_info=True)
    await asyncio.sleep(seconds)
