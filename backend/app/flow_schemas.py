"""Request and response shapes for publishing and running flows (camelCase on the wire)."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import Field

from .schemas import CamelModel


class PublishRequest(CamelModel):
    # The flow document of doc/spec.md section 5; the engine validates it.
    flow: dict[str, Any]


class FlowVersionOut(CamelModel):
    id: UUID
    version: int
    created_at: datetime


class FlowVersionEnvelope(CamelModel):
    version: FlowVersionOut


class StartRunRequest(CamelModel):
    input: str = Field(min_length=1, max_length=20_000)
    # Which published version to run; the latest when left out.
    version: int | None = Field(default=None, ge=1)


class FlowRunOut(CamelModel):
    id: UUID
    flow_version_id: UUID
    status: str
    input: str
    output: str | None
    error: str | None
    tokens_in: int
    tokens_out: int
    cancel_requested: bool
    created_at: datetime
    updated_at: datetime


class FlowRunEnvelope(CamelModel):
    run: FlowRunOut


class FlowRunItem(FlowRunOut):
    """A run in a flow's history, with the number of the version it ran."""

    version: int


class FlowRunList(CamelModel):
    runs: list[FlowRunItem]
    next_cursor: str | None = None


class PublishedFlow(CamelModel):
    """The latest published version and its flow document; both null before the first publish."""

    version: FlowVersionOut | None
    flow: dict[str, Any] | None
