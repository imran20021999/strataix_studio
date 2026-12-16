"""Offers the app's server-side tools (`app.tools`) to a LangChain agent."""

from typing import Any

from langchain_core.tools import BaseTool, StructuredTool, ToolException

from ..tools import ToolDef, ToolSet


def as_langchain_tools(tool_set: ToolSet) -> list[BaseTool]:
    return [_wrap(tool_set, definition) for definition in tool_set.definitions]


def _wrap(tool_set: ToolSet, definition: ToolDef) -> BaseTool:
    def run(**arguments: Any) -> str:
        output = tool_set.run(definition.name, arguments)
        if output.is_error:
            # Becomes an error result the model can read, not a failed run.
            raise ToolException(output.content)
        return output.content

    return StructuredTool(
        name=definition.name,
        description=definition.description,
        args_schema=definition.input_schema,
        func=run,
        handle_tool_error=True,
        metadata={"read_only": definition.read_only},
    )
