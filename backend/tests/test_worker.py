import threading

from app.worker import heartbeat


class FakeStore:
    def __init__(self) -> None:
        self.keys: dict[str, int] = {}

    def set(self, name: str, value: str, ex: int) -> None:
        self.keys[name] = ex

    def exists(self, name: str) -> bool:
        return name in self.keys


def _run_once(store: FakeStore, check_database) -> None:
    stop = threading.Event()

    def check() -> None:
        stop.set()
        check_database()

    heartbeat.run(store, check, stop, interval=0)


def test_heartbeat_marks_the_worker_alive_with_an_expiry():
    store = FakeStore()
    assert not heartbeat.is_alive(store)

    _run_once(store, lambda: None)

    assert heartbeat.is_alive(store)
    assert store.keys[heartbeat.heartbeat_key()] == heartbeat.HEARTBEAT_TTL_SECONDS


def test_heartbeat_is_not_renewed_when_the_database_is_unreachable():
    def unreachable() -> None:
        raise OSError("database down")

    store = FakeStore()
    _run_once(store, unreachable)

    assert not heartbeat.is_alive(store)
