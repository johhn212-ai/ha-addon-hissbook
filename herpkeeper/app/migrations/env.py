"""Alembic environment, wired to the add-on settings."""

from __future__ import annotations

from alembic import context
from sqlalchemy import Engine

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


def run_migrations_online() -> None:
    """Apply the migrations against a live connection."""
    engine = _engine()
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
