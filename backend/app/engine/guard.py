"""The rules test runs apply to a model round, applied to a flow's agent step."""

from typing import Any

from langchain.agents.middleware import AgentMiddleware, AgentState, hook_config
from langchain_core.messages import AIMessage
from langgraph.runtime import Runtime

from ..tools import MAX_TOOL_ROUNDS
from .errors import FlowStepError


class StepGuard(AgentMiddleware):
    """Fails on refusals and endless tool use, and resumes a provider's paused turn.

    The round count comes from the checkpointed messages, so it survives a resumed run.
    """

    @hook_config(can_jump_to=["model"])
    def after_model(self, state: AgentState, runtime: Runtime) -> dict[str, Any] | None:
        messages = state["messages"]
        reply = messages[-1]
        if not isinstance(reply, AIMessage):
            return None
        refusal = _refusal(reply)
        if refusal is not None:
            raise FlowStepError("MODEL_REFUSAL", refusal)
        paused = reply.response_metadata.get("stop_reason") == "pause_turn"
        if not reply.tool_calls:
            if reply.invalid_tool_calls:
                raise FlowStepError("MODEL_ERROR", "The model sent an unreadable tool call.")
            if not paused:
                return None
        if sum(isinstance(message, AIMessage) for message in messages) > MAX_TOOL_ROUNDS:
            raise FlowStepError("TOOL_LOOP_LIMIT", "The agent used too many tool calls in one run.")
        # A paused turn resumes when its content is sent back unchanged.
        return {"jump_to": "model"} if paused and not reply.tool_calls else None


def _refusal(reply: AIMessage) -> str | None:
    metadata = reply.response_metadata
    refused = (
        metadata.get("stop_reason") == "refusal"
        or metadata.get("finish_reason") == "content_filter"
        or bool(reply.additional_kwargs.get("refusal"))
    )
    if not refused:
        return None
    details = metadata.get("stop_details")
    category = details.get("category") if isinstance(details, dict) else None
    if metadata.get("finish_reason") == "content_filter":
        category = "content_filter"
    message = "The model declined this request."
    return f"{message} ({category})" if category else message
