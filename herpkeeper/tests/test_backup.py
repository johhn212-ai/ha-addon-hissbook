"""Copying the database out, and everything that can go wrong doing it.

The failures matter more than the happy path here. A share that is not mounted
leaves no trace of its own, so a collection can go unbacked for a fortnight and
look exactly like one that is safe. Every one of these has to end as a recorded
failure and a panel that is still up.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.backup import (
    NAME_PATTERN,
    checkpoint,
    last_run,
    last_success,
    main,
    perform_backup,
    record,
    run_and_record,
)
from app.db import session_scope
from app.models import BackupRun, Species
from app.scheduler import next_run
from app.settings import Settings, get_settings
from tests.conftest import ClientFactory

PRAGUE = ZoneInfo("Europe/Prague")


def _settings(tmp_path: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "database_path": get_settings().database_path,
        "backup_path": tmp_path / "backup",
        "backup_keep_days": 14,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def test_a_backup_is_made_and_is_a_sound_database(
    isolated_database: Path, seeded_session: Session, tmp_path: Path
) -> None:
    result = perform_backup(_settings(tmp_path))

    assert result.ok, result.error
    assert result.path is not None
    assert result.path.exists()
    assert result.bytes_written > 0
    with sqlite3.connect(result.path) as copy:
        assert copy.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        kept = copy.execute("SELECT count(*) FROM species").fetchone()[0]
    assert kept == seeded_session.scalar(select(func.count()).select_from(Species))


def test_the_copy_is_named_for_the_night_it_was_made(
    isolated_database: Path, seeded_session: Session, tmp_path: Path
) -> None:
    moment = datetime(2026, 11, 3, 1, 30, tzinfo=UTC)

    result = perform_backup(_settings(tmp_path), now=moment)

    assert result.path is not None
    assert result.path.name == "herpkeeper-20261103.db"
    assert NAME_PATTERN.match(result.path.name)


def test_a_second_backup_on_one_day_does_not_overwrite_the_first(
    isolated_database: Path, seeded_session: Session, tmp_path: Path
) -> None:
    moment = datetime(2026, 11, 3, 1, 30, tzinfo=UTC)
    settings = _settings(tmp_path)

    first = perform_backup(settings, now=moment)
    second = perform_backup(settings, now=moment)

    assert first.path is not None
    assert second.path is not None
    assert first.path != second.path
    assert first.path.exists()
    assert second.path.exists()


def test_copies_older_than_the_days_that_are_kept_are_cleared_out(
    isolated_database: Path, seeded_session: Session, tmp_path: Path
) -> None:
    folder = tmp_path / "backup"
    folder.mkdir(parents=True)
    now = datetime(2026, 11, 20, 1, 30, tzinfo=UTC)
    for days in (1, 5, 14, 15, 60):
        made = now - timedelta(days=days)
        (folder / f"herpkeeper-{made:%Y%m%d}.db").write_bytes(b"old")
    # Something else living in the same folder is left alone.
    (folder / "notes.txt").write_text("not mine", encoding="utf-8")

    result = perform_backup(_settings(tmp_path, backup_keep_days=14), now=now)

    assert result.ok, result.error
    assert result.removed == 2
    remaining = sorted(item.name for item in folder.iterdir() if item.suffix == ".db")
    assert "herpkeeper-20261105.db" not in remaining
    assert "herpkeeper-20260921.db" not in remaining
    assert (folder / "notes.txt").exists()


def test_a_share_that_is_not_there_is_recorded_and_does_not_raise(
    isolated_database: Path, seeded_session: Session, tmp_path: Path
) -> None:
    """A NAS asleep at half past two must not take the panel with it."""
    unreachable = tmp_path / "not-mounted" / "backup"
    unreachable.parent.write_text("this is a file, not a folder", encoding="utf-8")

    result = perform_backup(_settings(tmp_path, backup_path=unreachable))

    assert not result.ok
    assert result.error
    assert result.path is None
    assert result.bytes_written == 0


def test_a_failed_attempt_leaves_no_half_written_file(
    isolated_database: Path, seeded_session: Session, tmp_path: Path
) -> None:
    missing = tmp_path / "no-database.db"
    folder = tmp_path / "backup"

    result = perform_backup(_settings(tmp_path, database_path=missing))

    assert not result.ok
    leftovers = list(folder.iterdir()) if folder.exists() else []
    assert leftovers == []


def test_what_happened_is_kept_and_read_back(
    isolated_database: Path, seeded_session: Session, tmp_path: Path
) -> None:
    blocked = tmp_path / "blocked"
    blocked.write_text("a file where a folder should be", encoding="utf-8")
    good = perform_backup(_settings(tmp_path))
    bad = perform_backup(_settings(tmp_path, backup_path=blocked / "backup"))

    with session_scope() as session:
        record(session, good)
    with session_scope() as session:
        record(session, bad)

    with session_scope() as session:
        assert session.scalar(select(func.count()).select_from(BackupRun)) == 2
        latest = last_run(session)
        worked = last_success(session)
        assert latest is not None
        assert worked is not None
        assert latest.error is not None
        assert worked.error is None


def test_the_checkpoint_folds_the_log_away(
    isolated_database: Path, seeded_session: Session
) -> None:
    checkpoint()

    log = isolated_database.with_name(isolated_database.name + "-wal")
    assert not log.exists() or log.stat().st_size == 0


def test_the_command_line_only_checkpoints_when_asked(
    isolated_database: Path,
    seeded_session: Session,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HERPKEEPER_BACKUP_PATH", str(tmp_path / "backup"))
    get_settings.cache_clear()

    assert main(["--checkpoint"]) == 0
    assert not (tmp_path / "backup").exists()

    assert main([]) == 0
    assert list((tmp_path / "backup").iterdir())

    get_settings.cache_clear()


def test_a_run_records_itself(
    isolated_database: Path,
    seeded_session: Session,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HERPKEEPER_BACKUP_PATH", str(tmp_path / "backup"))
    get_settings.cache_clear()

    run_and_record()

    with session_scope() as session:
        assert session.scalar(select(func.count()).select_from(BackupRun)) == 1

    get_settings.cache_clear()


@pytest.mark.parametrize(
    ("now", "expected_local"),
    [
        ("2026-06-01T20:00:00+00:00", "2026-06-02T02:30:00+02:00"),
        ("2026-06-01T00:29:00+00:00", "2026-06-01T02:30:00+02:00"),
        ("2026-06-01T00:31:00+00:00", "2026-06-02T02:30:00+02:00"),
        # The night an hour disappears: half past two never happens, so the
        # job runs at the first moment after the gap.
        ("2027-03-27T20:00:00+00:00", "2027-03-28T03:30:00+02:00"),
        # The night an hour happens twice: the job runs once, on the first pass.
        ("2026-10-24T20:00:00+00:00", "2026-10-25T02:30:00+02:00"),
    ],
)
def test_the_schedule_follows_the_clock_in_the_hall(now: str, expected_local: str) -> None:
    moment = next_run(datetime.fromisoformat(now), time(2, 30), PRAGUE)

    assert moment.astimezone(PRAGUE).isoformat() == expected_local


def test_the_panel_says_nothing_has_been_backed_up_yet(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        page = client.get("/")

    assert "Nothing has been backed up yet." in page.text


def test_the_panel_says_when_the_collection_was_last_safe(
    build_client: ClientFactory, tmp_path: Path
) -> None:
    with build_client(
        env={"HERPKEEPER_LANGUAGE": "en", "HERPKEEPER_BACKUP_PATH": str(tmp_path / "backup")}
    ) as client:
        run_and_record()

        page = client.get("/")

    assert "copied to the share" in page.text
    assert "did not work" not in page.text


def test_the_panel_says_plainly_when_the_backup_is_failing(
    build_client: ClientFactory, tmp_path: Path
) -> None:
    """A share that has been unreachable for a week must not look like silence."""
    blocked = tmp_path / "blocked"
    blocked.write_text("a file where a folder should be", encoding="utf-8")

    with build_client(
        env={"HERPKEEPER_LANGUAGE": "en", "HERPKEEPER_BACKUP_PATH": str(blocked / "backup")}
    ) as client:
        run_and_record()

        page = client.get("/")

    assert "did not work" in page.text
    assert "There has never been one that did." in page.text
    assert "storage share is connected" in page.text
