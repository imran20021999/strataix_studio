"""Agent business rules: ownership, defaults, updates."""

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy.orm import Session

from ..errors import ApiError
from ..models import Agent, User
from ..pagination import DEFAULT_LIMIT, build_page, decode_cursor
from ..providers import provider_for_model
from ..repositories import agents as agents_repo
from ..schemas import AgentCreate, AgentUpdate
from . import custom_tools as custom_tools_service
from .common import parse_uuid, transaction


def list_agents(
    db: Session, user: User, limit: int = DEFAULT_LIMIT, cursor: str | None = None
) -> tuple[list[Agent], str | None]:
    rows = agents_repo.list_all(db, limit=limit, cursor=decode_cursor(cursor) if cursor else None)
    return build_page(rows, limit, lambda agent: (agent.updated_at, agent.id))


def get_agent(db: Session, user: User, agent_id: str) -> Agent:
    agent = agents_repo.get(db, parse_uuid(agent_id))
    if agent is None:
        raise ApiError(404, "NOT_FOUND", "Not found.")
    return agent


def create_agent(db: Session, user: User, body: AgentCreate) -> Agent:
    custom_tools_service.check_refs(db, user, body.tools)
    agent = Agent(
        id=uuid4(),
        user_id=user.id,
        name=body.name,
        description=body.description,
        provider=body.provider or provider_for_model(body.model),
        model=body.model,
        system_prompt=body.system_prompt,
        temperature=body.temperature,
        max_tokens=body.max_tokens,
        tools=list(body.tools),
    )
    with transaction(db):
        return agents_repo.create(db, agent)


def update_agent(db: Session, user: User, agent_id: str, body: AgentUpdate) -> Agent:
    agent = get_agent(db, user, agent_id)
    if body.version != agent.version:
        raise ApiError(
            409, "VERSION_CONFLICT", "This agent was changed elsewhere. Reload and try again."
        )
    if body.tools is not None:
        custom_tools_service.check_refs(db, user, body.tools)
    for field, value in body.model_dump(exclude_unset=True, exclude={"version"}).items():
        setattr(agent, field, value)
    if body.model is not None and body.provider is None:
        agent.provider = provider_for_model(body.model)
    agent.version += 1
    agent.updated_at = datetime.now(UTC)
    with transaction(db):
        return agents_repo.save(db, agent)


def delete_agent(db: Session, user: User, agent_id: str) -> None:
    agent = get_agent(db, user, agent_id)
    with transaction(db):
        agents_repo.delete(db, agent)
