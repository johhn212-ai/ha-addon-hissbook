"""Engine pragmas, migrations and the column types that guard money and time."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.db import get_engine, session_scope
from app.enums import AnimalStatus, EnclosureKind, EventType, Sex
from app.migrate import current_revision, head_revision, upgrade_to_head
from app.models import Animal, Enclosure, Event, Expense, Species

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
            for row in connection.execute(
                text("SELECT name FROM sqlite_master WHERE type='table'")
            )
        }
    assert {"animal", "gene", "species", "event", "stock_movement"} <= tables


def test_migration_is_idempotent(isolated_database: Path) -> None:
    upgrade_to_head()
    revision = current_revision(get_engine())

    upgrade_to_head()

    assert current_revision(get_engine()) == revision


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

    animal.name = "Clever"

    with pytest.raises(StaleDataError):
        seeded_session.commit()
