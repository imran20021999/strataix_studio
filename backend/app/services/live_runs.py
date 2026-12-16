"""Live agent run orchestration: ownership, the tool loop and domain events.

The service is framework-free: the route turns these events into SSE frames. Each model round
streams text; when the model requests tools, the server runs them and sends the results back
until the model answers without requesting more, or the round limit is reached.
"""

import logging
from collections.abc import Generator, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from ..llm import (
    AssistantTurn,
    Completed,
    HostedToolEnd,
    HostedToolStart,
    ModelError,
    ModelGateway,
    ProviderContent,
    TextDelta,
    ToolCall,
    ToolResult,
    ToolResultsTurn,
    ToolSpec,
    Turn,
    Usage,
    UserTurn,
)
from ..models import User
from ..providers import PROVIDER_BY_ID
from ..tools import (
    EMPTY_TOOLS,
    MAX_TOOL_ROUNDS,
    AgentSpec,
    CustomHttpSpec,
    KnowledgeSpec,
    McpSpec,
    ToolOutput,
    ToolSet,
)
from . import agents as agents_service
from . import connections as connections_service
from . import custom_tools as custom_tools_service

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LiveRunTarget:
    """Everything a run needs, detached from the request's database session."""

    agent_id: UUID
    tenant_id: UUID
    provider: str
    model: str
    system_prompt: str
    max_tokens: int
    tools: tuple[str, ...] = ()
    custom_tools: tuple[CustomHttpSpec, ...] = ()
    knowledge_tools: tuple[KnowledgeSpec, ...] = ()
    agent_tools: tuple[AgentSpec, ...] = ()
    mcp_tools: tuple[McpSpec, ...] = ()
    # Built-in tools the provider runs itself during the round (such as web search).
    hosted_tools: frozenset[str] = frozenset()
    # The workspace's decrypted model keys by provider; kept out of logs and reprs.
    provider_keys: Mapping[str, str] = field(default_factory=dict, repr=False)


@dataclass(frozen=True)
class RunStarted:
    run_id: str
    agent_id: str
    provider: str
    model: str
    started_at: datetime


@dataclass(frozen=True)
class RunDelta:
    text: str


@dataclass(frozen=True)
class RunUsage:
    """Cumulative token totals for the run so far."""

    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class RunToolStart:
    call_id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class RunToolEnd:
    call_id: str
    name: str
    ok: bool
    summary: str


@dataclass(frozen=True)
class RunFinished:
    status: str
    stop_reason: str | None
    finished_at: datetime
    error_code: str | None = None
    error_message: str | None = None


DomainEvent = RunStarted | RunDelta | RunUsage | RunToolStart | RunToolEnd | RunFinished


@dataclass
class _Round:
    """What one model round produced."""

    text: str = ""
    calls: list[ToolCall] = field(default_factory=list)
    completed: Completed | None = None
    provider_content: tuple[dict[str, Any], ...] = ()


@dataclass
class _UsageTotals:
    input_tokens: int = 0
    output_tokens: int = 0


def prepare_live_run(db: Session, user: User, agent_id: str) -> LiveRunTarget:
    """Resolve an owned agent. Any supported provider can run live."""
    agent = agents_service.get_agent(db, user, agent_id)
    specs = custom_tools_service.load_specs(db, user, agent.tools)
    return LiveRunTarget(
        agent_id=agent.id,
        tenant_id=user.tenant_id,
        provider=agent.provider,
        model=agent.model,
        system_prompt=agent.system_prompt,
        max_tokens=agent.max_tokens,
        tools=tuple(agent.tools),
        custom_tools=tuple(s for s in specs if isinstance(s, CustomHttpSpec)),
        knowledge_tools=tuple(s for s in specs if isinstance(s, KnowledgeSpec)),
        agent_tools=tuple(s for s in specs if isinstance(s, AgentSpec)),
        mcp_tools=tuple(s for s in specs if isinstance(s, McpSpec)),
        hosted_tools=hosted_tools_for(agent.provider, agent.tools),
        provider_keys=connections_service.provider_keys(db, user),
    )


def hosted_tools_for(provider: str, tools: Sequence[str]) -> frozenset[str]:
    """The agent's built-in tools that its provider runs itself; others are not offered."""
    spec = PROVIDER_BY_ID.get(provider)
    return spec.hosted_tools & frozenset(tools) if spec is not None else frozenset()


