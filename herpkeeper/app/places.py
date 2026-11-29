"""Changing one place from its own screen, instead of editing a file.

The housing description is how a collection is built: twenty boxes in a rack
are twenty lines of YAML and one upload. It is not how a collection is
corrected. A keeper who has just noticed that the middle terrarium is 460 mm
deep and not 560 should not have to find a file, edit it, and read it back in;
and a target range worked out from a fortnight of readings is typed where the
readings are, on the box's own card.

So this is the other half of the housing: the file makes places, the screens
change them. Nothing here creates a cabinet or a rack, because their geometry
is what the drawings are made of and a wrong figure there is a wrong picture of
a keeper's own furniture.

Everything is checked before it is written and every refusal is a code the
screen turns into a sentence, so nothing long or accented ends up in a query
string.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import (
    EnclosureKind,
    EntityRole,
    EntityScope,
    MaintenanceKind,
    Season,
)
from app.models import (
    ClimateTarget,
    Enclosure,
    EntityBinding,
    MaintenanceItem,
    MaintenanceLog,
    Species,
    Substrate,
)

# Why a change was refused.
REASON_NAME: Final[str] = "name"
REASON_TAKEN: Final[str] = "taken"
REASON_KIND: Final[str] = "kind"
REASON_FLOOR: Final[str] = "floor"
REASON_FLOOR_FROM_RACK: Final[str] = "floor_from_rack"
REASON_ROLE: Final[str] = "role"
REASON_SEASON: Final[str] = "season"
REASON_RANGE: Final[str] = "range"
REASON_ORDER: Final[str] = "order"
REASON_ENTITY: Final[str] = "entity"
REASON_INTERVAL: Final[str] = "interval"
REASON_DATE: Final[str] = "date"
REASON_SUBSTRATE: Final[str] = "substrate"

MAX_NAME: Final[int] = 64
MAX_LABEL: Final[int] = 64
MAX_NOTES: Final[int] = 2000
# A floor no smaller than a matchbox and no larger than a room.
MIN_FLOOR_MM: Final[int] = 20
MAX_FLOOR_MM: Final[int] = 5000
# Tenths, so -100 is -10 °C and 1000 is 100 °C or 100 %.
MIN_TENTHS: Final[int] = -400
MAX_TENTHS: Final[int] = 1000
MAX_INTERVAL_DAYS: Final[int] = 3650
EARLIEST_DATE: Final[date] = date(2000, 1, 1)

# domain.object_id, which is all Home Assistant guarantees about an entity id.
ENTITY_PATTERN: Final[re.Pattern[str]] = re.compile(r"^[a-z][a-z0-9_]*\.[a-z0-9_]+$")
NAME_PATTERN: Final[re.Pattern[str]] = re.compile(r"^[^\s/\\][^/\\]{0,63}$")


class PlaceError(Exception):
    """A change that cannot be made, carrying the reason it was refused."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class PlaceForm:
    """What a keeper typed about one place."""

    name: str
    kind: EnclosureKind
    floor_width_mm: int | None
    floor_depth_mm: int | None
    notes: str | None
    intended_for: str | None = None
    intended_species_id: int | None = None


# Who a place is meant for. Not said is allowed and counts as neither.
INTENDED: Final[tuple[str, ...]] = ("adult", "young")


def intended(raw: Any) -> str | None:  # noqa: ANN401
    """Return who a place is meant for, from a form value, or None for not said."""
    value = str(raw or "").strip()
    return value if value in INTENDED else None


def intended_species(session: Session, raw: Any) -> int | None:  # noqa: ANN401
    """Return the species a place is meant for, from a form value, or None.

    An id that is not a whole number or names no species is taken as not said
    rather than refused: the select only ever offers real species, so anything
    else is a stale page, and a stale page should not cost the rest of the form.
    """
    text = str(raw or "").strip()
    if not text.isdigit():
        return None
    species_id = int(text)
    return species_id if session.get(Species, species_id) is not None else None


def _text(raw: Any, limit: int) -> str:  # noqa: ANN401
    return str(raw or "").strip()[:limit]


def _whole(raw: Any, low: int, high: int, reason: str) -> int | None:  # noqa: ANN401
    """Return a whole number inside its bounds, or None when nothing was typed."""
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        value = int(text)
    except ValueError as error:
        raise PlaceError(reason) from error
    if not low <= value <= high:
        raise PlaceError(reason)
    return value


def _tenths(raw: Any) -> int | None:  # noqa: ANN401
    """Turn what was typed into whole tenths, taking a comma for a decimal point."""
    text = str(raw or "").strip().replace(",", ".")
    if not text:
        return None
    try:
        value = Decimal(text)
    except InvalidOperation as error:
        raise PlaceError(REASON_RANGE) from error
    tenths = int((value * 10).to_integral_value())
    if not MIN_TENTHS <= tenths <= MAX_TENTHS:
        raise PlaceError(REASON_RANGE)
    return tenths


