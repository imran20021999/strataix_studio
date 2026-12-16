"""Compiles a flow into a LangGraph `StateGraph`.

State holds only strings and LangChain messages, so nothing secret reaches a
checkpoint: keys, headers and clients stay inside the step objects built for this execution.
An agent step is a `create_agent` subgraph, so each model call and tool call is its own
checkpointed step.
"""

import operator
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Annotated, Any, TypedDict

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, RemoveMessage
from langchain_core.runnables import RunnableLambda
from langchain_core.tools import BaseTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import REMOVE_ALL_MESSAGES, add_messages
from langgraph.graph.state import CompiledStateGraph

from ..tools import ToolOutput
from .control import ControlledCalls, RunControl
from .errors import FlowStepError
from .guard import StepGuard
from .spec import AgentNode, Flow, McpToolNode, Node, OutputNode
from .templates import render


class FlowState(TypedDict, total=False):
    input: str
    outputs: Annotated[dict[str, str], operator.or_]
    # The working conversation of the current agent step; emptied when the step ends.
    messages: Annotated[list[AnyMessage], add_messages]
    output: str


@dataclass(frozen=True)
class AgentStep:
    model: BaseChatModel
    system_prompt: str
    # LangChain tools, plus provider-hosted tool definitions as plain dicts.
    tools: Sequence[BaseTool | dict[str, Any]]


@dataclass(frozen=True)
class McpStep:
    """One `mcp_tool` node: how to call it, and whether calling it again is harmless."""

    tool_name: str
    call: Callable[[dict[str, Any]], ToolOutput]
    # Asked only when an earlier call was cut off, since answering means asking the server.
    read_only: Callable[[], bool]


def compile_flow(
    flow: Flow,
    agents: Mapping[str, AgentStep],
    mcp_steps: Mapping[str, McpStep],
    checkpointer: BaseCheckpointSaver[str],
    control: RunControl,
) -> CompiledStateGraph[FlowState]:
    builder = StateGraph(FlowState)
    previous: str = START
    for node in flow.ordered():
        # A prefix keeps node ids such as "input" from colliding with state keys.
        name = f"step.{node.id}"
        if isinstance(node, AgentNode):
            previous = _add_agent(builder, node, agents[node.id], previous, control)
            continue
        builder.add_node(name, RunnableLambda(_plain_step(node, mcp_steps, control)))
        builder.add_edge(previous, name)
        previous = name
    builder.add_edge(previous, END)
    return builder.compile(checkpointer=checkpointer)


def _plain_step(
    node: Node, mcp_steps: Mapping[str, McpStep], control: RunControl
) -> Callable[[FlowState], FlowState]:
    def step(state: FlowState) -> FlowState:
        control.node_started(node.id)
        update = run_node(state)
        control.node_finished(node.id, update["outputs"][node.id])
        return update

    def run_node(state: FlowState) -> FlowState:
        run_input, outputs = state["input"], state.get("outputs", {})
        if isinstance(node, McpToolNode):
            mcp = mcp_steps[node.id]
            arguments = render(node.config.arguments, run_input, outputs)
            result = control.run_tool(
                node.id,
                "node",
                mcp.tool_name,
                arguments,
                mcp.read_only,
                lambda: mcp.call(arguments),
            )
            if result.is_error:
                raise FlowStepError("TOOL_ERROR", f"Step {node.id} failed: {result.content}")
            return {"outputs": {node.id: result.content}}
        if isinstance(node, OutputNode):
            value = render(node.config.value, run_input, outputs)
            return {"output": value, "outputs": {node.id: value}}
        return {"outputs": {node.id: run_input}}

    return step


def _add_agent(
    builder: StateGraph[FlowState],
    node: AgentNode,
    step: AgentStep,
    previous: str,
    control: RunControl,
) -> str:
    """Three graph nodes: render the prompt, run the agent, keep its answer."""
    prepare, agent, collect = (f"step.{node.id}.{part}" for part in ("prompt", "agent", "answer"))

    def start(state: FlowState) -> FlowState:
        control.node_started(node.id)
        prompt = render(node.config.prompt, state["input"], state.get("outputs", {}))
        if not prompt.strip():
            raise FlowStepError("EMPTY_PROMPT", f"Step {node.id} has an empty prompt.")
        return {"messages": [HumanMessage(prompt)]}

    def finish(state: FlowState) -> FlowState:
        replies = [m for m in state["messages"] if isinstance(m, AIMessage)]
        output = "".join(str(reply.text) for reply in replies)
        control.node_finished(node.id, output)
        return {
            "outputs": {node.id: output},
            # Not a message itself: it tells the reducer to empty the list.
            "messages": [RemoveMessage(id=REMOVE_ALL_MESSAGES)],  # type: ignore[list-item]
        }

    builder.add_node(prepare, RunnableLambda(start))
    builder.add_node(
        agent,
        create_agent(
            step.model,
            tools=list(step.tools),
            system_prompt=step.system_prompt or None,
            middleware=[StepGuard(), ControlledCalls(control, node.id)],
        ),
    )
    builder.add_node(collect, RunnableLambda(finish))
    builder.add_edge(previous, prepare)
    builder.add_edge(prepare, agent)
    builder.add_edge(agent, collect)
    return collect
