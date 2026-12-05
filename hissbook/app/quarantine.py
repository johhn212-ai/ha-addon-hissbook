"""Keeping an animal apart: when it started, how long it was meant to, when it ended.

A quarantine has two moments a keeper cares about: the day it was meant to be
over, which is when somebody should look at the animal and decide, and the day
it was actually ended. The first is a plan and can be passed; the second is a
fact. Only one quarantine of an animal can be open at a time.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.digits import is_whole
from app.models import Animal, Quarantine

MAX_DAYS: Final[int] = 365
MAX_REASON: Final[int] = 128
# What a new arrival is usually kept apart for; the form starts there.
DEFAULT_DAYS: Final[int] = 60

REASON_OPEN: Final[str] = "open"
REASON_DAYS: Final[str] = "days"
REASON_DAY: Final[str] = "day"
REASON_BEFORE: Final[str] = "before"


class QuarantineError(Exception):
    """A quarantine that cannot be started or ended, with the reason."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Stretch:
    """One quarantine as the page shows it."""

    row: Quarantine

    @property
    def planned_end(self) -> date | None:
        """The day it was meant to be over, if a length was given."""
        if self.row.planned_days is None:
            return None
        return self.row.started_on + timedelta(days=self.row.planned_days)

    def days_in(self, today: date) -> int:
        """How many days it has run, or ran."""
        end = self.row.ended_on or today
        return max(0, (end - self.row.started_on).days)

    def days_left(self, today: date) -> int | None:
        """Days to the planned end: negative when past it, None when open-ended or over."""
        if self.row.ended_on is not None or self.planned_end is None:
            return None
        return (self.planned_end - today).days


def _day(raw: str | None, today: date) -> date:
    if raw in (None, ""):
        return today
    try:
        return date.fromisoformat(str(raw))
    except ValueError as error:
        raise QuarantineError(REASON_DAY) from error


def open_for(session: Session, animal_id: int) -> Quarantine | None:
    """Return the quarantine of an animal still running, if any."""
    return session.scalar(
        select(Quarantine)
        .where(Quarantine.animal_id == animal_id, Quarantine.ended_on.is_(None))
        .order_by(Quarantine.started_on.desc(), Quarantine.id.desc())
        .limit(1)
    )


def history(session: Session, animal_id: int) -> list[Stretch]:
    """Return every quarantine of an animal, the newest first."""
    return [
        Stretch(row)
        for row in session.scalars(
            select(Quarantine)
            .where(Quarantine.animal_id == animal_id)
            .order_by(Quarantine.started_on.desc(), Quarantine.id.desc())
        )
    ]


def start(
    session: Session,
    animal: Animal,
    *,
    started_on: str | None,
    planned_days: str | None,
    reason: str | None,
    today: date,
) -> Quarantine:
    """Open a quarantine for an animal. Nothing is committed here."""
    if open_for(session, animal.id) is not None:
        raise QuarantineError(REASON_OPEN)
    day = _day(started_on, today)
    if day > today:
        raise QuarantineError(REASON_DAY)
    days: int | None = None
    if planned_days not in (None, ""):
        if not is_whole(planned_days) or not 1 <= int(str(planned_days)) <= MAX_DAYS:
            raise QuarantineError(REASON_DAYS)
        days = int(str(planned_days))
    row = Quarantine(
        animal_id=animal.id,
        started_on=day,
        planned_days=days,
        reason=(reason or "").strip()[:MAX_REASON] or None,
    )
    session.add(row)
    session.flush()
    return row


def end(session: Session, row: Quarantine, *, ended_on: str | None, today: date) -> Quarantine:
    """Close a quarantine on the day given, today by default."""
    day = _day(ended_on, today)
    if day < row.started_on:
        raise QuarantineError(REASON_BEFORE)
    if day > today:
        raise QuarantineError(REASON_DAY)
    row.ended_on = day
    session.flush()
    return row


def due_to_end(session: Session, today: date) -> list[tuple[Animal, Stretch]]:
    """Return the open quarantines whose planned end has come, the oldest first."""
    found: list[tuple[Animal, Stretch]] = []
    for row in session.scalars(
        select(Quarantine)
        .join(Animal, Animal.id == Quarantine.animal_id)
        .where(
            Quarantine.ended_on.is_(None),
            Quarantine.planned_days.is_not(None),
            Animal.deleted_at.is_(None),
        )
        .order_by(Quarantine.started_on)
    ):
        stretch = Stretch(row)
        left = stretch.days_left(today)
        animal = session.get(Animal, row.animal_id)
        if left is not None and left <= 0 and animal is not None:
            found.append((animal, stretch))
    return found


__all__ = [
    "DEFAULT_DAYS",
    "QuarantineError",
    "Stretch",
    "due_to_end",
    "end",
    "history",
    "open_for",
    "start",
]
