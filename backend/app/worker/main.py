"""Worker entry point: `python -m app.worker.main`.

Runs a few queue consumers and the reaper in threads, and the heartbeat in the main thread.
"""

import logging
import os
import signal
import socket
import threading

import redis
from sqlalchemy import text

from ..config import get_settings
from ..db import SessionLocal, engine
from ..queue import RunQueue
from .consumer import consume
from .execute import build_worker, default_deps
from .heartbeat import run
from .reaper import run_reaper

logger = logging.getLogger(__name__)

# How long a shutdown waits for runs to reach their next step. Compose allows a little more.
DRAIN_SECONDS = 45.0


def check_database() -> None:
    with engine.connect() as connection:
        connection.execute(text("select 1"))


def start_threads(queue: RunQueue, stop: threading.Event) -> list[threading.Thread]:
    deps = default_deps()
    name = f"{socket.gethostname()}:{os.getpid()}"
    threads = [
        threading.Thread(
            target=consume,
            args=(queue, build_worker(deps, f"{name}:{number}", stop, queue.notify)),
            daemon=True,
        )
        for number in range(get_settings().worker_concurrency)
    ]
    threads.append(
        threading.Thread(
            target=run_reaper, args=(SessionLocal, queue, stop, f"{name}:reaper"), daemon=True
        )
    )
    for thread in threads:
        thread.start()
    return threads


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    stop = threading.Event()
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: stop.set())
    store = redis.Redis.from_url(get_settings().redis_url, socket_timeout=10)
    queue = RunQueue(store)
    threads = start_threads(queue, stop)
    logger.info("Worker started")
    run(store, check_database, stop)
    for thread in threads:
        thread.join(DRAIN_SECONDS)
    logger.info("Worker stopped")


if __name__ == "__main__":
    main()
