from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import redis
from fastapi import APIRouter, Depends, FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import Settings, get_settings
from .crypto import load_box
from .db import SessionLocal, get_db
from .error_handlers import (
    api_error_handler,
    http_exception_handler,
    unhandled_exception_handler,
    validation_error_handler,
)
from .errors import ApiError
from .middleware import OriginMiddleware, RateLimitMiddleware, SecurityHeadersMiddleware
from .routes import (
    account,
    agents,
    auth,
    connections,
    flows,
    knowledge,
    members,
    providers,
    run_events,
    tools,
    workflows,
    workspace,
)
from .services.knowledge import recover_interrupted


@asynccontextmanager
async def _lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Indexing runs in-process, so anything still pending after a restart will never finish.
    with SessionLocal() as db:
        recover_interrupted(db)
    yield


def _limiter_store(settings: Settings) -> redis.Redis:
    """Short timeouts: the limiter fails open, so it must not make requests wait."""
    return redis.Redis.from_url(settings.redis_url, socket_timeout=0.5, socket_connect_timeout=0.5)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    # Fail at start, not on the first saved secret.
    load_box(settings.master_encryption_key)

    app = FastAPI(
        lifespan=_lifespan,
        title="Strataix API",
        version="0.1.0",
        docs_url="/api/docs" if settings.enable_docs else None,
        redoc_url="/api/redoc" if settings.enable_docs else None,
        openapi_url="/api/openapi.json" if settings.enable_docs else None,
    )

    app.add_middleware(
        RateLimitMiddleware,
        store=_limiter_store(settings) if settings.rate_limit_enabled else None,
        enabled=settings.rate_limit_enabled,
    )
    app.add_middleware(OriginMiddleware, app_origin=settings.app_origin)
    app.add_middleware(SecurityHeadersMiddleware)

    # Handlers accept specific exception types; Starlette's annotation is `Exception`.
    app.add_exception_handler(ApiError, api_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, unhandled_exception_handler)

    api = APIRouter(prefix="/api")
    api.include_router(auth.router)
    api.include_router(agents.router)
    api.include_router(workflows.router)
    api.include_router(tools.router)
    api.include_router(knowledge.router)
    api.include_router(providers.router)
    api.include_router(connections.router)
    api.include_router(account.router)
    api.include_router(workspace.router)
    api.include_router(members.router)
    api.include_router(flows.router)
    api.include_router(run_events.router)

    @api.get("/health", response_model=None)
    def health(db: Session = Depends(get_db)) -> JSONResponse | dict[str, bool]:
        try:
            db.execute(text("select 1"))
        except Exception:
            return JSONResponse(status_code=503, content={"ok": False, "db": False})
        return {"ok": True, "db": True}

    app.include_router(api)
    return app


app = create_app()
