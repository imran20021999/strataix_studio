"""Roles: what an owner, a member and a viewer may do, and that no write route forgets to ask."""

from fastapi.routing import APIRoute

from app.deps import require_builder, require_manager
from app.services.permissions import Action, Role, can

WRITE = {"POST", "PUT", "PATCH", "DELETE"}
# Write routes that any signed-in role may use, or that need no session at all.
OPEN_TO_ALL_ROLES = {
    ("POST", "/api/auth/signup"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/logout"),
    ("POST", "/api/agents/{agent_id}/run"),
    ("POST", "/api/flows/{workflow_id}/runs"),
    ("POST", "/api/runs/{run_id}/cancel"),
    ("POST", "/api/invite-links/{token}/accept"),
    ("POST", "/api/account/password"),
    ("POST", "/api/account/sessions/revoke-others"),
}


def required_actions(route: APIRoute) -> set[Action]:
    found: set[Action] = set()
    stack = [route.dependant]
    while stack:
        node = stack.pop()
        action = getattr(node.call, "required_action", None)
        if action is not None:
            found.add(action)
        stack.extend(node.dependencies)
    return found


def test_every_write_route_asks_for_a_role(app):
    missing = []
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        for method in route.methods & WRITE:
            if (method, route.path) in OPEN_TO_ALL_ROLES:
                continue
            if not required_actions(route):
                missing.append(f"{method} {route.path}")
    assert missing == []


def test_the_gates_are_the_two_actions():
    assert require_builder.required_action == Action.BUILD
    assert require_manager.required_action == Action.MANAGE


def test_the_permission_table():
    assert [can(role, Action.BUILD) for role in Role] == [True, True, False]
    assert [can(role, Action.MANAGE) for role in Role] == [True, False, False]
    assert not can("nonsense", Action.BUILD)
