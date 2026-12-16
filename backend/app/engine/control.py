"""What the engine asks of whoever executes a run: limits, cancellation and the tool ledger.

The implementation lives in `services/run_control.py`; the engine itself has no database.
"""

from collections.abc import Callable
from typing import Any, Protocol

from langchain.agents.middleware import AgentMiddleware
from langchain.agents.middleware.types import ModelRequest, ModelResponse, ToolCallRequest
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.types import Command

from ..tools import ToolOutput


class RunControl(Protocol):
    def before_model(self) -> None:
        """Raise when the run may not make another model call."""

    def after_model(self, node_id: str, text: str, tokens_in: int, tokens_out: int) -> None: ...

    def node_started(self, node_id: str) -> None: ...

    def node_finished(self, node_id: str, output: str) -> None: ...

    def run_tool(
        self,
        node_id: str,
        call_id: str,
        tool_name: str,
        arguments: dict[str, Any],
        read_only: Callable[[], bool],
        execute: Callable[[], ToolOutput],
    ) -> ToolOutput:
        """Execute a tool call once: a finished call returns its stored result instead."""


class ControlledCalls(AgentMiddleware):
    """Puts every model and tool call of one agent step under the run's control."""

    def __init__(self, control: RunControl, node_id: str) -> None:
        super().__init__()
        self._control = control
        self._node_id = node_id

    def wrap_model_call(
        self, request: ModelRequest[Any], handler: Callable[[ModelRequest[Any]], ModelResponse[Any]]
    ) -> ModelResponse[Any]:
        self._control.before_model()
        response = handler(request)
        for message in response.result:
            if isinstance(message, AIMessage):
                usage = message.usage_metadata
                self._control.after_model(
                    self._node_id,
                    str(message.text),
                    usage["input_tokens"] if usage else 0,
                    usage["output_tokens"] if usage else 0,
                )
        return response

    def wrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], ToolMessage | Command[Any]],
    ) -> ToolMessage | Command[Any]:
        tool = request.tool
        if tool is None:
            return handler(request)  # an unknown name: nothing runs
        call = request.tool_call
        # Which model turn asked, plus its call id: both come from the checkpoint.
        turn = sum(isinstance(m, AIMessage) for m in request.state["messages"])

        def execute() -> ToolOutput:
            message = handler(request)
            assert isinstance(message, ToolMessage)  # our tools never return commands
            return ToolOutput(str(message.content), is_error=message.status == "error")

        output = self._control.run_tool(
            self._node_id,
            f"{turn}:{call['id']}",
            call["name"],
            call["args"],
            lambda: bool((tool.metadata or {}).get("read_only")),
            execute,
        )
        return ToolMessage(
            content=output.content,
            tool_call_id=call["id"],
            name=call["name"],
            status="error" if output.is_error else "success",
        )
