"""Container healthcheck: exit 0 while the worker's heartbeat is fresh."""

import sys

import redis

from ..config import get_settings
from .heartbeat import is_alive


def main() -> None:
    store = redis.Redis.from_url(get_settings().redis_url, socket_timeout=3)
    sys.exit(0 if is_alive(store) else 1)


if __name__ == "__main__":
    main()
