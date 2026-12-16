"""Application errors and the shared error envelope.

Framework-free: services import this module, so it must not import FastAPI/Starlette.
HTTP response handlers live in error_handlers.py.
"""

from typing import Any


class ApiError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        fields: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.fields = fields


def error_body(code: str, message: str, fields: dict[str, str] | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"error": {"code": code, "message": message}}
    if fields:
        body["error"]["fields"] = fields
    return body


def field_message(message: str) -> str:
    """Strip Pydantic's 'Value error, ' prefix for user-facing messages."""
    prefix = "Value error, "
    return message[len(prefix) :] if message.startswith(prefix) else message
