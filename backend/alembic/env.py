import os
import sys
from logging.config import fileConfig
from pathlib import Path

from sqlalchemy import engine_from_config, pool

from alembic import context

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Importing the app reads settings, which require DATABASE_URL.
if "MIGRATION_DATABASE_URL" in os.environ:
    os.environ.setdefault("DATABASE_URL", os.environ["MIGRATION_DATABASE_URL"])

from app import models  # noqa: E402,F401  (register tables on metadata)
from app.db import Base, database_url  # noqa: E402

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Migrations need the owner; DATABASE_URL may name the restricted application role.
database_url_env = os.environ.get("MIGRATION_DATABASE_URL") or os.environ.get("DATABASE_URL")
if not database_url_env:
    raise RuntimeError("MIGRATION_DATABASE_URL or DATABASE_URL is required to run migrations")
config.set_main_option("sqlalchemy.url", database_url(database_url_env))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
