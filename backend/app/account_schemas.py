"""Request and response shapes for the account and the workspace."""

from pydantic import BaseModel, Field, field_validator, model_validator

from .schemas import CamelModel


class PasswordChange(CamelModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=8, max_length=200)

    @model_validator(mode="after")
    def must_differ(self) -> "PasswordChange":
        if self.new_password == self.current_password:
            raise ValueError("Choose a password you have not used just now")
        return self


class RunLimits(CamelModel):
    steps: int
    seconds: int
    tokens: int


class WorkspaceOut(CamelModel):
    name: str
    max_concurrent_runs: int
    member_count: int
    limits: RunLimits


class WorkspaceEnvelope(BaseModel):
    workspace: WorkspaceOut


class WorkspacePatch(CamelModel):
    name: str = Field(max_length=200)

    @field_validator("name")
    @classmethod
    def clean(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed or len(trimmed) > 120:
            raise ValueError("Use 1 to 120 characters")
        return trimmed
