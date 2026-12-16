"""Request and response shapes for members and invitations."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from .schemas import EMAIL_RE, CamelModel

InviteRole = Literal["member", "viewer"]
AnyRole = Literal["owner", "member", "viewer"]


class MemberOut(CamelModel):
    id: UUID
    email: str
    role: AnyRole
    created_at: datetime


class MemberList(BaseModel):
    members: list[MemberOut]


class RolePatch(CamelModel):
    role: AnyRole


class InviteCreate(CamelModel):
    email: str = Field(max_length=254)
    role: InviteRole

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not EMAIL_RE.match(normalized):
            raise ValueError("Enter a valid email")
        return normalized


class InviteOut(CamelModel):
    id: UUID
    email: str
    role: InviteRole
    created_at: datetime
    expires_at: datetime


class InviteCreated(InviteOut):
    """Only the creation response carries the token; it is not stored."""

    token: str


class InviteList(BaseModel):
    invites: list[InviteOut]


class InviteCreatedEnvelope(BaseModel):
    invite: InviteCreated


class InvitePreview(CamelModel):
    email: str
    role: InviteRole
    workspace_name: str


class InvitePreviewEnvelope(BaseModel):
    invite: InvitePreview


class AcceptInvite(BaseModel):
    password: str = Field(min_length=8, max_length=200)
