import logging
import time
from typing import Any, Protocol

from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

from .errors import error_body

logger = logging.getLogger(__name__)

WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
AUTH_PATHS = {
    "/api/auth/login",
    "/api/auth/signup",
    "/api/account/password",
    "/api/account/sessions/revoke-others",
}
WINDOW_SECONDS = 60
GLOBAL_LIMIT = 120
AUTH_LIMIT = 10
RUN_LIMIT = 20


def _starts_run(path: str) -> bool:
    return path.startswith("/api/flows/") and path.endswith("/runs")


class OriginMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, app_origin: str) -> None:
        super().__init__(app)
        self.app_origin = app_origin

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.method in WRITE_METHODS:
            origin = request.headers.get("origin")
            if origin and origin != self.app_origin:
                return JSONResponse(
                    status_code=403,
                    content=error_body("FORBIDDEN_ORIGIN", "This origin is not allowed."),
                )
        return await call_next(request)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        if request.url.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store"
        return response


class CounterStore(Protocol):
    """The Redis commands the limiter uses, so tests can fake them."""

    def pipeline(self) -> Any: ...


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Fixed-window limits kept in Redis, so every API instance shares one count per client.

    If Redis cannot be reached the request is let through (and the failure logged): a cache
    outage must not take the API down.
    """

    def __init__(self, app: ASGIApp, store: CounterStore | None, enabled: bool = True) -> None:
        super().__init__(app)
        self.enabled = enabled and store is not None
        self._store = store

    def _allow(self, key: str, limit: int) -> bool:
        assert self._store is not None
        window = int(time.time() // WINDOW_SECONDS)
        name = f"studio:ratelimit:{key}:{window}"
        try:
            pipe = self._store.pipeline()
            pipe.incr(name)
            pipe.expire(name, WINDOW_SECONDS * 2)
            count = int(pipe.execute()[0])
        except Exception:
            logger.warning("The rate limiter could not reach Redis", exc_info=True)
            return True
        return count <= limit

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if not self.enabled:
            return await call_next(request)

        path = request.url.path
        if path.startswith("/api"):
            client = request.client.host if request.client else "unknown"
            if path in AUTH_PATHS or path.startswith("/api/invite-links/"):
                key, limit = f"{client}:auth", AUTH_LIMIT
            elif request.method == "POST" and _starts_run(path):
                key, limit = f"{client}:runs", RUN_LIMIT
            else:
                key, limit = f"{client}:global", GLOBAL_LIMIT
            if not await run_in_threadpool(self._allow, key, limit):
                return JSONResponse(
                    status_code=429,
                    content=error_body("RATE_LIMITED", "Too many requests. Try again in a minute."),
                    headers={"Retry-After": str(WINDOW_SECONDS)},
                )
        return await call_next(request)
