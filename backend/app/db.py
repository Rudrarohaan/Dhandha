from collections.abc import Generator
from datetime import datetime, timezone
import os

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.config import settings


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


def normalize_database_url(database_url: str) -> str:
    if os.environ.get("VERCEL") and database_url == "sqlite:///./business_saathi.db":
        return "sqlite:////tmp/business_saathi.db"
    if database_url.startswith("postgres://"):
        return "postgresql+psycopg://" + database_url[len("postgres://") :]
    if database_url.startswith("postgresql://"):
        return "postgresql+psycopg://" + database_url[len("postgresql://") :]
    return database_url


def _build_engine(database_url: str):
    url = normalize_database_url(database_url)
    is_sqlite = url.startswith("sqlite")
    is_vercel = bool(os.environ.get("VERCEL"))
    connect_args = (
        {"check_same_thread": False}
        if is_sqlite
        else ({"connect_timeout": 8} if is_vercel else {})
    )
    engine_kwargs: dict = {
        "connect_args": connect_args,
        "pool_pre_ping": not is_sqlite,
        "future": True,
    }
    if not is_sqlite and is_vercel:
        engine_kwargs["poolclass"] = NullPool
    eng = create_engine(url, **engine_kwargs)

    if is_sqlite:
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()

    return eng


engine = _build_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
