"""Taking over an earlier database on the first start, and backing up on demand."""

from __future__ import annotations

import os
import sqlite3
import time
from pathlib import Path

from app.adopt import SOURCES, adopt_previous, find_source, sources_for
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


def _database(path: Path, animals: int, *, ours: bool = True) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as connection:
        if ours:
            connection.execute("CREATE TABLE alembic_version (version_num TEXT)")
            connection.execute("INSERT INTO alembic_version VALUES ('0036')")
        connection.execute("CREATE TABLE animal (id INTEGER PRIMARY KEY, uid TEXT)")
        connection.executemany(
            "INSERT INTO animal (uid) VALUES (?)", [(f"A-{n}",) for n in range(animals)]
        )
    return path


def _count(path: Path) -> int:
    with sqlite3.connect(path) as connection:
        return int(connection.execute("SELECT count(*) FROM animal").fetchone()[0])


def test_a_fresh_install_takes_over_the_newest_backup(tmp_path: Path) -> None:
    backups = tmp_path / "share" / "herpkeeper" / "backup"
    older = _database(backups / "herpkeeper-20261204.db", 3)
    newer = _database(backups / "herpkeeper-20261205.db", 5)
    past = time.time() - 3600
    os.utime(older, (past, past))
    target = tmp_path / "data" / "herpkeeper.db"

    adopted = adopt_previous(target, (tmp_path / "nowhere", backups))

    assert adopted is not None
    assert adopted.source == newer
    assert _count(target) == 5
    # The source is only read.
    assert _count(newer) == 5
    assert (target.parent / "adopted-from.txt").read_text(encoding="utf-8").strip() == str(newer)


def test_an_existing_database_is_never_replaced(tmp_path: Path) -> None:
    backups = tmp_path / "backup"
    _database(backups / "herpkeeper-20261205.db", 5)
    target = _database(tmp_path / "data" / "herpkeeper.db", 2)

    assert adopt_previous(target, (backups,)) is None
    assert _count(target) == 2


def test_the_restore_folder_wins_and_foreign_files_are_skipped(tmp_path: Path) -> None:
    restore = tmp_path / "restore"
    backups = tmp_path / "backup"
    _database(backups / "herpkeeper-20261205.db", 5)
    _database(restore / "something.db", 9, ours=False)
    (restore / "broken.db").write_bytes(b"not a database")

    # Nothing usable in the restore folder: the backup folder is next.
    assert find_source((restore, backups)) == backups / "herpkeeper-20261205.db"
    chosen = _database(restore / "moved-here.db", 7)
    assert find_source((restore, backups)) == chosen


def test_nothing_to_take_over_starts_empty(tmp_path: Path) -> None:
    target = tmp_path / "data" / "herpkeeper.db"

    assert adopt_previous(target, (tmp_path / "missing",)) is None
    assert not target.exists()


def test_back_up_now_copies_the_database(build_client: ClientFactory, tmp_path: Path) -> None:
    folder = tmp_path / "backups-now"
    with build_client({**ENGLISH, "HERPKEEPER_BACKUP_PATH": str(folder)}) as client:
        page = client.get("/data")
        token = client.cookies.get("herpkeeper_csrf")
        done = client.post("/data/backup", data={"csrf_token": token}, follow_redirects=True)

    assert "Back up now" in page.text
    assert done.status_code == 200
    assert "The database was copied to the share" in done.text
    copies = list(folder.glob("hissbook-*.db"))
    assert len(copies) == 1


def test_a_named_file_or_folder_comes_first(tmp_path: Path) -> None:
    named = _database(tmp_path / "nas" / "herpkeeper-20261205-2.db", 11)
    target = tmp_path / "data" / "herpkeeper.db"

    assert sources_for("") == SOURCES
    assert sources_for(f" {named.parent} ")[0] == named.parent
    adopted = adopt_previous(target, sources_for(str(named)))

    assert adopted is not None
    assert adopted.source == named
    assert _count(target) == 11
