from collections.abc import Generator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session

from app.config import Settings


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""


def ensure_storage_dirs(settings: Settings) -> None:
    for path in (
        settings.data_dir,
        settings.upload_dir,
        settings.export_dir,
        settings.chroma_persist_dir,
    ):
        Path(path).mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=8)
def get_engine(database_url: str) -> Engine:
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, connect_args=connect_args)


def init_db(settings: Settings) -> None:
    ensure_storage_dirs(settings)

    # Import models here so metadata is complete before create_all runs.
    from app.models import auth_session, job, report, source, user  # noqa: F401

    engine = get_engine(settings.resolved_database_url)
    Base.metadata.create_all(bind=engine)
    _ensure_legacy_schema(engine)


def _ensure_legacy_schema(engine: Engine) -> None:
    """Apply tiny compatibility migrations for existing local SQLite databases."""

    inspector = inspect(engine)
    if "jobs" not in inspector.get_table_names():
        return

    job_columns = {column["name"] for column in inspector.get_columns("jobs")}
    if "user_id" in job_columns:
        return

    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE jobs ADD COLUMN user_id VARCHAR(36)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_jobs_user_id ON jobs (user_id)"))


def get_session_from_settings(settings: Settings) -> Generator[Session, None, None]:
    engine = get_engine(settings.resolved_database_url)
    session = Session(bind=engine)
    try:
        yield session
    finally:
        session.close()


@contextmanager
def session_scope(settings: Settings) -> Generator[Session, None, None]:
    engine = get_engine(settings.resolved_database_url)
    session = Session(bind=engine)
    try:
        yield session
    finally:
        session.close()
