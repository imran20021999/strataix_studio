"""Worker liveness: a Redis key that expires unless the worker keeps renewing it."""

import logging
import socket
import threading
from collections.abc import Callable
from typing import Protocol

logger = logging.getLogger(__name__)

HEARTBEAT_SECONDS = 5
HEARTBEAT_TTL_SECONDS = 20


class KeyStore(Protocol):
    """The two Redis commands the heartbeat needs."""

    def set(self, name: str, value: str, ex: int) -> object: ...

    def exists(self, name: str) -> object: ...


def heartbeat_key(host: str | None = None) -> str:
    """One key per worker container, so replicas are checked separately."""
    return f"studio:worker:{host or socket.gethostname()}"


def is_alive(store: KeyStore) -> bool:
    return bool(store.exists(heartbeat_key()))


def run(
    store: KeyStore,
    check_database: Callable[[], None],
    stop: threading.Event,
    interval: float = HEARTBEAT_SECONDS,
) -> None:
    """Renew the key while the database is reachable, until `stop` is set."""
    while not stop.is_set():
        try:
            check_database()
            store.set(heartbeat_key(), "1", ex=HEARTBEAT_TTL_SECONDS)
        except Exception:
            logger.warning("Worker heartbeat failed", exc_info=True)
        stop.wait(interval)
