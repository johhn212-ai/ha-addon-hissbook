"""Engine pragmas, migrations and the column types that guard money and time."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.db import get_engine, reset_engine, session_scope
from app.enums import AnimalStatus, EnclosureKind, EventType, Sex
from app.migrate import current_revision, head_revision, upgrade_to_head
from app.models import Animal, Enclosure, Event, Expense, Species
from app.settings import get_settings
from tests.conftest import ClientFactory

EXPECTED_PRAGMAS = {
    "journal_mode": "wal",
    "foreign_keys": 1,
    "busy_timeout": 5000,
    "synchronous": 1,
}


def test_pragmas_are_applied(isolated_database: Path) -> None:
    engine = get_engine()

    with engine.connect() as connection:
        for pragma, expected in EXPECTED_PRAGMAS.items():
            assert connection.execute(text(f"PRAGMA {pragma}")).scalar() == expected


def test_migration_creates_the_schema(isolated_database: Path) -> None:
    upgrade_to_head()
    engine = get_engine()

    assert current_revision(engine) == head_revision(engine)
    with engine.connect() as connection:
        tables = {
            row[0]
            for row in connection.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))
        }
    assert {"animal", "gene", "species", "event", "stock_movement"} <= tables


def test_migration_is_idempotent(isolated_database: Path) -> None:
    upgrade_to_head()
    revision = current_revision(get_engine())

    upgrade_to_head()

    assert current_revision(get_engine()) == revision


def _contents(path: Path) -> tuple[str, dict[str, int]]:
    """Return a database file's revision and the number of rows in each table."""
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
        names = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        ]
        counts = {
            # The names come from sqlite_master, not from outside.
            name: connection.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]  # noqa: S608
            for name in names
        }
        (revision,) = connection.execute("SELECT version_num FROM alembic_version").fetchone()
    return revision, counts


def test_the_first_start_leaves_what_the_tests_start_from(
    build_client_from_empty: ClientFactory, isolated_database: Path, template_database: Path
) -> None:
    """The add-on's own start brings an empty file to head and seeds it.

    Most tests start from a template made once per run, and only that start
    shows the template is the database a keeper actually gets.
    """
    with build_client_from_empty() as client:
        assert client.get("/health").status_code == 200
    reset_engine()

    revision, rows = _contents(isolated_database)
    assert rows["species"] > 0
    assert (revision, rows) == _contents(template_database)


