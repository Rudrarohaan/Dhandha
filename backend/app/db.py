from collections.abc import Generator
from datetime import datetime, timezone
import os
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

DEFAULT_SQLITE_URL = "sqlite:///./business_saathi.db"
_UNSUPPORTED_LIBPQ_PARAMS = {"pgbouncer", "supa", "connection_limit", "pool_timeout"}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


def resolve_configured_database_url(configured: str | None = None) -> str:
    raw = (configured if configured is not None else settings.database_url).strip()
    if raw and raw != DEFAULT_SQLITE_URL:
        return raw
    for env_name in (
        "DATABASE_URL",
        "POSTGRES_URL",
        "POSTGRES_PRISMA_URL",
        "POSTGRES_URL_NON_POOLING",
        "SUPABASE_DB_URL",
    ):
        candidate = os.environ.get(env_name, "").strip()
        if candidate:
            return candidate
    return raw or DEFAULT_SQLITE_URL


def is_ephemeral_vercel_db(configured: str | None = None) -> bool:
    if not os.environ.get("VERCEL"):
        return False
    resolved = resolve_configured_database_url(configured)
    return resolved.startswith("sqlite")


def normalize_database_url(database_url: str) -> str:
    if os.environ.get("VERCEL") and database_url == DEFAULT_SQLITE_URL:
        return "sqlite:////tmp/business_saathi.db"
    if database_url.startswith("postgres://"):
        database_url = "postgresql+psycopg://" + database_url[len("postgres://") :]
    elif database_url.startswith("postgresql://"):
        database_url = "postgresql+psycopg://" + database_url[len("postgresql://") :]

    if database_url.startswith("postgresql+psycopg://"):
        parsed = urlparse(database_url)
        filtered_query = [
            (k, v)
            for k, v in parse_qsl(parsed.query, keep_blank_values=True)
            if k not in _UNSUPPORTED_LIBPQ_PARAMS
        ]
        database_url = urlunparse(parsed._replace(query=urlencode(filtered_query)))
    return database_url


def _build_engine(database_url: str):
    url = normalize_database_url(database_url)
    is_sqlite = url.startswith("sqlite")
    is_vercel = bool(os.environ.get("VERCEL"))
    connect_args: dict = {"check_same_thread": False} if is_sqlite else {}
    if not is_sqlite and (is_vercel or ":6543" in url or "pooler." in url):
        connect_args["connect_timeout"] = 8
        connect_args["prepare_threshold"] = None

    engine_kwargs: dict = {
        "connect_args": connect_args,
        "pool_pre_ping": not is_sqlite,
        "future": True,
    }
    if not is_sqlite and is_vercel:
        engine_kwargs["pool_size"] = 2
        engine_kwargs["max_overflow"] = 3
        engine_kwargs["pool_recycle"] = 300
    eng = create_engine(url, **engine_kwargs)

    if is_sqlite:
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()

    return eng


engine = _build_engine(resolve_configured_database_url())
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
