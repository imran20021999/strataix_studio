"""Limits, cancellation and the tool ledger for one claimed run (`engine.control.RunControl`)."""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid5

from sqlalchemy.orm import Session

from ..engine.errors import FlowStepError, NeedsReview, RunInterrupted
from ..repositories import run_leases, tool_calls
from ..tools import ToolOutput
from ..tools.context import idempotency_key
from .common import transaction
from .run_events import Notify, clip, clip_arguments, record


@dataclass(frozen=True)
class RunLimits:
    max_steps: int = 25
    timeout_seconds: int = 300
    max_tokens: int = 100_000


class LeasedRunControl:
    """Every check and record goes through a short session of its own: tools run in threads."""

    def __init__(
        self,
        sessions: Callable[[], Session],
        run_id: UUID,
        owner: str,
        limits: RunLimits,
        stop: threading.Event,
        prior_seconds: float,
        notify: Notify,
    ) -> None:
        self._sessions = sessions
        self._run_id = run_id
        self._owner = owner
        self._limits = limits
        self._stop = stop
        self._prior = prior_seconds
        self._started = time.monotonic()
        self._notify = notify

    def elapsed(self) -> float:
        """Running time over all attempts; time spent queued is not counted."""
        return self._prior + time.monotonic() - self._started

    def before_model(self) -> None:
        self._take_step()

    def after_model(self, node_id: str, text: str, tokens_in: int, tokens_out: int) -> None:
        with self._sessions() as db, transaction(db):
            totals = run_leases.add_tokens(db, self._run_id, self._owner, tokens_in, tokens_out)
            if totals is None:
                raise RunInterrupted("lost_lease")
            if text:
                self._record(db, "message", {"nodeId": node_id, "text": clip(text)})
            usage = {"inputTokens": totals[0], "outputTokens": totals[1]}
            self._record(db, "usage", usage)
        self._notify(self._run_id)

    def node_started(self, node_id: str) -> None:
        self._emit("node:start", {"nodeId": node_id})

    def node_finished(self, node_id: str, output: str) -> None:
        self._emit("node:end", {"nodeId": node_id, "output": clip(output)})

    def run_tool(
        self,
        node_id: str,
        call_id: str,
        tool_name: str,
        arguments: dict[str, Any],
        read_only: Callable[[], bool],
        execute: Callable[[], ToolOutput],
    ) -> ToolOutput:
        key = (self._run_id, node_id, call_id[:200])
        with self._sessions() as db:
            entry = tool_calls.get(db, key)
        if entry is not None and entry.status != "started":
            return ToolOutput(entry.result or "", is_error=entry.status == "failed")
        if entry is not None and not read_only():
            raise NeedsReview(
                "NEEDS_REVIEW",
                f"The call to {tool_name} was cut off and may already have happened. "
                "Check before running the flow again.",
            )
        # Limits first: a call that is refused must not be left in the ledger as started.
        self._take_step()
        event = {"id": f"{node_id}:{call_id}", "nodeId": node_id, "name": tool_name}
        if entry is None:
            with self._sessions() as db, transaction(db):
                if not tool_calls.start(db, key, tool_name[:200]):
                    raise RunInterrupted("lost_lease")
                self._record(db, "tool:start", {**event, "input": clip_arguments(arguments)})
            self._notify(self._run_id)
        output = self._call(key, execute)
        with self._sessions() as db, transaction(db):
            status = "failed" if output.is_error else "succeeded"
            tool_calls.finish(db, key, status=status, result=output.content)
            end = {**event, "ok": not output.is_error, "summary": clip(output.content)}
            self._record(db, "tool:end", end)
        self._notify(self._run_id)
        return output

    def _record(self, db: Session, event_type: str, payload: dict[str, Any]) -> None:
        record(db, self._run_id, self._owner, event_type, payload)

    def _emit(self, event_type: str, payload: dict[str, Any]) -> None:
        with self._sessions() as db, transaction(db):
            self._record(db, event_type, payload)
        self._notify(self._run_id)

    def _call(self, key: tool_calls.Key, execute: Callable[[], ToolOutput]) -> ToolOutput:
        run_id, node_id, call_id = key
        token = idempotency_key.set(str(uuid5(run_id, f"{node_id}:{call_id}")))
        try:
            return execute()
        finally:
            idempotency_key.reset(token)

    def _take_step(self) -> None:
        if self._stop.is_set():
            raise RunInterrupted("shutdown")
        with self._sessions() as db, transaction(db):
            counted = run_leases.count_step(db, self._run_id, self._owner)
        if counted is None:
            raise RunInterrupted("lost_lease")
        steps, tokens, cancel_requested = counted
        if cancel_requested:
            raise RunInterrupted("cancelled")
        limits = self._limits
        if steps > limits.max_steps:
            raise FlowStepError("STEP_LIMIT", f"The run passed {limits.max_steps} steps.")
        if tokens >= limits.max_tokens:
            raise FlowStepError("TOKEN_LIMIT", f"The run used over {limits.max_tokens} tokens.")
        if self.elapsed() >= limits.timeout_seconds:
            raise FlowStepError(
                "TIME_LIMIT", f"The run took over {limits.timeout_seconds} seconds."
            )