def run_stream(
    target: LiveRunTarget,
    prompt: str,
    gateway: ModelGateway,
    tools: ToolSet = EMPTY_TOOLS,
) -> Iterator[DomainEvent]:
    """Yield the run lifecycle, converting provider failures into a terminal event."""
    yield RunStarted(
        run_id=str(uuid4()),
        agent_id=str(target.agent_id),
        provider=target.provider,
        model=target.model,
        started_at=datetime.now(UTC),
    )
    turns: list[Turn] = [UserTurn(prompt)]
    specs = [ToolSpec(d.name, d.description, d.input_schema) for d in tools.definitions]
    totals = _UsageTotals()
    try:
        for round_number in range(MAX_TOOL_ROUNDS + 1):
            model_round = yield from _model_round(target, gateway, turns, specs, totals)
            paused = _is_paused(model_round)
            if not model_round.calls and not paused:
                yield _end_of_run(model_round.completed)
                return
            if round_number == MAX_TOOL_ROUNDS:
                break
            assistant = AssistantTurn(
                model_round.text, tuple(model_round.calls), model_round.provider_content
            )
            turns.append(assistant)
            if model_round.calls:
                results = yield from _run_tools(model_round.calls, tools)
                turns.append(ToolResultsTurn(tuple(results)))
            # A paused round (the provider's own tool loop hit its limit) resumes when the
            # assistant content is sent back unchanged, with no new user message.
    except ModelError as exc:
        logger.warning("Live run failed: %s", exc.code)
        yield _failed(exc.code, exc.message)
        return
    except Exception:
        logger.exception("Live run crashed")
        yield _failed("MODEL_ERROR", "The run failed unexpectedly.")
        return

    yield _failed("TOOL_LOOP_LIMIT", "The agent used too many tool calls in one run.")


def _model_round(
    target: LiveRunTarget,
    gateway: ModelGateway,
    turns: Sequence[Turn],
    specs: Sequence[ToolSpec],
    totals: _UsageTotals,
) -> Generator[DomainEvent, None, _Round]:
    """Stream one model round, forwarding text and collecting tool calls."""
    result = _Round()
    texts: list[str] = []
    for event in gateway.stream(
        model=target.model,
        system_prompt=target.system_prompt,
        max_tokens=target.max_tokens,
        turns=turns,
        tools=specs,
        hosted_tools=target.hosted_tools,
    ):
        if isinstance(event, TextDelta):
            texts.append(event.text)
            yield RunDelta(event.text)
        elif isinstance(event, ToolCall):
            result.calls.append(event)
        elif isinstance(event, Usage):
            totals.input_tokens += event.input_tokens
            totals.output_tokens += event.output_tokens
            yield RunUsage(totals.input_tokens, totals.output_tokens)
        elif isinstance(event, HostedToolStart):
            yield RunToolStart(event.id, event.name, event.input)
        elif isinstance(event, HostedToolEnd):
            yield RunToolEnd(event.id, event.name, ok=event.ok, summary=event.summary)
        elif isinstance(event, ProviderContent):
            result.provider_content = event.blocks
        elif isinstance(event, Completed):
            result.completed = event
    result.text = "".join(texts)
    return result


def _is_paused(model_round: _Round) -> bool:
    """The provider paused its own tool loop and can resume from the replayed content."""
    completed = model_round.completed
    return (
        completed is not None
        and completed.stop_reason == "pause_turn"
        and bool(model_round.provider_content)
    )


def _run_tools(
    calls: Sequence[ToolCall], tools: ToolSet
) -> Generator[DomainEvent, None, list[ToolResult]]:
    """Run each requested tool on the server and report progress to the stream."""
    results: list[ToolResult] = []
    for call in calls:
        yield RunToolStart(call.id, call.name, call.input)
        output: ToolOutput = tools.run(call.name, call.input)
        yield RunToolEnd(call.id, call.name, ok=not output.is_error, summary=output.summary)
        results.append(ToolResult(call.id, output.content, output.is_error))
    return results


def _failed(code: str, message: str) -> RunFinished:
    return RunFinished(
        status="failed",
        stop_reason=None,
        finished_at=datetime.now(UTC),
        error_code=code,
        error_message=message,
    )


def _end_of_run(completed: Completed | None) -> RunFinished:
    # A gateway that ends without a completion event still closes the run cleanly.
    if completed is None:
        return RunFinished(status="completed", stop_reason=None, finished_at=datetime.now(UTC))
    return _finished_from_completion(completed)


def _finished_from_completion(completed: Completed) -> RunFinished:
    if completed.stop_reason == "refusal":
        message = "The model declined this request."
        if completed.refusal_category:
            message = f"{message} ({completed.refusal_category})"
        return RunFinished(
            status="failed",
            stop_reason=completed.stop_reason,
            finished_at=datetime.now(UTC),
            error_code="MODEL_REFUSAL",
            error_message=message,
        )
    # `max_tokens` is still a completed run: the text is simply truncated.
    return RunFinished(
        status="completed",
        stop_reason=completed.stop_reason,
        finished_at=datetime.now(UTC),
    )
