"""Server-side tools an agent may call during a live run.

The model only ever sees the names and schemas defined here. Execution stays on the server, and
a tool's output goes back to the model as a tool result.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .custom_http import CustomHttpSpec

logger = logging.getLogger(__name__)

# Rounds that may run tools in one agent run. One more model round is allowed to answer.
MAX_TOOL_ROUNDS = 5


@dataclass(frozen=True)
class ToolOutput:
    """What a tool returns. `summary` is a short label for the run panel, never the full body."""

    content: str
    is_error: bool = False
    summary: str = ""


@dataclass(frozen=True)
class ToolDef:
    """One tool: the name and schema the model sees, and the server-side function behind it."""

    name: str
    description: str
    input_schema: dict[str, Any]
    run: Callable[[dict[str, Any]], ToolOutput]
    # Changes nothing outside, so an interrupted call may safely be made again.
    read_only: bool = False


class ToolSet:
    """The tools one run may use, keyed by the name the model sees."""

    def __init__(self, definitions: Sequence[ToolDef] = ()) -> None:
        self._by_name = {definition.name: definition for definition in definitions}

    @property
    def definitions(self) -> list[ToolDef]:
        return list(self._by_name.values())

    def run(self, name: str, arguments: dict[str, Any]) -> ToolOutput:
        """Run a tool the model requested. Failures become error results, never crashes."""
        definition = self._by_name.get(name)
        if definition is None:
            return ToolOutput(f"Unknown tool: {name}", is_error=True, summary="Unknown tool")
        try:
            return definition.run(arguments)
        except Exception:
            logger.exception("Tool %s failed", name)
            return ToolOutput("The tool failed unexpectedly.", is_error=True, summary="Tool failed")


EMPTY_TOOLS = ToolSet()


def build_tool_set(
    tool_ids: Sequence[str],
    http_allowed_hosts: frozenset[str],
    custom_tools: Sequence[CustomHttpSpec] = (),
) -> ToolSet:
    """Keep only the requested tools this server can actually run.

    Nothing HTTP-based is offered when the allowlist is empty, so the model never sees a tool
    that would be refused on every call.
    """
    from .custom_http import custom_http_tool
    from .http_request import http_request_tool

    definitions: list[ToolDef] = []
    if not http_allowed_hosts:
        return ToolSet(definitions)
    if "http_request" in tool_ids:
        definitions.append(http_request_tool(http_allowed_hosts))
    for spec in custom_tools:
        if spec.ref in tool_ids:
            definitions.append(custom_http_tool(spec, http_allowed_hosts))
    return ToolSet(definitions)
