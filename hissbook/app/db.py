"""Database engine, connection pragmas and session handling."""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Final

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.settings import get_settings

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

PRAGMAS: Final[dict[str, str | int]] = {
    "journal_mode": "WAL",
    "foreign_keys": "ON",
    "busy_timeout": 5000,
    "synchronous": "NORMAL",
}

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def _apply_pragmas(connection: Any, _record: Any) -> None:  # noqa: ANN401
    if not isinstance(connection, sqlite3.Connection):
        return
    cursor = connection.cursor()
    try:
        for name, value in PRAGMAS.items():
            cursor.execute(f"PRAGMA {name}={value}")
    finally:
        cursor.close()


def database_url(path: Path) -> str:
    """Return the SQLAlchemy URL for a database file."""
    return f"sqlite+pysqlite:///{path}"


def create_database_engine(path: Path | None = None) -> Engine:
    """Create an engine with the pragmas from the specification applied."""
    target = path or get_settings().database_path
    target.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        database_url(target),
        future=True,
        echo=False,
        connect_args={"check_same_thread": False},
    )
    event.listen(engine, "connect", _apply_pragmas)
    return engine


def get_engine() -> Engine:
    """Return the process wide engine, creating it on first use."""
    global _engine
    if _engine is None:
        _engine = create_database_engine()
        _LOGGER.info("Opened database %s", get_settings().database_path)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return the process wide session factory."""
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(bind=get_engine(), expire_on_commit=False)
    return _session_factory


def reset_engine() -> None:
    """Drop the cached engine and session factory, used by tests."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None


@contextmanager
def session_scope() -> Iterator[Session]:
    """Run a unit of work in a transaction, committing or rolling back."""
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_db_session() -> Iterator[Session]:
    """FastAPI dependency yielding a session for one request."""
    with session_scope() as session:
        yield session