def _member[E](raw: Any, enum: type[E], reason: str) -> E:  # noqa: ANN401
    try:
        return enum(str(raw or ""))  # type: ignore[call-arg]
    except ValueError as error:
        raise PlaceError(reason) from error


def parse_place(form: Any) -> PlaceForm:  # noqa: ANN401
    """Read one place out of a form, refusing anything that will not do."""
    name = _text(form.get("name"), MAX_NAME)
    if not name or not NAME_PATTERN.match(name):
        raise PlaceError(REASON_NAME)
    kind = _member(form.get("kind"), EnclosureKind, REASON_KIND)
    width = _whole(form.get("floor_width_mm"), MIN_FLOOR_MM, MAX_FLOOR_MM, REASON_FLOOR)
    depth = _whole(form.get("floor_depth_mm"), MIN_FLOOR_MM, MAX_FLOOR_MM, REASON_FLOOR)
    if (width is None) != (depth is None):
        # Half a floor is not a floor. One side alone tells nobody anything and
        # would leave the size check answering "not measured" anyway.
        raise PlaceError(REASON_FLOOR)
    return PlaceForm(
        name=name,
        kind=kind,
        floor_width_mm=width,
        floor_depth_mm=depth,
        notes=_text(form.get("notes"), MAX_NOTES) or None,
        intended_for=intended(form.get("intended_for")),
        intended_species_id=_species_id(form.get("intended_species_id")),
    )


def _species_id(raw: Any) -> int | None:  # noqa: ANN401
    text = str(raw or "").strip()
    return int(text) if text.isdigit() else None


def mark_rack(
    session: Session,
    rack_id: int,
    raw: Any,  # noqa: ANN401
    species_raw: Any = None,  # noqa: ANN401
) -> int:
    """Say for every box of a rack who and which species it is meant for.

    Return how many boxes were marked.
    """
    value = intended(raw)
    species_id = intended_species(session, species_raw)
    boxes = list(session.scalars(select(Enclosure).where(Enclosure.rack_id == rack_id)))
    for box in boxes:
        box.intended_for = value
        box.intended_species_id = species_id
    session.flush()
    return len(boxes)


def save_place(session: Session, enclosure: Enclosure, form: PlaceForm) -> Enclosure:
    """Write the changed place, refusing a name another place already has."""
    clash = session.scalar(
        select(Enclosure).where(Enclosure.name == form.name, Enclosure.id != enclosure.id)
    )
    if clash is not None:
        raise PlaceError(REASON_TAKEN)
    if enclosure.rack_id is not None and form.floor_width_mm is not None:
        # A box in a rack is the tub the column holds. Letting one box claim its
        # own floor would make the rack's own figures a lie for that position.
        raise PlaceError(REASON_FLOOR_FROM_RACK)

    enclosure.name = form.name
    enclosure.kind = form.kind
    enclosure.floor_width_mm = form.floor_width_mm
    enclosure.floor_depth_mm = form.floor_depth_mm
    enclosure.notes = form.notes
    enclosure.intended_for = form.intended_for
    enclosure.intended_species_id = (
        form.intended_species_id
        if form.intended_species_id is not None
        and session.get(Species, form.intended_species_id) is not None
        else None
    )
    session.flush()
    return enclosure


def save_target(session: Session, enclosure: Enclosure, form: Any) -> ClimateTarget:  # noqa: ANN401
    """Add or replace one target range for one place.

    Replacing rather than adding: a place has one range per role per season, and
    a keeper typing a second one means the first was wrong.
    """
    role = _member(form.get("role"), EntityRole, REASON_ROLE)
    season = _member(form.get("season") or Season.YEAR_ROUND.value, Season, REASON_SEASON)
    values = {
        "day_min_tenths": _tenths(form.get("day_min")),
        "day_max_tenths": _tenths(form.get("day_max")),
        "night_min_tenths": _tenths(form.get("night_min")),
        "night_max_tenths": _tenths(form.get("night_max")),
    }
    for low, high in (
        ("day_min_tenths", "day_max_tenths"),
        ("night_min_tenths", "night_max_tenths"),
    ):
        if values[low] is not None and values[high] is not None and values[low] > values[high]:
            raise PlaceError(REASON_ORDER)
    if all(value is None for value in values.values()):
        raise PlaceError(REASON_RANGE)

    target = session.scalar(
        select(ClimateTarget).where(
            ClimateTarget.enclosure_id == enclosure.id,
            ClimateTarget.role == role,
            ClimateTarget.season == season,
        )
    )
    if target is None:
        target = ClimateTarget(enclosure_id=enclosure.id, role=role, season=season)
        session.add(target)
    for field, value in values.items():
        setattr(target, field, value)
    target.notes = _text(form.get("notes"), MAX_NOTES) or None
    session.flush()
    return target


def remove_target(session: Session, target: ClimateTarget) -> None:
    """Take a target range away, so the species default applies again."""
    session.delete(target)
    session.flush()


