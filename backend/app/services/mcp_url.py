"""Shape check for MCP server URLs; the host allowlist is enforced when one is contacted."""

from urllib.parse import urlsplit

from ..tools.url_guard import literal_host_problem


def server_url_problem(server_url: str) -> str | None:
    if not server_url:
        return "Enter the server URL."
    try:
        parts = urlsplit(server_url)
    except ValueError:
        return "The URL is not valid."
    if parts.scheme != "https" or not parts.hostname:
        return "Use a full https URL."
    if parts.username or parts.password:
        return "Put credentials in a header, not the URL."
    return literal_host_problem(parts.hostname)
