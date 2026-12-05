"""Taking over the database of an earlier install on the very first start.

The add-on was called HissBook before it was HissBook, and Home Assistant
knows an add-on by its slug: the renamed one is a new add-on with an empty
storage of its own. Its first start looks for a copy of the old database -
one dropped into `/share/hissbook/restore`, or else the newest nightly backup
the old add-on left on the share - and starts from that instead of from
nothing.

*Only into nothing.* A database that already exists is never touched, so a
restart, a second start or an install that has been used is left as it is.

*The source stays.* The copy is made with SQLite's own backup API into a
temporary file, checked, and only then put in place. The file it came from is
read, never moved or changed, so the old backup is still there if anything is
wrong.

*Only a database of this add-on.* A file that is not a sound SQLite database,
or that has no migration stamp and no animals table, is skipped.
"""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Final

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

# Where an earlier database is looked for, in this order. The first folder
# that holds one wins; within a folder, the newest file does.
SOURCES: Final[tuple[Path, ...]] = (
    Path("/share/hissbook/restore"),
    Path("/share/herpkeeper/backup"),
)
PATTERN: Final[str] = "*.db"
NOTE: Final[str] = "adopted-from.txt"
REQUIRED_TABLES: Final[frozenset[str]] = frozenset({"alembic_version", "animal"})


@dataclass(frozen=True)
class Adopted:
    """Which file the new database was made from."""

    source: Path
    bytes_written: int


def _is_ours(path: Path) -> bool:
    try:
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
            answer = connection.execute("PRAGMA integrity_check").fetchone()
            if not answer or answer[0] != "ok":
                return False
            tables = {
                row[0]
                for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
    except sqlite3.Error:
        return False
    return tables >= REQUIRED_TABLES


def find_source(folders: tuple[Path, ...] = SOURCES) -> Path | None:
    """Return the newest sound database in the first folder that has one.

    A path that is a file is taken as the one candidate of its own.
    """
    for folder in folders:
        if folder.is_file():
            if _is_ours(folder):
                return folder
            _LOGGER.warning("Skipped %s: not a sound database of this add-on", folder)
            continue
        try:
            candidates = sorted(
                (item for item in folder.glob(PATTERN) if item.is_file()),
                key=lambda item: item.stat().st_mtime,
                reverse=True,
            )
        except OSError:
            continue
        for candidate in candidates:
            if _is_ours(candidate):
                return candidate
            _LOGGER.warning("Skipped %s: not a sound database of this add-on", candidate)
    return None


def _empty(target: Path) -> bool:
    try:
        return not target.exists() or target.stat().st_size == 0
    except OSError:
        return False


def sources_for(restore_from: str) -> tuple[Path, ...]:
    """The places to look in: the one the keeper named first, then the usual ones."""
    named = restore_from.strip()
    return (Path(named), *SOURCES) if named else SOURCES


def adopt_previous(target: Path, folders: tuple[Path, ...] = SOURCES) -> Adopted | None:
    """Start from an earlier database when there is none yet.

    Returns what was taken over, or None when the database already exists or
    there was nothing to take. Never raises for a missing or unreadable share:
    the add-on then starts empty, as any fresh install does.
    """
    if not _empty(target):
        return None
    source = find_source(folders)
    if source is None:
        return None
    temporary = target.with_name(f".{target.name}.adopting")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary.unlink(missing_ok=True)
        with sqlite3.connect(f"file:{source}?mode=ro", uri=True) as origin:
            destination = sqlite3.connect(temporary)
            try:
                origin.backup(destination)
            finally:
                destination.close()
        if not _is_ours(temporary):
            message = "the copy failed its own check"
            raise RuntimeError(message)
        temporary.replace(target)
        (target.parent / NOTE).write_text(f"{source}\n", encoding="utf-8")
    except (OSError, sqlite3.Error, RuntimeError) as error:
        temporary.unlink(missing_ok=True)
        _LOGGER.error("Could not take over %s: %s; starting empty", source, error)
        return None
    size = target.stat().st_size
    _LOGGER.warning("Took over the earlier database %s (%s bytes)", source, size)
    return Adopted(source=source, bytes_written=size)


__all__ = ["SOURCES", "Adopted", "adopt_previous", "find_source", "sources_for"]