def test_each_test_reaches_its_own_file(
    isolated_database: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The tests share one engine; a new connection opens the file now configured."""
    upgrade_to_head()
    other = tmp_path / "other.db"
    monkeypatch.setenv("HERPKEEPER_DATABASE_PATH", str(other))
    get_settings.cache_clear()
    reset_engine()

    assert current_revision(get_engine()) is None
    assert other.exists()
    assert current_revision(get_engine()) is None


def test_money_survives_the_round_trip(seeded_session: Session) -> None:
    seeded_session.add(
        Expense(date=datetime.now(UTC).date(), category="food", amount=Decimal("1234.56"))
    )
    seeded_session.commit()

    stored = seeded_session.scalar(select(Expense))

    assert stored is not None
    assert stored.amount == Decimal("1234.56")
    assert isinstance(stored.amount, Decimal)


def test_naive_datetimes_are_refused(seeded_session: Session) -> None:
    enclosure = Enclosure(name="Rack 1", kind=EnclosureKind.RACK_BOX)
    seeded_session.add(enclosure)
    seeded_session.flush()
    seeded_session.add(
        Event(
            enclosure_id=enclosure.id,
            type=EventType.UVB_CHANGE,
            ts=datetime(2026, 1, 1, 12, 0),  # noqa: DTZ001
            payload={},
        )
    )

    with pytest.raises(StatementError):
        seeded_session.flush()


def test_datetimes_come_back_as_utc(seeded_session: Session) -> None:
    enclosure = Enclosure(name="Rack 2", kind=EnclosureKind.RACK_BOX)
    seeded_session.add(enclosure)
    seeded_session.flush()
    prague = timezone(timedelta(hours=2))
    seeded_session.add(
        Event(
            enclosure_id=enclosure.id,
            type=EventType.UVB_CHANGE,
            ts=datetime(2026, 6, 1, 12, 0, tzinfo=prague),
            payload={},
        )
    )
    seeded_session.commit()
    seeded_session.expunge_all()

    stored = seeded_session.scalar(select(Event))

    assert stored is not None
    assert stored.ts == datetime(2026, 6, 1, 10, 0, tzinfo=UTC)
    assert stored.ts.tzinfo is not None


def test_an_event_needs_exactly_one_subject(seeded_session: Session) -> None:
    seeded_session.add(Event(type=EventType.NOTE, ts=datetime.now(UTC), payload={}))

    with pytest.raises(IntegrityError):
        seeded_session.flush()


def test_foreign_keys_are_enforced(seeded_session: Session) -> None:
    seeded_session.add(
        Animal(uid="PR-9999", species_id=99999, sex=Sex.UNKNOWN, status=AnimalStatus.JUVENILE)
    )

    with pytest.raises(IntegrityError):
        seeded_session.flush()


def test_animal_uid_is_unique(seeded_session: Session) -> None:
    species = seeded_session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    for _ in range(2):
        seeded_session.add(
            Animal(
                uid="PR-0001",
                species_id=species.id,
                sex=Sex.UNKNOWN,
                status=AnimalStatus.JUVENILE,
            )
        )

    with pytest.raises(IntegrityError):
        seeded_session.flush()


def test_optimistic_locking_detects_a_concurrent_change(seeded_session: Session) -> None:
    species = seeded_session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    animal = Animal(
        uid="PR-0002", species_id=species.id, sex=Sex.FEMALE, status=AnimalStatus.BREEDING
    )
    seeded_session.add(animal)
    seeded_session.commit()
    animal_id = animal.id

    with session_scope() as other:
        other.execute(
            text("UPDATE animal SET version = version + 1 WHERE id = :id"), {"id": animal_id}
        )

    animal.name = "Pepper"

    with pytest.raises(StaleDataError):
        seeded_session.commit()


def test_a_rule_written_before_the_bands_survives_the_upgrade(isolated_database: Path) -> None:
    """A keeper upgrading the add-on must not lose the rules already there.

    The column that held the factors became optional in 0004, which on SQLite
    means the table is rebuilt. A rebuild that drops rows is the failure mode
    worth having a test for.
    """
    import json

    from alembic import command
    from alembic.config import Config

    config = Config("alembic.ini")
    command.upgrade(config, "0003")
    with get_engine().begin() as connection:
        connection.execute(
            text(
                "INSERT INTO species (id, code, name_i18n, latin, uid_prefix,"
                " feed_interval_juvenile_days, feed_interval_adult_days, created_at, updated_at)"
                " VALUES (1, 'x', :name, 'X', 'X', 7, 14, :now, :now)"
            ),
            {"name": json.dumps({"en": "X"}), "now": "2026-01-01 00:00:00"},
        )
        connection.execute(
            text(
                "INSERT INTO housing_rule (id, species_id, code, name_i18n,"
                " length_factor_tenths, width_factor_tenths, strict, created_at, updated_at)"
                " VALUES (1, 1, 'old', :name, 8, 4, 0, :now, :now)"
            ),
            {"name": json.dumps({"en": "Eight by four"}), "now": "2026-01-01 00:00:00"},
        )

    upgrade_to_head()

    with get_engine().connect() as connection:
        kept = connection.execute(
            text("SELECT code, length_factor_tenths, min_width_mm FROM housing_rule")
        ).all()
    assert kept == [("old", 8, None)]


def test_a_rule_can_be_written_with_no_factors_at_all(isolated_database: Path) -> None:
    """Which is the whole point of 0004: a band states the floor outright."""
    import json

    upgrade_to_head()
    with get_engine().begin() as connection:
        connection.execute(
            text(
                "INSERT INTO species (id, code, name_i18n, latin, uid_prefix,"
                " feed_interval_juvenile_days, feed_interval_adult_days, created_at, updated_at,"
                " sync_id) VALUES (1, 'x', :name, 'X', 'X', 7, 14, :now, :now, 's-1')"
            ),
            {"name": json.dumps({"en": "X"}), "now": "2026-01-01 00:00:00"},
        )
        connection.execute(
            text(
                "INSERT INTO housing_rule (species_id, code, name_i18n, weight_from_g,"
                " min_width_mm, min_depth_mm, strict, created_at, updated_at, sync_id)"
                " VALUES (1, 'band', :name, 1500, 1200, 600, 0, :now, :now, 'r-1')"
            ),
            {"name": json.dumps({"en": "Adult"}), "now": "2026-01-01 00:00:00"},
        )

    with get_engine().connect() as connection:
        assert connection.execute(text("SELECT COUNT(*) FROM housing_rule")).scalar() == 1
