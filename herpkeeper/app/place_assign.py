"""Putting animals into a place from the place's side: a terrarium, a box, a rack.

An animal could always be moved from its own card. Standing in front of a rack
with a bag of new arrivals, the keeper thinks the other way round: this box
gets that animal. This module offers the animals that could go into a place,
in the order a keeper looks for them, and moves them with the same size check
the animal's own move uses - a strict rule refuses, any other warning is said
once and then it is the keeper's call.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import placement
from app.digits import is_whole
from app.enums import AnimalStatus, PlacementReason
from app.models import Animal, Enclosure, Species

# Animals that are not here any more cannot be put anywhere.
GONE: Final[frozenset[AnimalStatus]] = frozenset({AnimalStatus.SOLD, AnimalStatus.DECEASED})
# The reasons offered when an animal is put into a place from the place's side.
REASONS: Final[tuple[PlacementReason, ...]] = (
    PlacementReason.MOVE,
    PlacementReason.ARRIVAL,
    PlacementReason.QUARANTINE,
    PlacementReason.GROWOUT,
    PlacementReason.PAIRING,
    PlacementReason.OTHER,
)

PLACED: Final[str] = "placed"
WARNED: Final[str] = "warned"
BLOCKED: Final[str] = "blocked"
SAME: Final[str] = "same"


@dataclass(frozen=True)
class Candidate:
    """An animal that could go into a place, with where it is now."""

    animal: Animal
    species: Species | None
    current: Enclosure | None
    group: str


def candidates(session: Session, place: Enclosure) -> list[Candidate]:
    """Return the animals that could go into a place, in three groups.

    First those with no place at all - a new arrival, a hatchling - then
    those of the species the place is meant for, then everyone else. The
    animals already living there are left out.
    """
    animals = list(
        session.scalars(
            select(Animal)
            .where(Animal.deleted_at.is_(None), Animal.status.not_in(GONE))
            .order_by(Animal.uid)
        )
    )
    species = {row.id: row for row in session.scalars(select(Species))}
    places = {row.id: row for row in session.scalars(select(Enclosure))}
    found: list[Candidate] = []
    for animal in animals:
        if animal.enclosure_id == place.id:
            continue
        if animal.enclosure_id is None:
            group = "unplaced"
        elif place.intended_species_id is not None and animal.species_id == (
            place.intended_species_id
        ):
            group = "species"
        else:
            group = "other"
        found.append(
            Candidate(
                animal=animal,
                species=species.get(animal.species_id),
                current=places.get(animal.enclosure_id) if animal.enclosure_id else None,
                group=group,
            )
        )
    order = {"unplaced": 0, "species": 1, "other": 2}
    found.sort(key=lambda row: (order[row.group], row.animal.uid))
    return found


def reason_of(raw: Any) -> PlacementReason:  # noqa: ANN401
    """Return the reason picked, a move when none or an unknown one was."""
    try:
        reason = PlacementReason(str(raw or ""))
    except ValueError:
        return PlacementReason.MOVE
    return reason if reason in REASONS else PlacementReason.MOVE


def assign(
    session: Session,
    animal: Animal,
    place: Enclosure,
    *,
    reason: PlacementReason = PlacementReason.MOVE,
    confirmed: bool = False,
    note: str | None = None,
) -> str:
    """Put one animal into one place, unless the size check stops it.

    Returns what happened: placed; warned (too small, not confirmed yet);
    blocked (a strict rule says no); same (it already lives there).
    """
    if animal.enclosure_id == place.id:
        return SAME
    verdict = placement.judge(session, animal, place)
    if verdict.blocks:
        return BLOCKED
    if verdict.too_small and not confirmed:
        return WARNED
    placement.move(session, animal, place, reason=reason, note=note)
    return PLACED


@dataclass
class RackResult:
    """What putting animals into the boxes of a rack did."""

    placed: list[tuple[Animal, Enclosure]] = field(default_factory=list)
    too_small: list[tuple[Animal, Enclosure]] = field(default_factory=list)
    blocked: list[tuple[Animal, Enclosure]] = field(default_factory=list)
    twice: list[Animal] = field(default_factory=list)


def assign_rack(
    session: Session,
    rack_id: int,
    form: Any,  # noqa: ANN401
    *,
    reason: PlacementReason = PlacementReason.MOVE,
    confirmed: bool = False,
) -> RackResult:
    """Put animals into boxes of one rack from a form of `box_<id>` = animal id.

    A box of another rack is ignored, an animal picked for two boxes goes into
    the first, and a box the size check stops is reported, not filled.
    """
    result = RackResult()
    boxes = {
        box.id: box
        for box in session.scalars(select(Enclosure).where(Enclosure.rack_id == rack_id))
    }
    seen: set[int] = set()
    for key in sorted(form.keys()):
        if not key.startswith("box_"):
            continue
        box_id, raw = key.removeprefix("box_"), form.get(key)
        if not is_whole(box_id) or not is_whole(raw):
            continue
        box = boxes.get(int(box_id))
        animal = session.get(Animal, int(str(raw)))
        if box is None or animal is None or animal.deleted_at is not None:
            continue
        if animal.status in GONE:
            continue
        if animal.id in seen:
            result.twice.append(animal)
            continue
        seen.add(animal.id)
        outcome = assign(session, animal, box, reason=reason, confirmed=confirmed)
        if outcome == PLACED:
            result.placed.append((animal, box))
        elif outcome == WARNED:
            result.too_small.append((animal, box))
        elif outcome == BLOCKED:
            result.blocked.append((animal, box))
    return result


__all__ = [
    "BLOCKED",
    "PLACED",
    "REASONS",
    "SAME",
    "WARNED",
    "Candidate",
    "RackResult",
    "assign",
    "assign_rack",
    "candidates",
    "reason_of",
]
