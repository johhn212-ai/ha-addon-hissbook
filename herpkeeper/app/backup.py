"""Copying the database somewhere it will survive this machine.

Everything a keeper records lives in one SQLite file inside the add-on. Home
Assistant backs the add-on up, but only as often as somebody remembers to, and
a restore of the whole system to get one animal's weight back is not a thing
anyone does at eleven at night. So the file is copied out to the storage share
every night, on its own.

The copy is made with SQLite's own backup API rather than by copying bytes: a
database in WAL mode that is being written to cannot be copied file by file and
still be a database. It is written to a temporary name, checked, and only then
renamed into place, so a backup that is interrupted never replaces a good one.

Nothing here may bring the add-on down. A share that is not mounted, a disk
that is full, a NAS that has gone to sleep — each is recorded as a failed run
that the panel shows, and the next night tries again.
"""

from __future__ import annotations

import argparse
import logging
import re
import sqlite3
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_engine, session_scope
from app.models import BackupRun
from app.settings import Settings, get_settings

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

STEM: Final[str] = "herpkeeper"
SUFFIX: Final[str] = ".db"
NAME_PATTERN: Final[re.Pattern[str]] = re.compile(
    rf"^{STEM}-(\d{{8}})(?:-\d+)?{re.escape(SUFFIX)}$"
)
# Copying in pages rather than in one call lets SQLite release its lock between
# batches, so a keeper writing a weight at half past two does not wait for it.
PAGES_PER_STEP: Final[int] = 256


@dataclass(frozen=True)
class BackupResult:
    """What one attempt did, whether or not it worked."""

    started_at: datetime
    finished_at: datetime
    path: Path | None
    bytes_written: int
    removed: int
    error: str | None

    @property
    def ok(self) -> bool:
        """Whether the database is now safely on the share."""
        return self.error is None


def _target_name(moment: datetime, folder: Path) -> Path:
    """Return tonight's file name, never overwriting one already made today."""
    base = folder / f"{STEM}-{moment:%Y%m%d}{SUFFIX}"
    if not base.exists():
        return base
    for index in range(2, 100):
        candidate = folder / f"{STEM}-{moment:%Y%m%d}-{index}{SUFFIX}"
        if not candidate.exists():
            return candidate
    return base


def checkpoint() -> None:
    """Fold the write-ahead log back into the database file.

    Home Assistant calls this through ``backup_pre`` before it copies the
    add-on's data, so that what it copies is the whole database and not a file
    with half of the recent writes still in a sidecar.
    """
    with get_engine().connect() as connection:
        connection.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")
    _LOGGER.info("Write-ahead log folded into the database")


def _copy_database(source: Path, target: Path) -> int:
    """Copy the database with SQLite's own backup, returning the size."""
    with sqlite3.connect(f"file:{source}?mode=ro", uri=True) as origin:
        destination = sqlite3.connect(target)
        try:
            origin.backup(destination, pages=PAGES_PER_STEP)
        finally:
            destination.close()
    return target.stat().st_size


def _verify(path: Path) -> None:
    """Raise if the copy is not a sound database."""
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
        answer = connection.execute("PRAGMA integrity_check").fetchone()
    if not answer or answer[0] != "ok":
        message = f"integrity check failed: {answer[0] if answer else 'no answer'}"
        raise RuntimeError(message)


def _rotate(folder: Path, keep_days: int, now: datetime) -> int:
    """Remove backups older than the number of days that are kept."""
    removed = 0
    for item in folder.iterdir():
        match = NAME_PATTERN.match(item.name)
        if not match:
            continue
        try:
            made = datetime.strptime(match.group(1), "%Y%m%d").replace(tzinfo=UTC)
        except ValueError:
            continue
        if (now - made).days > keep_days:
            item.unlink(missing_ok=True)
            removed += 1
    return removed


def perform_backup(settings: Settings | None = None, now: datetime | None = None) -> BackupResult:
    """Copy the database to the share, check it, and clear out old copies.

    Every failure is caught and returned rather than raised: this runs from a
    scheduler in the same process as the panel, and a NAS that is asleep must
    not take the panel with it.
    """
    config = settings or get_settings()
    started = now or datetime.now(UTC)
    folder = Path(config.backup_path)
    source = Path(config.database_path)
    temporary: Path | None = None
    try:
        folder.mkdir(parents=True, exist_ok=True)
        checkpoint()
        target = _target_name(started, folder)
        temporary = target.with_name(f".{target.name}.part")
        temporary.unlink(missing_ok=True)
        size = _copy_database(source, temporary)
        _verify(temporary)
        temporary.replace(target)
        temporary = None
        removed = _rotate(folder, config.backup_keep_days, started)
    except (OSError, sqlite3.Error, RuntimeError) as error:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        _LOGGER.warning("Backup failed: %s", error)
        return BackupResult(
            started_at=started,
            finished_at=datetime.now(UTC),
            path=None,
            bytes_written=0,
            removed=0,
            error=f"{type(error).__name__}: {error}",
        )

    _LOGGER.info("Backup written to %s (%s bytes), %s removed", target, size, removed)
    return BackupResult(
        started_at=started,
        finished_at=datetime.now(UTC),
        path=target,
        bytes_written=size,
        removed=removed,
        error=None,
    )


def record(session: Session, result: BackupResult) -> BackupRun:
    """Keep what happened, so the panel can show it."""
    run = BackupRun(
        started_at=result.started_at,
        finished_at=result.finished_at,
        path=str(result.path) if result.path else None,
        bytes_written=result.bytes_written,
        removed=result.removed,
        error=result.error,
    )
    session.add(run)
    session.flush()
    return run


def run_and_record(settings: Settings | None = None) -> BackupResult:
    """Make a backup and keep the outcome in the database."""
    result = perform_backup(settings)
    try:
        with session_scope() as session:
            record(session, result)
    except Exception:
        _LOGGER.exception("Could not record the outcome of the backup")
    return result


def last_run(session: Session) -> BackupRun | None:
    """Return the most recent attempt, successful or not."""
    return session.scalar(select(BackupRun).order_by(BackupRun.started_at.desc()).limit(1))


def last_success(session: Session) -> BackupRun | None:
    """Return the most recent attempt that worked."""
    return session.scalar(
        select(BackupRun)
        .where(BackupRun.error.is_(None))
        .order_by(BackupRun.started_at.desc())
        .limit(1)
    )


def main(argv: list[str] | None = None) -> int:
    """Run a backup, or only the checkpoint Home Assistant asks for."""
    parser = argparse.ArgumentParser(description="HerpKeeper database backup")
    parser.add_argument(
        "--checkpoint",
        action="store_true",
        help="only fold the write-ahead log into the database, for backup_pre",
    )
    arguments = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if arguments.checkpoint:
        try:
            checkpoint()
        except sqlite3.Error as error:
            _LOGGER.warning("Checkpoint failed: %s", error)
            # Home Assistant is about to back the add-on up either way; a
            # failed checkpoint must not stop it.
            return 0
        return 0

    result = run_and_record()
    if not result.ok:
        _LOGGER.error("Backup failed: %s", result.error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
