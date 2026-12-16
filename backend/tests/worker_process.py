"""A worker for the kill tests, run as a separate process so it can be killed for real.

`python worker_process.py <marker dir> <hang point> <read-only: 0|1> <stream>`. The model and
the MCP server are fakes: the tool writes a line to `<marker dir>/calls` each time it really runs.
At the hang point the worker writes `<marker dir>/ready` and stops making progress.
"""

import logging
import sys
import threading
import time
from pathlib import Path
from typing import Any

import redis
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from app.config import get_settings
from app.db import SessionLocal
from app.queue import RunQueue
from app.services.flow_steps import FlowDeps
from app.services.run_control import LeasedRunControl
from app.services.run_events import Notify
from app.services.run_execution import Worker
from app.tools import McpToolInfo, ToolOutput
from app.worker.consumer import consume

LEASE_SECONDS = 1.5


def hang(marker: Path) -> None:
    (marker / "ready").touch()
    time.sleep(120)


class Model(BaseChatModel):
    """Asks for the tool once, then answers with what the tool said."""

    marker: Path
    hang_at: str

    @property
    def _llm_type(self) -> str:
        return "kill-test"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "Model":
        return self

    def _generate(self, messages: Any, stop: Any = None, run_manager: Any = None, **kw: Any):
        last = messages[-1]
        if isinstance(last, ToolMessage):
            if self.hang_at == "next_model_call":
                hang(self.marker)
            reply = AIMessage(content=f"tool said {last.text}")
        else:
            call = {"name": "calc__record", "args": {}, "id": "call-1"}
            reply = AIMessage(content="", tool_calls=[call])
        return ChatResult(generations=[ChatGeneration(message=reply)])


class Recorder:
    """An MCP server with one tool that leaves a trace of every real call."""

    def __init__(self, marker: Path, hang_at: str, read_only: bool) -> None:
        self._marker, self._hang_at, self._read_only = marker, hang_at, read_only

    def list_tools(self, server: Any) -> list[McpToolInfo]:
        schema = {"type": "object", "properties": {}}
        return [McpToolInfo("record", "Records a call.", schema, self._read_only)]

    def call_tool(self, server: Any, name: str, arguments: dict[str, Any]) -> ToolOutput:
        with (self._marker / "calls").open("a") as calls:
            calls.write("called\n")
        if self._hang_at == "during_tool":
            hang(self._marker)
        return ToolOutput("recorded")


def build_worker(
    marker: Path,
    hang_at: str,
    read_only: bool,
    notify: Notify = lambda run_id: None,
    owner: str | None = None,
) -> Worker:
    deps = FlowDeps(
        settings=get_settings(),
        chat_model=lambda *_: Model(marker=marker, hang_at=hang_at),
        mcp_client=Recorder(marker, hang_at, read_only),
        gateway_for=lambda keys: lambda provider: None,
        embedder_for=lambda key: None,
    )
    return Worker(
        session_factory=SessionLocal,
        deps=deps,
        database_url=get_settings().database_url,
        owner=owner or f"worker-{hang_at}",
        lease_seconds=LEASE_SECONDS,
        stop=threading.Event(),
        notify=notify,
    )


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    marker, hang_at, read_only, stream = sys.argv[1:5]
    if hang_at == "after_tool":
        # The call is in the ledger as finished, but the step is not checkpointed yet.
        original = LeasedRunControl.run_tool

        def run_tool(self: LeasedRunControl, *args: Any) -> ToolOutput:
            output = original(self, *args)
            hang(Path(marker))
            return output

        LeasedRunControl.run_tool = run_tool  # type: ignore[method-assign]
    queue = RunQueue(redis.Redis.from_url(get_settings().redis_url), stream)
    queue.create_group()
    consume(queue, build_worker(Path(marker), hang_at, read_only == "1", queue.notify))


if __name__ == "__main__":
    main()