def save_binding(session: Session, enclosure: Enclosure, form: Any) -> EntityBinding:  # noqa: ANN401
    """Attach one Home Assistant entity to one place.

    The entity id is checked for its shape only. Whether it exists is Home
    Assistant's to say, and it says so on the card: an entity that never answers
    shows a dash rather than stopping the screen.
    """
    role = _member(form.get("role"), EntityRole, REASON_ROLE)
    entity_id = _text(form.get("entity_id"), 128).lower()
    if not ENTITY_PATTERN.match(entity_id):
        raise PlaceError(REASON_ENTITY)

    binding = session.scalar(
        select(EntityBinding).where(
            EntityBinding.scope == EntityScope.ENCLOSURE,
            EntityBinding.enclosure_id == enclosure.id,
            EntityBinding.role == role,
        )
    )
    if binding is None:
        binding = EntityBinding(
            scope=EntityScope.ENCLOSURE, enclosure_id=enclosure.id, role=role, entity_id=entity_id
        )
        session.add(binding)
    binding.entity_id = entity_id
    binding.label = _text(form.get("label"), MAX_LABEL) or None
    session.flush()
    return binding


def remove_binding(session: Session, binding: EntityBinding) -> None:
    """Detach an entity from a place."""
    session.delete(binding)
    session.flush()


MAX_POWER_W: Final[int] = 5000
MAX_SPARES: Final[int] = 99
REASON_POWER: Final[str] = "power"
REASON_SPARES: Final[str] = "spares"


def _fill_part(session: Session, item: MaintenanceItem, form: Any) -> None:  # noqa: ANN401
    """Read the fields every part has from a form into it."""
    kind = _member(form.get("kind"), MaintenanceKind, REASON_KIND)
    # Only a substrate part is made of a substrate. The field is on the form
    # for every kind, and a lamp that was left pointing at cedar says nothing.
    substrate_id: int | None = None
    if kind is MaintenanceKind.SUBSTRATE:
        chosen = _whole(form.get("substrate_id"), 1, 2**31 - 1, REASON_SUBSTRATE)
        if chosen is not None and session.get(Substrate, chosen) is None:
            raise PlaceError(REASON_SUBSTRATE)
        substrate_id = chosen
    item.kind = kind
    item.label = _text(form.get("label"), MAX_LABEL) or None
    item.interval_days = _whole(form.get("interval_days"), 1, MAX_INTERVAL_DAYS, REASON_INTERVAL)
    item.installed_on = _date(form.get("installed_on"))
    item.substrate_id = substrate_id
    item.brand = _text(form.get("brand"), MAX_LABEL) or None
    item.model = _text(form.get("model"), MAX_LABEL) or None
    item.power_w = _whole(form.get("power_w"), 1, MAX_POWER_W, REASON_POWER)
    item.warranty_until = _date(form.get("warranty_until"))
    item.spare_count = _whole(form.get("spare_count"), 0, MAX_SPARES, REASON_SPARES) or 0
    if form.get("notes") is not None:
        item.notes = _text(form.get("notes"), MAX_NOTES) or None


def save_part(session: Session, enclosure: Enclosure, form: Any) -> MaintenanceItem:  # noqa: ANN401
    """Add a part that wears out to one place."""
    item = MaintenanceItem(enclosure_id=enclosure.id, spare_count=0)
    _fill_part(session, item, form)
    session.add(item)
    session.flush()
    return item


def update_part(session: Session, item: MaintenanceItem, form: Any) -> MaintenanceItem:  # noqa: ANN401
    """Change what is known about a part: what it is, the piece, the spares."""
    _fill_part(session, item, form)
    session.flush()
    return item


def _date(raw: Any) -> date | None:  # noqa: ANN401
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        value = date.fromisoformat(text)
    except ValueError as error:
        raise PlaceError(REASON_DATE) from error
    if value < EARLIEST_DATE:
        raise PlaceError(REASON_DATE)
    return value


def remove_part(session: Session, item: MaintenanceItem) -> None:
    """Take a part off a place, along with everything recorded about it.

    The history goes first and is flushed before the part is deleted. Leaving
    both to one flush lets the unit of work order them the other way round, and
    the foreign key refuses it.
    """
    for entry in session.scalars(select(MaintenanceLog).where(MaintenanceLog.item_id == item.id)):
        session.delete(entry)
    session.flush()
    session.delete(item)
    session.flush()


__all__ = [
    "REASON_DATE",
    "REASON_ENTITY",
    "REASON_FLOOR",
    "REASON_FLOOR_FROM_RACK",
    "REASON_INTERVAL",
    "REASON_KIND",
    "REASON_NAME",
    "REASON_ORDER",
    "REASON_RANGE",
    "REASON_ROLE",
    "REASON_SEASON",
    "REASON_SUBSTRATE",
    "REASON_TAKEN",
    "PlaceError",
    "PlaceForm",
    "parse_place",
    "remove_binding",
    "remove_part",
    "remove_target",
    "save_binding",
    "save_part",
    "save_place",
    "save_target",
]
