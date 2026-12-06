"""Feeding everyone in a place, or in a whole rack, with one form.

A terrarium of three bearded dragons gets one tub of locusts and a rack of
hatchlings gets a round of pinkies; writing the same feed ten times is how a
keeper stops writing feeds at all. One form writes one feed per animal, each
an ordinary feed of its own: the timeline, the due days and the stock see
exactly what they would have seen from ten single taps.

An animal whose species does not eat what was given, or one that is not fed
any more, is left out and named, and the others are still fed: one tortoise
in a room of lizards is not a reason to lose the round. Each feed is written in
a savepoint, so a refused one leaves nothing half-written behind.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import feeding
from app.events import REASON_PAYLOAD, EventError
from app.models import Animal, Enclosure, Event, Rack, Species
from app.overview import NOT_FED


@dataclass
class GroupFeed:
    """What a feed for a whole place wrote, and who was left out and why."""

    fed: list[Event] = field(default_factory=list)
    skipped: list[tuple[Animal, str]] = field(default_factory=list)


def residents_of_rack(session: Session, rack: Rack) -> list[Animal]:
    """Return everyone living in any box of a rack, in the order of their codes."""
    return list(
        session.scalars(
            select(Animal)
            .join(Enclosure, Enclosure.id == Animal.enclosure_id)
            .where(Enclosure.rack_id == rack.id, Animal.deleted_at.is_(None))
            .order_by(Animal.uid)
        )
    )


def feed_all(
    session: Session,
    animals: list[Animal],
    payload: dict[str, Any],
    *,
    source: str | None = None,
    note: str | None = None,
    user: str | None = None,
    now: datetime | None = None,
) -> GroupFeed:
    """Write the same feed for every animal that can take it.

    The count in the payload is per animal. Nothing is committed here.
    """
    result = GroupFeed()
    species_by_id: dict[int, Species | None] = {}
    for animal in animals:
        if animal.status in NOT_FED:
            continue
        if animal.species_id not in species_by_id:
            species_by_id[animal.species_id] = session.get(Species, animal.species_id)
        species = species_by_id[animal.species_id]
        if species is None:
            result.skipped.append((animal, REASON_PAYLOAD))
            continue
        nested = session.begin_nested()
        try:
            event = feeding.feed(
                session,
                animal,
                species,
                dict(payload),
                source=source,
                note=note,
                user=user,
                now=now,
            )
        except EventError as error:
            nested.rollback()
            result.skipped.append((animal, error.reason))
            continue
        nested.commit()
        result.fed.append(event)
    return result


__all__ = ["GroupFeed", "feed_all", "residents_of_rack"]
