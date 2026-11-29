"""Moving an animal, and whether the place it is moving to is big enough.

``Animal.enclosure_id`` is only the current answer. The question a keeper
actually asks is the historical one — who was in that box in March, when the
mites turned up — so every move is written to ``placement`` with the reason for
it, and the pointer on the animal is simply the latest row.

The size check is deliberately advisory. The rules shipped with the add-on are
the minimums the hobby states, and a keeper looking at their own animal knows
things the table does not: that this female is gravid and wants the smaller tub
for a fortnight, that this one is off food and has been moved somewhere quiet.
So a place that is too small is said so plainly and the move goes through on a
second press. Only a rule the keeper has marked strict refuses outright, which
is what marking it strict is for.

What is never done is guessing. If there is no weight and no length on record,
no band can be matched, and the answer is that it is not known rather than a
reassuring nothing.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import EventType, LengthMeasure, PlacementReason
from app.models import Animal, Enclosure, Event, HousingRule, Placement, Rack, RackColumn
from app.racks import load_columns

# Why a move was refused, as a code the template turns into a sentence.
REASON_SAME_PLACE: Final[str] = "same_place"
REASON_TOO_SMALL: Final[str] = "too_small"
REASON_GONE: Final[str] = "gone"

# What the check concluded.
FITS: Final[str] = "fits"
TOO_SMALL: Final[str] = "too_small"
NO_RULE: Final[str] = "no_rule"
NO_FLOOR: Final[str] = "no_floor"
NO_SIZE: Final[str] = "no_size"

SQUARE_MM_PER_CM2: Final[int] = 100
TENTHS: Final[int] = 10


@dataclass(frozen=True)
class Floor:
    """The clear floor of one place, in millimetres."""

    width_mm: int | None
    depth_mm: int | None

    @property
    def known(self) -> bool:
        """Whether both sides are on record."""
        return self.width_mm is not None and self.depth_mm is not None

    @property
    def long_mm(self) -> int | None:
        """The longer side, which is the one a gradient runs along."""
        return max(self.width_mm, self.depth_mm) if self.known else None

    @property
    def short_mm(self) -> int | None:
        """The shorter side."""
        return min(self.width_mm, self.depth_mm) if self.known else None

    @property
    def area_cm2(self) -> int | None:
        """The floor area, in whole square centimetres."""
        if not self.known:
            return None
        return (self.width_mm * self.depth_mm) // SQUARE_MM_PER_CM2  # type: ignore[operator]


@dataclass(frozen=True)
class Need:
    """What the rule asks for, worked out for one animal."""

    long_mm: int | None
    short_mm: int | None
    area_cm2: int | None
    from_length: bool

    @property
    def known(self) -> bool:
        """Whether the rule could say anything at all about this animal."""
        return self.long_mm is not None or self.area_cm2 is not None


@dataclass(frozen=True)
class Verdict:
    """Whether one animal belongs in one place, and why."""

    code: str
    rule: HousingRule | None
    floor: Floor
    need: Need
    weight_g: int | None
    length_mm: int | None

    @property
    def fits(self) -> bool:
        """Whether the place is big enough."""
        return self.code == FITS

    @property
    def too_small(self) -> bool:
        """Whether the place is known to be too small."""
        return self.code == TOO_SMALL

    @property
    def blocks(self) -> bool:
        """Whether this refuses the move outright rather than warning about it."""
        return self.too_small and self.rule is not None and self.rule.strict


def floor_of(session: Session, enclosure: Enclosure) -> Floor:
    """Return the clear floor of a place.

    A box in a rack has no floor of its own: it is whatever the column it sits
    in holds, so the column is what is measured.
    """
    if enclosure.floor_width_mm is not None and enclosure.floor_depth_mm is not None:
        return Floor(width_mm=enclosure.floor_width_mm, depth_mm=enclosure.floor_depth_mm)
    if enclosure.rack_id is not None and enclosure.column is not None:
        rack = session.get(Rack, enclosure.rack_id)
        if rack is not None:
            for column in load_columns(session, rack):
                if column.index == enclosure.column:
                    return Floor(width_mm=column.box_width_mm, depth_mm=column.box_depth_mm)
    return Floor(width_mm=enclosure.floor_width_mm, depth_mm=enclosure.floor_depth_mm)


def _latest(session: Session, animal_id: int, kind: EventType, key: str) -> int | None:
    """Return the most recent number of one sort recorded for an animal."""
    for event in session.scalars(
        select(Event)
        .where(Event.animal_id == animal_id, Event.type == kind)
        .order_by(Event.ts.desc(), Event.id.desc())
    ):
        value = event.payload.get(key)
        try:
            return int(value)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            continue
    return None


def latest_weight_g(session: Session, animal_id: int) -> int | None:
    """Return the last weight written down for an animal."""
    return _latest(session, animal_id, EventType.WEIGHT, "grams")


# The lengths a housing rule is written in: the whole animal, or a shell. A
# snout-vent length leaves the tail out and "other" is whatever the keeper
# meant, so neither may size a place.
_SIZING_MEASURES: frozenset[str] = frozenset(
    {LengthMeasure.TOTAL.value, LengthMeasure.STRAIGHT_CARAPACE.value}
)


def latest_length_mm(session: Session, animal_id: int) -> int | None:
    """Return the last length written down for an animal that can size its place."""
    for event in session.scalars(
        select(Event)
        .where(Event.animal_id == animal_id, Event.type == EventType.LENGTH)
        .order_by(Event.ts.desc(), Event.id.desc())
    ):
        if str(event.payload.get("measure", LengthMeasure.TOTAL.value)) not in _SIZING_MEASURES:
            continue
        value = event.payload.get("mm")
        try:
            return int(value)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            continue
    return None


def _covers(rule: HousingRule, weight_g: int | None, length_mm: int | None) -> bool:
    """Whether this rule is the one for an animal of this size.

    The top of a band is exclusive, so bands laid end to end meet without
    overlapping and an animal of exactly 800 g falls into the band that starts
    there rather than into both.
    """
    if rule.weight_from_g is not None or rule.weight_to_g is not None:
        if weight_g is None:
            return False
        if rule.weight_from_g is not None and weight_g < rule.weight_from_g:
            return False
        return not (rule.weight_to_g is not None and weight_g >= rule.weight_to_g)
    if rule.length_from_mm is not None or rule.length_to_mm is not None:
        if length_mm is None:
            return False
        if rule.length_from_mm is not None and length_mm < rule.length_from_mm:
            return False
        return not (rule.length_to_mm is not None and length_mm >= rule.length_to_mm)
    # A rule that names no band is about every animal of its species.
    return True


def _need(rule: HousingRule, length_mm: int | None) -> Need:
    """Work out what the rule asks for, from whichever of its two forms applies."""
    sides: list[int] = []
    from_length = False
    if rule.min_width_mm is not None and rule.min_depth_mm is not None:
        sides = [rule.min_width_mm, rule.min_depth_mm]
    if (
        length_mm is not None
        and rule.length_factor_tenths is not None
        and rule.width_factor_tenths is not None
    ):
        factored = [
            length_mm * rule.length_factor_tenths // TENTHS,
            length_mm * rule.width_factor_tenths // TENTHS,
        ]
        # A rule may state both, and the keeper is owed the more demanding one.
        if not sides or max(factored) * min(factored) > max(sides) * min(sides):
            sides = factored
            from_length = True

    area = rule.min_floor_area_cm2
    if sides:
        from_sides = max(sides) * min(sides) // SQUARE_MM_PER_CM2
        area = from_sides if area is None else max(area, from_sides)
    return Need(
        long_mm=max(sides) if sides else None,
        short_mm=min(sides) if sides else None,
        area_cm2=area,
        from_length=from_length,
    )


def rule_for(
    session: Session, species_id: int, weight_g: int | None, length_mm: int | None
) -> HousingRule | None:
    """Return the rule that covers an animal of this species and size."""
    covering = [
        rule
        for rule in session.scalars(
            select(HousingRule)
            .where(HousingRule.species_id == species_id)
            .order_by(HousingRule.code)
        )
        if _covers(rule, weight_g, length_mm)
    ]
    if not covering:
        return None
    # More than one rule can cover the same animal once a keeper has added their
    # own. The one asking for the most room is the one worth being told about.
    return max(covering, key=lambda rule: _need(rule, length_mm).area_cm2 or 0)


def judge(session: Session, animal: Animal, enclosure: Enclosure) -> Verdict:
    """Say whether this animal belongs in this place, without deciding anything."""
    weight_g = latest_weight_g(session, animal.id)
    length_mm = latest_length_mm(session, animal.id)
    floor = floor_of(session, enclosure)
    rule = rule_for(session, animal.species_id, weight_g, length_mm)
    need = _need(rule, length_mm) if rule is not None else Need(None, None, None, False)

    any_rule = select(HousingRule.id).where(HousingRule.species_id == animal.species_id)
    has_rules = session.scalar(any_rule) is not None
    return _verdict(rule, need, floor, weight_g, length_mm, has_rules)


def _floors(session: Session, places: list[Enclosure]) -> dict[int, Floor]:
    """Return the floor of every place named, with one query per rack rather than per box."""
    columns: dict[tuple[int, int], RackColumn] = {}
    rack_ids = {place.rack_id for place in places if place.rack_id is not None}
    if rack_ids:
        for column in session.scalars(select(RackColumn).where(RackColumn.rack_id.in_(rack_ids))):
            columns[(column.rack_id, column.index)] = column

    floors: dict[int, Floor] = {}
    for place in places:
        if place.floor_width_mm is not None and place.floor_depth_mm is not None:
            floors[place.id] = Floor(place.floor_width_mm, place.floor_depth_mm)
            continue
        column = (
            columns.get((place.rack_id, place.column))
            if place.rack_id is not None and place.column is not None
            else None
        )
        floors[place.id] = (
            Floor(column.box_width_mm, column.box_depth_mm)
            if column is not None
            else Floor(place.floor_width_mm, place.floor_depth_mm)
        )
    return floors


def _verdict(
    rule: HousingRule | None,
    need: Need,
    floor: Floor,
    weight_g: int | None,
    length_mm: int | None,
    has_rules: bool,
) -> Verdict:
    """Turn what is known about one animal and one place into an answer."""
    if rule is None:
        code = NO_SIZE if has_rules else NO_RULE
    elif not need.known:
        code = NO_SIZE
    elif not floor.known:
        code = NO_FLOOR
    elif (
        (need.long_mm is not None and floor.long_mm < need.long_mm)  # type: ignore[operator]
        or (need.short_mm is not None and floor.short_mm < need.short_mm)  # type: ignore[operator]
        or (need.area_cm2 is not None and floor.area_cm2 < need.area_cm2)  # type: ignore[operator]
    ):
        code = TOO_SMALL
    else:
        code = FITS
    return Verdict(
        code=code, rule=rule, floor=floor, need=need, weight_g=weight_g, length_mm=length_mm
    )


def judge_all(
    session: Session, animal: Animal, places: list[Enclosure] | None = None
) -> dict[int, Verdict]:
    """Judge one animal against every place at once.

    Used where a list of places is being drawn. Doing it one place at a time
    would re-read the same rack's columns for every box in it.
    """
    everywhere = (
        places
        if places is not None
        else list(session.scalars(select(Enclosure).order_by(Enclosure.name)))
    )
    weight_g = latest_weight_g(session, animal.id)
    length_mm = latest_length_mm(session, animal.id)
    rules = list(
        session.scalars(
            select(HousingRule)
            .where(HousingRule.species_id == animal.species_id)
            .order_by(HousingRule.code)
        )
    )
    covering = [rule for rule in rules if _covers(rule, weight_g, length_mm)]
    rule = (
        max(covering, key=lambda item: _need(item, length_mm).area_cm2 or 0) if covering else None
    )
    need = _need(rule, length_mm) if rule is not None else Need(None, None, None, False)
    floors = _floors(session, everywhere)
    return {
        place.id: _verdict(rule, need, floors[place.id], weight_g, length_mm, bool(rules))
        for place in everywhere
    }


@dataclass(frozen=True)
class Outgrown:
    """One animal in a place the rules say is too small for it."""

    animal: Animal
    enclosure: Enclosure
    verdict: Verdict


def outgrown(session: Session) -> list[Outgrown]:
    """Return every animal living somewhere the rules say it has outgrown.

    An animal grows into this on its own, without anybody moving it, which is
    exactly why it belongs on the first screen rather than on a form.
    """
    places = {
        place.id: place for place in session.scalars(select(Enclosure).order_by(Enclosure.name))
    }
    if not places:
        return []
    floors = _floors(session, list(places.values()))
    rules_by_species: dict[int, list[HousingRule]] = {}
    for rule in session.scalars(select(HousingRule).order_by(HousingRule.code)):
        rules_by_species.setdefault(rule.species_id, []).append(rule)

    found: list[Outgrown] = []
    for animal in session.scalars(
        select(Animal)
        .where(Animal.deleted_at.is_(None), Animal.enclosure_id.is_not(None))
        .order_by(Animal.uid)
    ):
        place = places.get(animal.enclosure_id)  # type: ignore[arg-type]
        if place is None:
            continue
        rules = rules_by_species.get(animal.species_id, [])
        if not rules:
            continue
        weight_g = latest_weight_g(session, animal.id)
        length_mm = latest_length_mm(session, animal.id)
        covering = [rule for rule in rules if _covers(rule, weight_g, length_mm)]
        if not covering:
            continue
        rule = max(covering, key=lambda item: _need(item, length_mm).area_cm2 or 0)
        verdict = _verdict(
            rule, _need(rule, length_mm), floors[place.id], weight_g, length_mm, True
        )
        if verdict.too_small:
            found.append(Outgrown(animal=animal, enclosure=place, verdict=verdict))
    return found


def occupants(session: Session, enclosure_id: int) -> list[Animal]:
    """Return the animals living in one place."""
    return list(
        session.scalars(
            select(Animal)
            .where(Animal.enclosure_id == enclosure_id, Animal.deleted_at.is_(None))
            .order_by(Animal.uid)
        )
    )


def history(session: Session, animal_id: int, limit: int | None = None) -> list[Placement]:
    """Return where an animal has been, most recent first."""
    statement = (
        select(Placement)
        .where(Placement.animal_id == animal_id)
        .order_by(Placement.moved_at.desc(), Placement.id.desc())
    )
    if limit is not None:
        statement = statement.limit(limit)
    return list(session.scalars(statement))


def move(
    session: Session,
    animal: Animal,
    enclosure: Enclosure | None,
    reason: PlacementReason = PlacementReason.MOVE,
    note: str | None = None,
    at: datetime | None = None,
) -> Placement:
    """Put an animal somewhere, and write down that it happened.

    Passing no place takes the animal out of the housing without putting it
    anywhere — which is what a sale or a death is, and is why the column is
    nullable.
    """
    moment = at or datetime.now(UTC)
    animal.enclosure_id = enclosure.id if enclosure is not None else None
    record = Placement(
        animal_id=animal.id,
        enclosure_id=enclosure.id if enclosure is not None else None,
        moved_at=moment,
        reason=reason,
        note=(note or None),
    )
    session.add(record)
    session.flush()
    return record


__all__ = [
    "FITS",
    "NO_FLOOR",
    "NO_RULE",
    "NO_SIZE",
    "REASON_GONE",
    "REASON_SAME_PLACE",
    "REASON_TOO_SMALL",
    "TOO_SMALL",
    "Floor",
    "Need",
    "Outgrown",
    "Verdict",
    "floor_of",
    "history",
    "judge",
    "judge_all",
    "latest_length_mm",
    "latest_weight_g",
    "move",
    "occupants",
    "outgrown",
    "rule_for",
]
