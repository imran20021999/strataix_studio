from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from . import tenancy as _tenancy  # noqa: F401  (registers the tenant listener)
from .config import get_settings


def database_url(url: str) -> str:
    """SQLAlchemy + psycopg URL, accepting plain postgres:// URLs."""
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


class Base(DeclarativeBase):
    pass


_settings = get_settings()
engine = create_engine(
    database_url(_settings.database_url),
    pool_pre_ping=True,
    pool_size=10,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
