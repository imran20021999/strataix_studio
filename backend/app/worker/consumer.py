"""Takes runs from the queue and executes them, one at a time per thread."""

import logging

from ..queue import Message, RunQueue
from ..services.run_execution import Worker, execute_run

logger = logging.getLogger(__name__)

BLOCK_MS = 2000
ERROR_PAUSE_SECONDS = 2.0


def consume(queue: RunQueue, worker: Worker) -> None:
    while not worker.stop.is_set():
        try:
            for message in queue.read(worker.owner, BLOCK_MS):
                handle(queue, worker, message)
        except Exception:
            logger.warning("Could not process the run queue", exc_info=True)
            worker.stop.wait(ERROR_PAUSE_SECONDS)


def handle(queue: RunQueue, worker: Worker, message: Message) -> None:
    """Acknowledge only after the run's state is saved."""
    outcome = execute_run(worker, message.tenant_id, message.run_id)
    queue.ack(message.id)
    logger.info("Run %s: %s", message.run_id, outcome.status)
    if outcome.next_run_id is not None:
        queue.add(message.tenant_id, outcome.next_run_id)
