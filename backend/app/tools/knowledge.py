"""Knowledge base search tool: the model sends a query and gets back the closest passages."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from .registry import ToolDef, ToolOutput

RESULT_COUNT = 5

_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "query": {"type": "string", "description": "What to look for, in natural language."}
    },
    "required": ["query"],
    "additionalProperties": False,
}


@dataclass(frozen=True)
class KnowledgeSpec:
    """A saved knowledge tool, detached from the database for use during a run."""

    id: str
    name: str
    description: str

    @property
    def ref(self) -> str:
        return f"custom:{self.id}"


# (document name, passage) pairs, nearest first.
SearchFn = Callable[[str], Sequence[tuple[str, str]]]


def knowledge_tool(spec: KnowledgeSpec, search: SearchFn) -> ToolDef:
    def run(arguments: dict[str, Any]) -> ToolOutput:
        query = arguments.get("query")
        if not isinstance(query, str) or not query.strip():
            return ToolOutput("The query must be text.", is_error=True, summary="Missing input")
        passages = search(query.strip())
        if not passages:
            return ToolOutput("No matching passages were found.", summary="No matches")
        content = "\n\n".join(
            f"[{number}] {name}\n{text}" for number, (name, text) in enumerate(passages, start=1)
        )
        return ToolOutput(content, summary=f"{len(passages)} passages")

    return ToolDef(
        name=spec.name,
        description=f"{spec.description} Searches uploaded documents; returns the best passages.",
        input_schema=_SCHEMA,
        run=run,
        read_only=True,
    )
