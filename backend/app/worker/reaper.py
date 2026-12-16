"""Queues runs that nobody is working on: a dead worker's, or ones whose message was lost."""

import logging
import threading
from collections.abc import Callable

from sqlalchemy.orm import Session

from ..queue import RunQueue
from ..services.run_execution import stale_runs

logger = logging.getLogger(__name__)

INTERVAL_SECONDS = 10.0
# A queued run this old has probably lost its message, or was waiting for a free slot.
QUEUED_SECONDS = 30
# Longer than any run may take, so only messages of dead workers are dropped.
ABANDONED_MS = 15 * 60 * 1000


def reap(
    session_factory: Callable[[], Session], queue: RunQueue, queued_seconds: int = QUEUED_SECONDS
) -> int:
    found = stale_runs(session_factory, queued_seconds)
    for tenant_id, run_id in found:
        queue.add(tenant_id, run_id)
    return len(found)


def run_reaper(
    session_factory: Callable[[], Session],
    queue: RunQueue,
    stop: threading.Event,
    consumer: str,
    interval: float = INTERVAL_SECONDS,
) -> None:
    while not stop.wait(interval):
        try:
            queue.create_group()
            queue.discard_abandoned(consumer, ABANDONED_MS)
            count = reap(session_factory, queue)
            if count:
                logger.info("Queued %s unattended runs again", count)
        except Exception:
            logger.warning("The reaper failed", exc_info=True)
