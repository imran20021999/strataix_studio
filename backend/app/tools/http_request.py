"""HTTP tools. Calls only hosts on the server's allowlist and never follows redirects."""

from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

import httpx

from .registry import ToolDef, ToolOutput
from .url_guard import BLOCKED_MESSAGE, BlockedAddress, GuardedTransport

TIMEOUT_SECONDS = 10.0
MAX_BODY_BYTES = 8 * 1024

_DESCRIPTION = (
    "Fetch a URL with an HTTP GET request and return the status code and response body. "
    "Only https URLs on approved hosts can be fetched."
)
_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"url": {"type": "string", "description": "Full https URL to fetch."}},
    "required": ["url"],
    "additionalProperties": False,
}


def http_request_tool(allowed_hosts: frozenset[str]) -> ToolDef:
    """Build the tool bound to one allowlist."""

    def run(arguments: dict[str, Any]) -> ToolOutput:
        return fetch(arguments.get("url"), allowed_hosts)

    return ToolDef(
        name="http_request", description=_DESCRIPTION, input_schema=_SCHEMA, run=run, read_only=True
    )


def _client() -> httpx.Client:
    """A client that never follows redirects and only reaches public addresses.

    Tests replace this factory.
    """
    return httpx.Client(
        timeout=TIMEOUT_SECONDS, follow_redirects=False, transport=GuardedTransport()
    )


def fetch(
    url: object,
    allowed_hosts: frozenset[str],
    *,
    method: str = "GET",
    headers: Mapping[str, str] | None = None,
    body: bytes | None = None,
) -> ToolOutput:
    if not isinstance(url, str):
        return _blocked("The url must be a string.")
    problem = url_problem(url, allowed_hosts)
    if problem is not None:
        return _blocked(problem)
    try:
        with _client() as client:
            response = client.request(method, url, headers=dict(headers or {}), content=body)
    except BlockedAddress:
        return _blocked(BLOCKED_MESSAGE)
    except httpx.TimeoutException:
        return ToolOutput("The request timed out.", is_error=True, summary="Timed out")
    except httpx.HTTPError:
        return ToolOutput("The request failed.", is_error=True, summary="Request failed")

    text, truncated = _clip(response.content)
    note = "\n[Response truncated]" if truncated else ""
    return ToolOutput(
        content=f"HTTP {response.status_code}\n{text}{note}",
        is_error=response.status_code >= 400,
        summary=f"HTTP {response.status_code}",
    )


class PageError(Exception):
    """A page could not be fetched. The message is safe to show the user."""


def fetch_page(url: str, allowed_hosts: frozenset[str], max_bytes: int) -> bytes:
    """GET a page under the allowlist rules, refusing anything larger than `max_bytes`."""
    problem = url_problem(url, allowed_hosts)
    if problem is not None:
        raise PageError(problem)
    data = bytearray()
    try:
        with _client() as client, client.stream("GET", url) as response:
            if response.status_code >= 300:
                raise PageError(f"The page returned HTTP {response.status_code}.")
            for part in response.iter_bytes():
                data.extend(part)
                if len(data) > max_bytes:
                    raise PageError("The page is too large.")
    except BlockedAddress:
        raise PageError(BLOCKED_MESSAGE) from None
    except httpx.TimeoutException:
        raise PageError("The request timed out.") from None
    except httpx.HTTPError:
        raise PageError("The page could not be fetched.") from None
    return bytes(data)


def _blocked(message: str) -> ToolOutput:
    return ToolOutput(message, is_error=True, summary="Blocked")


def url_problem(url: str, allowed_hosts: frozenset[str]) -> str | None:
    """Return why a URL may not be fetched, or None when it is allowed."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return "The URL is not valid."
    if parts.scheme != "https":
        return "Only https URLs can be fetched."
    if parts.username or parts.password:
        return "URLs must not contain credentials."
    host = (parts.hostname or "").lower()
    if host not in allowed_hosts:
        return f"Host {host or '(none)'} is not on the server's allowlist."
    return None


def _clip(raw: bytes) -> tuple[str, bool]:
    """Cap the body so one response cannot flood the model's context."""
    truncated = len(raw) > MAX_BODY_BYTES
    return raw[:MAX_BODY_BYTES].decode("utf-8", errors="replace"), truncated
