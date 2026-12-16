"""Provider-hosted code interpreter: request shape, combination with search, progress events."""

from anthropic.types import (
    BashCodeExecutionToolResultBlock,
    ServerToolUseBlock,
    TextBlock,
)
from helpers import add_key, create_agent, signup_client
from test_live_runs import install_gateway, run_agent
from test_web_search import fake_anthropic  # noqa: F401  (pytest fixture)

from app.llm import (
    Completed,
    HostedToolEnd,
    HostedToolStart,
    ProviderContent,
    TextDelta,
    UserTurn,
    build_gateway,
)
from app.llm_hosted import anthropic_hosted_tools, code_summary
from app.providers import PROVIDER_BY_ID
from app.services.live_runs import hosted_tools_for

CODE = frozenset({"code_interpreter"})
RUN = ServerToolUseBlock.model_construct(
    type="server_tool_use",
    id="srvtoolu_c1",
    name="bash_code_execution",
    input={"command": "python -c 'print(6*7)'"},
)
OUTPUT = BashCodeExecutionToolResultBlock.model_construct(
    type="bash_code_execution_tool_result",
    tool_use_id="srvtoolu_c1",
    content={
        "type": "bash_code_execution_result",
        "stdout": "42\n",
        "stderr": "",
        "return_code": 0,
        "content": [],
    },
)
ANSWER = TextBlock.model_construct(type="text", text="It is 42.")


def test_code_execution_tool_definition():
    assert anthropic_hosted_tools("claude-opus-5-5", CODE) == [
        {"type": "code_execution_20260521", "name": "code_execution"}
    ]


def test_search_falls_back_to_basic_version_alongside_code():
    tools = anthropic_hosted_tools("claude-opus-5-5", frozenset({"web_search", "code_interpreter"}))
    assert [tool["type"] for tool in tools] == ["web_search_20250305", "code_execution_20260521"]


def test_code_summaries():
    assert code_summary({"return_code": 0, "stdout": "42\n", "stderr": ""}) == (
        True,
        "exit 0, 3 chars output",
    )
    assert code_summary({"return_code": 1, "stdout": "", "stderr": "boom"}) == (
        False,
        "exit 1, 4 chars output",
    )
    assert code_summary({"type": "x_error", "error_code": "execution_time_exceeded"}) == (
        False,
        "Code run failed (execution_time_exceeded)",
    )
    assert code_summary({"type": "text_editor_code_execution_create_result"}) == (
        True,
        "Wrote a file",
    )
    assert code_summary(None) == (False, "Code run failed")


def test_only_anthropic_hosts_the_code_interpreter():
    assert hosted_tools_for("anthropic", ["code_interpreter"]) == CODE
    assert hosted_tools_for("deepseek", ["code_interpreter"]) == frozenset()


def test_anthropic_runs_code_and_reports_progress(fake_anthropic):  # noqa: F811
    fake_anthropic["content"] = [RUN, OUTPUT, ANSWER]
    gateway = build_gateway(PROVIDER_BY_ID["anthropic"], "key")
    events = list(
        gateway.stream(
            model="claude-opus-5-5",
            system_prompt="",
            max_tokens=100,
            turns=[UserTurn("6 times 7?")],
            hosted_tools=CODE,
        )
    )

    assert fake_anthropic["params"]["tools"] == [
        {"type": "code_execution_20260521", "name": "code_execution"}
    ]
    assert events[:2] == [
        HostedToolStart("srvtoolu_c1", "code_interpreter", {"command": "python -c 'print(6*7)'"}),
        HostedToolEnd("srvtoolu_c1", "code_interpreter", True, "exit 0, 3 chars output"),
    ]
    content = next(event for event in events if isinstance(event, ProviderContent))
    assert [block["type"] for block in content.blocks] == [
        "server_tool_use",
        "bash_code_execution_tool_result",
        "text",
    ]


def test_run_asks_for_the_code_interpreter(app):
    gateway = install_gateway(app, rounds=[[TextDelta("Done."), Completed("end_turn")]])
    client = signup_client(app, "ci-run@example.com")
    add_key(client, "anthropic")
    agent = create_agent(client, tools=["code_interpreter", "web_search"])

    status, _, _ = run_agent(client, agent["id"])

    assert status == 200
    assert gateway.calls[0]["hosted_tools"] == {"code_interpreter", "web_search"}
