"""The live event stream of a flow run: HTTP concerns only."""

from dataclasses import dataclass
from functools import partial
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Response
from sqlalchemy.orm import Session
from starlette.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from .. import sse
from ..config import Settings, get_settings
from ..db import SessionLocal, get_db
from ..deps import resolve_user
from ..errors import ApiError
from ..run_stream import StreamSlots, run_frames
from ..services import flow_runs
from ..services.run_events import FINISHED, read_batch

router = APIRouter(tags=["flows"])
slots = StreamSlots()


@dataclass(frozen=True)
class Watch:
    """What a stream needs, loaded before the database session closes."""

    tenant_id: UUID
    user_id: UUID
    run_id: UUID
    after: int
    exhausted: bool


def get_watch(
    run_id: str,
    request: Request,
    last_event_id: str | None = Header(None, alias="Last-Event-ID"),
    db: Session = Depends(get_db, scope="function"),
) -> Watch:
    user = resolve_user(db, request)
    run = flow_runs.get_run(db, user, run_id)
    after = _position(last_event_id)
    exhausted = run.status in FINISHED and after >= run.last_event_seq
    return Watch(user.tenant_id, user.id, run.id, after, exhausted)


def _position(last_event_id: str | None) -> int:
    if not last_event_id:
        return 0
    if not last_event_id.isdecimal() or len(last_event_id) > 9:
        raise ApiError(400, "VALIDATION_ERROR", "Last-Event-ID must be a number.")
    return int(last_event_id)


class _SlotResponse(StreamingResponse):
    """Frees the user's stream slot however the response ends, even before its first frame."""

    def __init__(self, frames: object, user_id: UUID) -> None:
        super().__init__(frames, media_type="text/event-stream", headers=sse.HEADERS)  # type: ignore[arg-type]
        self._user_id = user_id

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            slots.give_back(self._user_id)


@router.get("/runs/{run_id}/events", responses={200: {"content": {"text/event-stream": {}}}})
async def stream_events(
    watch: Watch = Depends(get_watch),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Stored events after `Last-Event-ID`, then live ones until the run is done."""
    if watch.exhausted:
        return Response(status_code=204)  # tells an EventSource to stop reconnecting
    if not slots.take(watch.user_id):
        raise ApiError(429, "TOO_MANY_STREAMS", "Too many open run streams. Close one first.")
    read = partial(read_batch, SessionLocal, watch.tenant_id, watch.run_id)
    frames = run_frames(settings.redis_url, watch.run_id, watch.after, read)
    return _SlotResponse(frames, watch.user_id)
