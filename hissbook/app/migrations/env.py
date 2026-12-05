"""Alembic environment, wired to the add-on settings."""

from __future__ import annotations

from alembic import context
from sqlalchemy import Connection, Engine

from app.db import create_database_engine
from app.models import Base
from app.settings import get_settings

config = context.config
target_metadata = Base.metadata


def _engine() -> Engine:
    configured = config.attributes.get("connection_engine")
    if configured is not None:
        return configured
    return create_database_engine(get_settings().database_path)


def run_migrations_offline() -> None:
    """Emit the statements without connecting."""
    from app.db import database_url

    context.configure(
        url=database_url(get_settings().database_path),
        target_metadata=target_metadata,
        literal_binds=True,
        render_as_batch=True,
        compare_type=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def _foreign_keys(connection: Connection, *, enabled: bool) -> None:
    """Switch the checking of foreign keys, which SQLite only allows between transactions."""
    connection.exec_driver_sql(f"PRAGMA foreign_keys={'ON' if enabled else 'OFF'}")
    connection.commit()


def run_migrations_online() -> None:
    """Apply the migrations against a live connection, with foreign keys checked once, at the end.

    SQLite changes a column it cannot alter in place by building the table
    anew and dropping the old one, and with foreign keys on, dropping a table
    other tables point at fails - or deletes what points at it. The procedure
    SQLite documents for this is to switch the checks off for the change and to
    run `foreign_key_check` before committing, so that is what every migration
    gets: a dangling link refuses the upgrade instead of being let through.
    """
    engine = _engine()
    with engine.connect() as connection:
        _foreign_keys(connection, enabled=False)
        try:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                render_as_batch=True,
                compare_type=True,
            )
            with context.begin_transaction():
                context.run_migrations()
                dangling = connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
                if dangling:
                    message = f"The migration left links to rows that do not exist: {dangling[:5]}"
                    raise RuntimeError(message)
        finally:
            connection.rollback()
            _foreign_keys(connection, enabled=True)


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
