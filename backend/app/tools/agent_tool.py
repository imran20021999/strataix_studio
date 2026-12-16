"""Agent-as-tool: the model hands a task to another of the user's agents and gets its reply."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .registry import ToolDef, ToolOutput

_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "task": {
            "type": "string",
            "description": "Everything the other agent needs: it sees only this text.",
        }
    },
    "required": ["task"],
    "additionalProperties": False,
}


class SubAgentError(Exception):
    """The other agent could not answer. The message is safe to show the model."""


@dataclass(frozen=True)
class AgentSpec:
    """A saved agent tool, detached from the database for use during a run."""

    id: str
    name: str
    description: str
    user_id: str
    agent_id: str

    @property
    def ref(self) -> str:
        return f"custom:{self.id}"


# Runs the target agent on a task and returns its reply text.
CallAgentFn = Callable[[str], str]


def agent_tool(spec: AgentSpec, call: CallAgentFn) -> ToolDef:
    def run(arguments: dict[str, Any]) -> ToolOutput:
        task = arguments.get("task")
        if not isinstance(task, str) or not task.strip():
            return ToolOutput("The task must be text.", is_error=True, summary="Missing input")
        try:
            reply = call(task.strip())
        except SubAgentError as exc:
            return ToolOutput(str(exc), is_error=True, summary="Agent unavailable")
        return ToolOutput(reply, summary=f"{len(reply)} characters")

    return ToolDef(
        name=spec.name,
        description=f"{spec.description} Delegates a task to another agent and returns its reply.",
        input_schema=_SCHEMA,
        run=run,
        read_only=True,
    )
