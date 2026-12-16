"""Who may do what in a workspace. Framework-free; the routes enforce it."""

from enum import StrEnum


class Role(StrEnum):
    OWNER = "owner"
    MEMBER = "member"
    VIEWER = "viewer"


class Action(StrEnum):
    BUILD = "build"  # create, edit, delete and publish agents, flows, tools and knowledge
    MANAGE = "manage"  # connections, members, invites


_ALLOWED: dict[Action, frozenset[Role]] = {
    Action.BUILD: frozenset({Role.OWNER, Role.MEMBER}),
    Action.MANAGE: frozenset({Role.OWNER}),
}


def can(role: str, action: Action) -> bool:
    """Reading, and starting or cancelling runs, need no action: every role may."""
    try:
        return Role(role) in _ALLOWED[action]
    except ValueError:
        return False
