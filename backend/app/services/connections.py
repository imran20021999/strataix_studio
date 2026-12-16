"""Connection rules: one model key per provider and saved MCP servers, secrets write-only."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..errors import ApiError
from ..models import Connection, User
from ..pagination import build_page, decode_cursor
from ..providers import PROVIDER_BY_ID
from ..repositories import connections as connections_repo
from ..schemas import ConnectionCreate, ConnectionUpdate
from ..tools import McpClient, McpError, McpServer, McpToolInfo
from . import secret_headers
from .common import parse_uuid, transaction
from .mcp_url import server_url_problem

HINT_LENGTH = 4


def list_connections(
    db: Session, user: User, limit: int, cursor: str | None
) -> tuple[list[Connection], str | None]:
    after = decode_cursor(cursor) if cursor else None
    rows = connections_repo.list_for_tenant(db, user.tenant_id, limit=limit, cursor=after)
    return build_page(rows, limit, lambda row: (row.updated_at, row.id))


def get_connection(db: Session, user: User, connection_id: str) -> Connection:
    found = connections_repo.get(db, parse_uuid(connection_id), user.tenant_id)
    if found is None:
        raise ApiError(404, "NOT_FOUND", "Not found.")
    return found


def create_connection(db: Session, user: User, body: ConnectionCreate) -> Connection:
    connection = Connection(
        id=uuid4(), tenant_id=user.tenant_id, kind=body.kind, url="", header_names=[]
    )
    if body.kind == "llm":
        _set_provider(connection, body)
    else:
        _set_server(connection, body)
    _ensure_name_free(db, user, connection)
    return _store(db, connection)


def update_connection(
    db: Session, user: User, connection_id: str, body: ConnectionUpdate
) -> Connection:
    connection = get_connection(db, user, connection_id)
    if body.name is not None:
        connection.name = body.name
        _ensure_name_free(db, user, connection)
    if connection.kind == "llm":
        if body.api_key is not None:
            _set_key(connection, body.api_key.get_secret_value())
    else:
        _update_server(connection, body)
    connection.updated_at = datetime.now(UTC)
    return _store(db, connection)


def delete_connection(db: Session, user: User, connection_id: str) -> None:
    connection = get_connection(db, user, connection_id)
    if connections_repo.is_used_by_tool(db, user.tenant_id, connection.id):
        raise ApiError(409, "CONNECTION_IN_USE", "A tool still uses this connection.")
    with transaction(db):
        connections_repo.delete(db, connection)


def provider_keys(db: Session, user: User) -> dict[str, str]:
    """The workspace's decrypted model keys by provider. Never put these in a response."""
    return {
        row.provider: secret_headers.open_secret(
            row.secret_encrypted, tenant_id=row.tenant_id, row_id=row.id
        )
        for row in connections_repo.llm_connections(db, user.tenant_id)
        if row.provider is not None
    }


def mcp_server(db: Session, user: User, connection_id: str) -> McpServer | None:
    """The server behind a saved MCP connection, headers decrypted, or None if it is gone."""
    try:
        wanted = UUID(connection_id)
    except ValueError:
        return None
    row = connections_repo.get(db, wanted, user.tenant_id)
    if row is None or row.kind != "mcp":
        return None
    return McpServer(url=row.url, headers=_headers_of(row))


def list_mcp_tools(
    db: Session, user: User, connection_id: str, client: McpClient
) -> list[McpToolInfo]:
    connection = get_connection(db, user, connection_id)
    if connection.kind != "mcp":
        raise ApiError(400, "VALIDATION_ERROR", "Only MCP connections offer tools.")
    try:
        return client.list_tools(McpServer(url=connection.url, headers=_headers_of(connection)))
    except McpError as exc:
        raise ApiError(400, "MCP_CONNECTION_FAILED", str(exc)) from None


def _headers_of(row: Connection) -> dict[str, str]:
    return secret_headers.open_headers(row.secret_encrypted, tenant_id=row.tenant_id, row_id=row.id)


def _set_provider(connection: Connection, body: ConnectionCreate) -> None:
    spec = PROVIDER_BY_ID.get(body.provider or "")
    if spec is None:
        raise _invalid("provider", "Choose a provider.")
    if body.api_key is None:
        raise _invalid("apiKey", "Enter the API key.")
    connection.provider = spec.id
    connection.name = body.name or spec.label
    _set_key(connection, body.api_key.get_secret_value())


def _set_key(connection: Connection, key: str) -> None:
    connection.secret_encrypted = secret_headers.master_box().seal(
        key, tenant_id=connection.tenant_id, row_id=connection.id
    )
    # Too short a key would be mostly revealed by its last characters.
    connection.secret_hint = key[-HINT_LENGTH:] if len(key) > HINT_LENGTH * 3 else ""


def _set_server(connection: Connection, body: ConnectionCreate) -> None:
    if not body.name:
        raise _invalid("name", "Name this server.")
    _check_url(body.url)
    connection.name = body.name
    connection.url = body.url
    _set_headers(connection, secret_headers.merge({}, body.headers, may_keep=False))


def _update_server(connection: Connection, body: ConnectionUpdate) -> None:
    moved = body.url is not None and body.url != connection.url
    if body.url is not None:
        _check_url(body.url)
    # A saved header must never follow the URL to another server without being typed again.
    if moved and connection.header_names and body.headers is None:
        raise secret_headers.reenter("Enter the header values again for the new URL.")
    if body.url is not None:
        connection.url = body.url
    if body.headers is not None:
        stored = _headers_of(connection) if secret_headers.needs_stored(body.headers) else {}
        _set_headers(connection, secret_headers.merge(stored, body.headers, may_keep=not moved))


def _set_headers(connection: Connection, headers: dict[str, str]) -> None:
    connection.secret_encrypted = secret_headers.seal(
        headers, tenant_id=connection.tenant_id, row_id=connection.id
    )
    connection.header_names = sorted(headers)
    connection.secret_hint = ""


def _check_url(url: str) -> None:
    problem = server_url_problem(url)
    if problem is not None:
        raise _invalid("url", problem)


def _ensure_name_free(db: Session, user: User, connection: Connection) -> None:
    with db.no_autoflush:
        existing = connections_repo.find_by_name(
            db, user.tenant_id, connection.kind, connection.name
        )
    if existing is not None and existing.id != connection.id:
        raise _taken()


def _store(db: Session, connection: Connection) -> Connection:
    try:
        with transaction(db):
            return connections_repo.save(db, connection)
    except IntegrityError:
        raise _taken() from None


def _taken() -> ApiError:
    return ApiError(
        409,
        "NAME_TAKEN",
        "You already have this connection.",
        {"name": "Already used."},
    )


def _invalid(field: str, message: str) -> ApiError:
    return ApiError(400, "VALIDATION_ERROR", "Check the highlighted fields.", {field: message})
