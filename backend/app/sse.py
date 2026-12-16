"""Server-Sent Events framing, shared by the agent test run and the flow run stream."""

import json
from collections.abc import Mapping

# Proxies must pass frames through as they are written.
HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
PING = ": ping\n\n"


def frame(name: str, payload: Mapping[str, object], event_id: int | None = None) -> str:
    data = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    head = "" if event_id is None else f"id: {event_id}\n"
    return f"{head}event: {name}\ndata: {data}\n\n"
