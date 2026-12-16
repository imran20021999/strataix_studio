import base64
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg
import pytest
from alembic.config import Config
from fastapi.testclient import TestClient

from alembic import command

API_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_DIR))
sys.path.insert(0, str(Path(__file__).parent))


def _plain_url(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://").replace(
        "postgres://", "postgresql://"
    )


APP_ROLE = "rand_app_app"


def _owner_test_url() -> str:
    """The test database as its owner, used to migrate and to reset between tests."""
    explicit = os.environ.get("DATABASE_URL_TEST")
    if explicit:
        return _plain_url(explicit)
    # Local default matches compose.yaml; set DATABASE_URL to the owner to override.
    base = (
        os.environ.get("MIGRATION_DATABASE_URL")
        or os.environ.get("DATABASE_URL")
        or ("postgres://rand_app:rand_app@localhost:5432/rand_app")
    )
    parts = urlsplit(_plain_url(base))
    return urlunsplit(parts._replace(path="/rand_app_test"))


def _app_url(owner_url: str) -> str:
    """The same database as the restricted role the application runs as."""
    parts = urlsplit(owner_url)
    password = os.environ.get("APP_DB_PASSWORD", APP_ROLE)
    netloc = f"{APP_ROLE}:{password}@{parts.netloc.rsplit('@', 1)[-1]}"
    return urlunsplit(parts._replace(netloc=netloc))


TEST_URL = _owner_test_url()
_db_name = urlsplit(TEST_URL).path.lstrip("/")
if not _db_name.endswith("_test"):
    raise RuntimeError(f"Refusing to run tests against non-test database: {_db_name}")

os.environ["DATABASE_URL"] = _app_url(TEST_URL)
os.environ["DATABASE_URL_TEST"] = TEST_URL
os.environ["MIGRATION_DATABASE_URL"] = TEST_URL
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["NODE_ENV"] = "test"
# Checkpoints are read with the same strict deserialization as in Docker.
os.environ["LANGGRAPH_STRICT_MSGPACK"] = "true"
# A Redis database of its own, which queue tests empty.
os.environ["REDIS_URL"] = os.environ.get("REDIS_URL_TEST", "redis://localhost:6379/15")
# A throwaway key; saved connections in tests are only ever readable by this process.
os.environ["MASTER_ENCRYPTION_KEY"] = base64.b64encode(os.urandom(32)).decode()


def _ensure_database() -> None:
    parts = urlsplit(TEST_URL)
    admin_url = urlunsplit(parts._replace(path="/postgres"))
    with psycopg.connect(admin_url, autocommit=True) as connection:
        exists = connection.execute(
            "select 1 from pg_database where datname = %s", (_db_name,)
        ).fetchone()
        if not exists:
            connection.execute(f'CREATE DATABASE "{_db_name}"')


def _run_migrations() -> None:
    config = Config(str(API_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(API_DIR / "alembic"))
    command.upgrade(config, "head")


_ensure_database()
_run_migrations()

from db_owner import owner_engine  # noqa: E402

from app.main import create_app  # noqa: E402


@pytest.fixture(scope="session")
def app():
    return create_app()


@pytest.fixture()
def client(app):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def clean_database():
    from sqlalchemy import text

    with owner_engine.begin() as connection:
        connection.execute(text("truncate tenants cascade"))
    yield
