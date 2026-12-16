"""Facts about the tool call in progress that a tool's own arguments do not carry."""

from contextvars import ContextVar

# Set by the flow engine around a call, so a request that changes something can be repeated safely.
idempotency_key: ContextVar[str | None] = ContextVar("idempotency_key", default=None)
