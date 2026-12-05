"""Running the Alembic migrations from inside the application."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Final

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine

from app.db import get_engine

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

ADDON_DIR: Final[Path] = Path(__file__).resolve().parent.parent
ALEMBIC_INI: Final[Path] = ADDON_DIR / "alembic.ini"


class MigrationError(RuntimeError):
    """The database could not be brought up to date."""


def build_config(engine: Engine) -> Config:
    """Return an Alembic configuration bound to an engine."""
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("script_location", str(ADDON_DIR / "app" / "migrations"))
    config.attributes["connection_engine"] = engine
    return config


def current_revision(engine: Engine) -> str | None:
    """Return the revision the database is stamped with."""
    with engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


def head_revision(engine: Engine) -> str | None:
    """Return the newest revision available in the repository."""
    return ScriptDirectory.from_config(build_config(engine)).get_current_head()


def upgrade_to_head(engine: Engine | None = None) -> None:
    """Bring the database up to date, or fail with a clear message."""
    target = engine or get_engine()
    try:
        before = current_revision(target)
        command.upgrade(build_config(target), "head")
        after = current_revision(target)
    except Exception as error:
        message = f"Database migration failed: {error}"
        raise MigrationError(message) from error
    if before == after:
        _LOGGER.info("Database already at revision %s", after)
    else:
        _LOGGER.info("Database migrated from %s to %s", before or "empty", after)
