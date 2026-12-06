"""One bowl of salad for several animals in different places, written in one go.

A keeper mixes one bowl - polníček, Chinese cabbage, a pinch of calcium - and
shares it between the tortoises in the garden pen and the bearded dragons in
the cabinet. The feed form of each animal writes it once per animal, and the
feed-everyone form of a place stops at the place's walls. This is the round
across places: pick who got the bowl, tick what was in it, tap once.

Each animal gets an ordinary feed of its own, checked against its own species
by `app.diet`: a plant one of them must not eat leaves that one out, named,
and the others are still fed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import diet, plants
from app.enums import EventType, SpeciesGroup
from app.i18n import collation_key
from app.models import Animal, Enclosure, Event, Plant, Species
from app.overview import NOT_FED

# An animal that had a salad this recently is ticked when the page opens: the
# same bowl goes to the same mouths day after day.
RECENT: Final[timedelta] = timedelta(days=7)


@dataclass(frozen=True)
class Eater:
    """An animal the round can feed, and where it lives."""

    animal: Animal
    species: Species
    enclosure: Enclosure | None


@dataclass(frozen=True)
class EaterGroup:
    """The animals of one kind - tortoises, lizards - that eat plants."""

    group: SpeciesGroup
    eaters: list[Eater]


@dataclass(frozen=True)
class Bowl:
    """What the page starts at: the last bowl, and who had a salad lately."""

    plant_ids: list[int]
    dusted: list[str]
    animal_ids: set[int]
    recent_ids: list[int] = field(default_factory=list)


def eaters(session: Session) -> list[EaterGroup]:
    """Return every living animal whose species eats plants, by kind and place."""
    menus: dict[int, bool] = {}
    found: dict[SpeciesGroup, list[Eater]] = {}
    species_by_id = {species.id: species for species in session.scalars(select(Species))}
    places = {place.id: place for place in session.scalars(select(Enclosure))}
    for animal in session.scalars(
        select(Animal)
        .where(Animal.deleted_at.is_(None), Animal.status.not_in(NOT_FED))
        .order_by(Animal.uid)
    ):
        species = species_by_id.get(animal.species_id)
        if species is None:
            continue
        if species.id not in menus:
            menus[species.id] = diet.menu_for(session, species).eats_plants
        if not menus[species.id]:
            continue
        place = places.get(animal.enclosure_id) if animal.enclosure_id else None
        found.setdefault(species.group or SpeciesGroup.OTHER, []).append(
            Eater(animal=animal, species=species, enclosure=place)
        )
    for members in found.values():
        members.sort(
            key=lambda eater: (
                eater.enclosure is None,
                collation_key(eater.enclosure.name if eater.enclosure else ""),
                eater.animal.uid,
            )
        )
    return [EaterGroup(group, found[group]) for group in SpeciesGroup if group in found]


def plants_for(session: Session, groups: list[EaterGroup]) -> list[Plant]:
    """Return the plants any of the animals may have, by name.

    A plant fit for the tortoises and not for the dragons is still offered:
    the dragons are then left out of that bowl and named, which is what the
    keeper needs to know, rather than the plant missing from the list.
    """
    seen: dict[int, Plant] = {}
    for species in {eater.species.id: eater.species for g in groups for eater in g.eaters}.values():
        menu = diet.menu_for(session, species)
        for plant in plants.for_feeding(session, species, menu.groups):
            seen.setdefault(plant.id, plant)
    return plants.by_name(seen.values())


def last_bowl(session: Session, groups: list[EaterGroup], now: datetime | None = None) -> Bowl:
    """Return the newest bowl given to any of the animals, and who had one lately."""
    ids = [eater.animal.id for group in groups for eater in group.eaters]
    if not ids:
        return Bowl([], [], set())
    since = (now or datetime.now(UTC)) - RECENT
    newest: Event | None = None
    recent: set[int] = set()
    used: list[int] = []
    for event in session.scalars(
        select(Event)
        .where(Event.animal_id.in_(ids), Event.type == EventType.FEED, Event.ts >= since)
        .order_by(Event.ts.desc(), Event.id.desc())
    ):
        if not event.payload.get("plant_ids"):
            continue
        if newest is None:
            newest = event
        recent.add(event.animal_id)
        used.extend(int(value) for value in event.payload["plant_ids"] if str(value).isdigit())
    if newest is None:
        return Bowl([], [], set())
    return Bowl(
        plant_ids=[int(value) for value in newest.payload["plant_ids"] if str(value).isdigit()],
        dusted=[str(kind) for kind in newest.payload.get("dusted") or []],
        animal_ids=recent,
        recent_ids=used,
    )


def chosen_animals(session: Session, raw: list[str]) -> list[Animal]:
    """Return the ticked animals that can still be fed, in the order of their codes."""
    ids = {int(value) for value in raw if value.isdigit()}
    if not ids:
        return []
    return list(
        session.scalars(
            select(Animal)
            .where(Animal.id.in_(ids), Animal.deleted_at.is_(None))
            .order_by(Animal.uid)
        )
    )


def name_of(animal: Animal) -> str:
    """Return how the result line names an animal."""
    return f"{animal.name} ({animal.uid})" if animal.name else animal.uid


__all__ = [
    "Bowl",
    "Eater",
    "EaterGroup",
    "chosen_animals",
    "eaters",
    "last_bowl",
    "name_of",
    "plants_for",
]
