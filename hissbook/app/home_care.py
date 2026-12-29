"""Water and cleaning: what is done to a place on an ordinary day.

Neither belongs to an animal. Two dragons in one terrarium share a bowl, so a
change of water is written once, about the place, and read from the page of
everyone who lives there.

A thorough cleaning is also upkeep: a place may carry a *Thorough cleaning*
item with an interval, and doing it from the quick actions has to start that
countdown over, or the add-on would keep asking for what was just done. The
log it writes is remembered in the event, so taking the record back takes the
upkeep back too.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import events, upkeep
from app.enums import EventType, MaintenanceAction, MaintenanceKind
from app.i18n import local_day
from app.models import Enclosure, Event

FULL: Final[str] = "full"
RECENT: Final[int] = 10


@dataclass(frozen=True)
class HomeCare:
    """When a place last had fresh water and was last cleaned."""

    water: Event | None = None
    cleaned: Event | None = None
    recent: list[Event] = field(default_factory=list)

    @staticmethod
    def days_since(event: Event | None, today: date) -> int | None:
        """Whole local days since something was done, None when it never was."""
        if event is None:
            return None
        return max(0, (today - local_day(event.ts)).days)


def _latest(session: Session, enclosure_id: int, kind: EventType) -> Event | None:
    return session.scalar(
        select(Event)
        .where(Event.enclosure_id == enclosure_id, Event.type == kind)
        .order_by(Event.ts.desc(), Event.id.desc())
        .limit(1)
    )


def of(session: Session, enclosure_id: int) -> HomeCare:
    """Return the water and the cleaning of one place."""
    return HomeCare(
        water=_latest(session, enclosure_id, EventType.WATER),
        cleaned=_latest(session, enclosure_id, EventType.CLEANING),
        recent=list(
            session.scalars(
                select(Event)
                .where(Event.enclosure_id == enclosure_id, Event.type.in_(events.HOME_EVENTS))
                .order_by(Event.ts.desc(), Event.id.desc())
                .limit(RECENT)
            )
        ),
    )


def record(
    session: Session,
    enclosure: Enclosure,
    kind: EventType,
    payload: dict[str, Any],
    *,
    note: str | None = None,
    user: str | None = None,
    ts: datetime | None = None,
) -> Event:
    """Write something done to a place, and into its upkeep when it belongs there."""
    event = events.record(
        session,
        kind,
        enclosure=enclosure,
        payload=payload,
        note=note,
        user=user,
        ts=ts or datetime.now(UTC),
    )
    if kind is EventType.CLEANING and event.payload.get("scope") == FULL:
        written = [
            upkeep.record(
                session, entry.item, MaintenanceAction.CLEANED, done_on=local_day(event.ts)
            ).id
            for entry in upkeep.for_enclosure(session, enclosure.id)
            if entry.item.kind is MaintenanceKind.CLEANING and not entry.retired
        ]
        if written:
            event.payload = {**event.payload, events.UPKEEP_LOGS: written}
            session.flush()
    return event


__all__ = ["HomeCare", "of", "record"]
