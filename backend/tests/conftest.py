from collections.abc import Generator
from datetime import date

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.db import Base


def rs(rupees: int | str) -> int:
    """Convert whole rupees or decimal string rupees to exact integer paise (no floats)."""
    if isinstance(rupees, int):
        return rupees * 100
    parts = rupees.strip().split(".")
    whole = int(parts[0])
    frac = int((parts[1] + "00")[:2]) if len(parts) > 1 else 0
    return whole * 100 + (frac if whole >= 0 else -frac)


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine("sqlite:///:memory:", future=True)

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def default_start_date() -> date:
    return date(2026, 11, 15)
