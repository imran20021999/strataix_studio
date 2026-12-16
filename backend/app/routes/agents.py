"""Agent routes: HTTP concerns only."""

from datetime import datetime

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session
from starlette.responses import StreamingResponse

from .. import sse
from ..db import get_db
from ..deps import get_current_user, get_gateway, get_live_target, get_tool_set, require_builder
from ..llm import ModelGateway
from ..models import User
from ..pagination import DEFAULT_LIMIT, MAX_LIMIT
from ..presenters import agent_out
from ..schemas import AgentCreate, AgentEnvelope, AgentList, AgentRunRequest, AgentUpdate
from ..services import agents as agents_service
from ..services import live_runs
from ..tools import ToolSet

router = APIRouter(prefix="/agents", tags=["agents"])


@router.get("", response_model=AgentList)
def list_agents(
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    cursor: str | None = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    agents, next_cursor = agents_service.list_agents(db, user, limit, cursor)
    return {"agents": [agent_out(agent) for agent in agents], "nextCursor": next_cursor}


@router.post("", status_code=201, response_model=AgentEnvelope)
def create_agent(
    body: AgentCreate,
    user: User = Depends(require_builder),
    db: Session = Depends(get_db),
) -> dict:
    return {"agent": agent_out(agents_service.create_agent(db, user, body))}


@router.get("/{agent_id}", response_model=AgentEnvelope)
def get_agent(
    agent_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return {"agent": agent_out(agents_service.get_agent(db, user, agent_id))}


@router.patch("/{agent_id}", response_model=AgentEnvelope)
def update_agent(
    agent_id: str,
    body: AgentUpdate,
    user: User = Depends(require_builder),
    db: Session = Depends(get_db),
) -> dict:
    return {"agent": agent_out(agents_service.update_agent(db, user, agent_id, body))}


@router.delete("/{agent_id}", status_code=204)
def delete_agent(
    agent_id: str,
    user: User = Depends(require_builder),
    db: Session = Depends(get_db),
) -> Response:
    agents_service.delete_agent(db, user, agent_id)
    return Response(status_code=204)


@router.post(
    "/{agent_id}/run",
    responses={200: {"content": {"text/event-stream": {}}}},
)
def run_agent(
    body: AgentRunRequest,
    target: live_runs.LiveRunTarget = Depends(get_live_target),
    gateway: ModelGateway = Depends(get_gateway),
    tools: ToolSet = Depends(get_tool_set),
) -> StreamingResponse:
    """Stream an ephemeral live run of an agent as Server-Sent Events."""
    events = live_runs.run_stream(target, body.prompt, gateway, tools)
    return StreamingResponse(
        (encode_frame(event) for event in events),
        media_type="text/event-stream",
        headers=sse.HEADERS,
    )


def encode_frame(event: live_runs.DomainEvent) -> str:
    """Map a domain event to an SSE frame. Formatting is an HTTP concern."""
    if isinstance(event, live_runs.RunStarted):
        return sse.frame(
            "start",
            {
                "runId": event.run_id,
                "agentId": event.agent_id,
                "provider": event.provider,
                "model": event.model,
                "startedAt": _iso(event.started_at),
            },
        )
    if isinstance(event, live_runs.RunDelta):
        return sse.frame("delta", {"text": event.text})
    if isinstance(event, live_runs.RunUsage):
        return sse.frame(
            "usage",
            {"inputTokens": event.input_tokens, "outputTokens": event.output_tokens},
        )
    if isinstance(event, live_runs.RunToolStart):
        return sse.frame(
            "tool:start",
            {"id": event.call_id, "name": event.name, "input": event.arguments},
        )
    if isinstance(event, live_runs.RunToolEnd):
        return sse.frame(
            "tool:end",
            {"id": event.call_id, "name": event.name, "ok": event.ok, "summary": event.summary},
        )

    payload: dict[str, object] = {
        "status": event.status,
        "stopReason": event.stop_reason,
        "finishedAt": _iso(event.finished_at),
    }
    if event.error_code:
        payload["error"] = {"code": event.error_code, "message": event.error_message}
    return sse.frame("done", payload)


def _iso(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")
