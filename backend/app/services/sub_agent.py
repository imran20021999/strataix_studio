"""Runs one of the user's agents as a tool for another agent's live run.

The sub-agent answers a single task with its own provider, model and prompt. It gets no tools,
so agents can never call each other in a chain, and its reply is capped.
"""

from collections.abc import Callable
from uuid import UUID

from sqlalchemy.orm import Session

from ..llm import Completed, ModelError, ModelGateway, TextDelta, UserTurn
from ..repositories import agents as agents_repo
from ..tools import SubAgentError

MAX_REPLY_TOKENS = 2048
MAX_REPLY_CHARS = 8000

GatewayFor = Callable[[str], ModelGateway | None]


def run_sub_agent(
    session_factory: Callable[[], Session],
    gateway_for: GatewayFor,
    *,
    user_id: str,
    agent_id: str,
    task: str,
) -> str:
    """Return the sub-agent's reply, or raise `SubAgentError` with a safe message."""
    provider, model, system_prompt, max_tokens = _load(session_factory, agent_id)
    gateway = gateway_for(provider)
    if gateway is None:
        raise SubAgentError("The other agent's provider has no key in Connections.")
    texts: list[str] = []
    refused = False
    try:
        for event in gateway.stream(
            model=model,
            system_prompt=system_prompt,
            max_tokens=min(max_tokens, MAX_REPLY_TOKENS),
            turns=[UserTurn(task)],
            tools=(),
        ):
            if isinstance(event, TextDelta):
                texts.append(event.text)
            elif isinstance(event, Completed) and event.stop_reason == "refusal":
                refused = True
    except ModelError as exc:
        raise SubAgentError(f"The other agent failed: {exc.message}") from None
    if refused:
        raise SubAgentError("The other agent declined this request.")
    reply = "".join(texts).strip()
    if not reply:
        raise SubAgentError("The other agent returned no answer.")
    return reply[:MAX_REPLY_CHARS]


def _load(session_factory: Callable[[], Session], agent_id: str) -> tuple[str, str, str, int]:
    # The request's session is closed while streaming, so this opens its own.
    db = session_factory()
    try:
        try:
            agent = agents_repo.get(db, UUID(agent_id))
        except ValueError:
            agent = None
        if agent is None:
            raise SubAgentError("The other agent no longer exists.")
        return agent.provider, agent.model, agent.system_prompt, agent.max_tokens
    finally:
        db.close()
