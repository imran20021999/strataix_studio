"""FastAPI exception handlers: one response envelope for every failure."""

import logging

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .errors import ApiError, error_body, field_message

logger = logging.getLogger("strataix.api")


async def api_error_handler(_request: Request, exc: ApiError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(exc.code, exc.message, exc.fields),
    )


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Login stays deliberately vague: shape errors are indistinguishable from bad credentials.
    if request.url.path == "/api/auth/login":
        return JSONResponse(
            status_code=401,
            content=error_body("UNAUTHENTICATED", "Sign in to continue."),
        )

    fields: dict[str, str] = {}
    for error in exc.errors():
        location = [part for part in error.get("loc", ()) if part != "body"]
        key = ".".join(str(part) for part in location) or "_"
        fields.setdefault(key, field_message(error.get("msg", "Invalid value")))
    return JSONResponse(
        status_code=400,
        content=error_body("VALIDATION_ERROR", "Check the highlighted fields.", fields),
    )


async def http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    if exc.status_code == 404:
        return JSONResponse(status_code=404, content=error_body("NOT_FOUND", "Route not found."))
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body("BAD_REQUEST", str(exc.detail)),
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content=error_body("INTERNAL_ERROR", "Something went wrong."),
    )
