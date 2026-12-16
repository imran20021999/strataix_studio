"""Provider-hosted tools (web search, code interpreter): request definitions and summaries.

Pure helpers for `app.llm`, kept apart so the gateway module stays small. No SDK imports:
blocks arrive here already converted to plain dicts.
"""

import re
from typing import Any

WEB_SEARCH = "web_search"
CODE_INTERPRETER = "code_interpreter"
HOSTED_TOOL_IDS = frozenset({WEB_SEARCH, CODE_INTERPRETER})

# The provider's code execution tool: a sandboxed container on the provider's side.
CODE_EXECUTION_TYPE = "code_execution_20260521"

# Server tool names that are the code interpreter at work, shown to users under one name.
_CODE_SERVER_TOOLS = frozenset(
    {"code_execution", "bash_code_execution", "text_editor_code_execution"}
)
_CODE_RESULT_TYPES = frozenset(
    {
        "bash_code_execution_tool_result",
        "text_editor_code_execution_tool_result",
        "code_execution_tool_result",
    }
)

# Searches the model may run in one request. Keeps cost and latency bounded.
WEB_SEARCH_MAX_USES = 5

# Models that take the dynamic-filtering variant; everything else gets the basic one.
_DYNAMIC_FILTERING = re.compile(
    r"^claude-(fable|mythos|opus-5|opus-4-[678]|sonnet-5|sonnet-4-6)(?![0-9])"
)

# Content block types the server runs itself. A response containing any of them must be
# replayed verbatim on the next request.
SERVER_BLOCK_TYPES = frozenset({"server_tool_use", "web_search_tool_result"}) | _CODE_RESULT_TYPES


def web_search_type(model: str) -> str:
    """The newest web search tool version the model accepts."""
    if _DYNAMIC_FILTERING.match(model):
        return "web_search_20260209"
    return "web_search_20250305"


def anthropic_hosted_tools(model: str, hosted: frozenset[str]) -> list[dict[str, Any]]:
    """Server tool definitions for the requested hosted tools.

    The dynamic-filtering web search runs code internally; declaring code execution next to it
    opens a second sandbox that confuses the model, so with both on search uses the basic version.
    """
    tools: list[dict[str, Any]] = []
    code = CODE_INTERPRETER in hosted
    if WEB_SEARCH in hosted:
        version = "web_search_20250305" if code else web_search_type(model)
        tools.append({"type": version, "name": WEB_SEARCH, "max_uses": WEB_SEARCH_MAX_USES})
    if code:
        tools.append({"type": CODE_EXECUTION_TYPE, "name": "code_execution"})
    return tools


def hosted_tool_name(server_name: str) -> str:
    """The tool id users chose for a server tool call (`bash_code_execution` → code interpreter)."""
    return CODE_INTERPRETER if server_name in _CODE_SERVER_TOOLS else server_name


def is_code_result(block_type: str) -> bool:
    """Whether a content block is the result of a code interpreter call."""
    return block_type in _CODE_RESULT_TYPES


def search_summary(content: Any) -> tuple[bool, str]:
    """`(ok, summary)` for a web search result. Errors come back as an object, not a list."""
    if isinstance(content, list):
        count = len(content)
        return True, f"{count} result{'' if count == 1 else 's'}"
    code = content.get("error_code") if isinstance(content, dict) else None
    return False, f"Search failed ({code})" if code else "Search failed"


def code_summary(content: Any) -> tuple[bool, str]:
    """`(ok, summary)` for a code interpreter result: exit code and output size, or the error."""
    if not isinstance(content, dict):
        return False, "Code run failed"
    code = content.get("error_code")
    if code:
        return False, f"Code run failed ({code})"
    if "return_code" in content:
        exit_code = content.get("return_code")
        size = len(str(content.get("stdout") or "")) + len(str(content.get("stderr") or ""))
        return exit_code == 0, f"exit {exit_code}, {size} chars output"
    return True, _FILE_ACTIONS.get(str(content.get("type", "")), "File operation")


_FILE_ACTIONS = {
    "text_editor_code_execution_view_result": "Viewed a file",
    "text_editor_code_execution_create_result": "Wrote a file",
    "text_editor_code_execution_str_replace_result": "Edited a file",
}
