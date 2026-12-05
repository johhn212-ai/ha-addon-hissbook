"""Reading a cabinet out of a form, and refusing what the drawing could not show.

A cabinet is the one thing in this application that is measured against
something a keeper can put a tape on. Its width, its height, its panels and its
plinth are what every elevation is drawn from, so a figure typed wrong here is
not a bad record — it is a picture of furniture that does not exist, with
compartments drawn in places the joiner never cut.

The rules that matter:

*Shrinking a cabinet is refused while a compartment would end up outside it.*
The compartments are named, so the keeper moves or removes them first. Silently
leaving a compartment hanging past the side of its own cabinet is how a drawing
stops being a drawing of anything.

*A compartment that holds an animal is not removed.* A terrarium compartment
owns the enclosure made for it, so taking the compartment away takes the box
with it; that is refused while somebody lives in it.

*A rack compartment is only detached.* The rack, its columns and its boxes go on
existing — they are simply not placed in a cabinet any more. Deleting a rack is
its own button on the rack's own screen.

The geometry itself — what fits, what overlaps, what a compartment is allowed to
hold — is ``app.housing.validate_compartment`` and is not repeated here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.digits import is_whole
from app.enums import CompartmentKind
from app.housing import add_compartment, interior_of, validate_compartment
from app.models import Animal, Cabinet, Compartment, Enclosure, EntityBinding, Rack

REASON_NAME: Final[str] = "name"
REASON_TAKEN: Final[str] = "taken"
REASON_SIZE: Final[str] = "size"
REASON_PANEL: Final[str] = "panel"
REASON_PLINTH: Final[str] = "plinth"
REASON_DEPTH: Final[str] = "depth"
REASON_OUTSIDE: Final[str] = "outside"
REASON_KIND: Final[str] = "kind"
REASON_PLACE: Final[str] = "place"
REASON_TARGET: Final[str] = "target"
REASON_GEOMETRY: Final[str] = "geometry"
REASON_OCCUPIED: Final[str] = "occupied"

MAX_NAME: Final[int] = 32
MAX_LABEL: Final[int] = 64
MIN_CABINET_MM: Final[int] = 100
MAX_CABINET_WIDTH_MM: Final[int] = 10_000
MAX_CABINET_HEIGHT_MM: Final[int] = 5_000
MAX_PANEL_MM: Final[int] = 100
MAX_PLINTH_MM: Final[int] = 500
MIN_DEPTH_MM: Final[int] = 50
MAX_DEPTH_MM: Final[int] = 2_000
MAX_LEVEL: Final[int] = 40
MAX_COMPARTMENT_MM: Final[int] = 10_000


class CabinetFormError(Exception):
    """A cabinet that cannot be saved, carrying the reason and what it names."""

    def __init__(self, reason: str, names: list[str] | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.names = names or []


@dataclass
class CabinetShape:
    """What a keeper typed about a cabinet."""

    name: str
    label: str | None
    width_mm: int
    height_mm: int
    depth_front_mm: int | None
    depth_back_mm: int | None
    panel_mm: int
    plinth_mm: int
    location: str | None
    notes: str | None


def _text(raw: Any, limit: int) -> str:  # noqa: ANN401
    return str(raw or "").strip()[:limit]


def _whole(raw: Any, low: int, high: int, reason: str) -> int:  # noqa: ANN401
    try:
        value = int(str(raw or "").strip())
    except ValueError as error:
        raise CabinetFormError(reason) from error
    if not low <= value <= high:
        raise CabinetFormError(reason)
    return value


def _optional(raw: Any, low: int, high: int, reason: str) -> int | None:  # noqa: ANN401
    if str(raw or "").strip() == "":
        return None
    return _whole(raw, low, high, reason)


def parse_cabinet(form: Any) -> CabinetShape:  # noqa: ANN401
    """Read a cabinet out of a form, refusing a figure no cabinet could have."""
    name = _text(form.get("name"), MAX_NAME)
    if not name:
        raise CabinetFormError(REASON_NAME)

    width = _whole(form.get("width_mm"), MIN_CABINET_MM, MAX_CABINET_WIDTH_MM, REASON_SIZE)
    height = _whole(form.get("height_mm"), MIN_CABINET_MM, MAX_CABINET_HEIGHT_MM, REASON_SIZE)
    panel = _whole(form.get("panel_mm"), 0, MAX_PANEL_MM, REASON_PANEL)
    plinth = _whole(form.get("plinth_mm"), 0, MAX_PLINTH_MM, REASON_PLINTH)
    if 2 * panel >= width or plinth + 2 * panel >= height:
        # Panels thicker than the cabinet leave no inside to put anything in.
        raise CabinetFormError(REASON_PANEL)

    return CabinetShape(
        name=name,
        label=_text(form.get("label"), MAX_LABEL) or None,
        width_mm=width,
        height_mm=height,
        depth_front_mm=_optional(
            form.get("depth_front_mm"), MIN_DEPTH_MM, MAX_DEPTH_MM, REASON_DEPTH
        ),
        depth_back_mm=_optional(
            form.get("depth_back_mm"), MIN_DEPTH_MM, MAX_DEPTH_MM, REASON_DEPTH
        ),
        panel_mm=panel,
        plinth_mm=plinth,
        location=_text(form.get("location"), 128) or None,
        notes=_text(form.get("notes"), 2000) or None,
    )


def _outside(session: Session, cabinet: Cabinet, shape: CabinetShape) -> list[str]:
    """Return the compartments that would not fit a cabinet of this size."""
    trial = Cabinet(
        name=cabinet.name,
        width_mm=shape.width_mm,
        height_mm=shape.height_mm,
        panel_mm=shape.panel_mm,
        plinth_mm=shape.plinth_mm,
    )
    interior = interior_of(trial)
    return sorted(
        compartment.label or f"#{compartment.id}"
        for compartment in session.scalars(
            select(Compartment).where(Compartment.cabinet_id == cabinet.id)
        )
        if compartment.x_mm + compartment.width_mm > interior.width_mm
        or compartment.y_mm + compartment.height_mm > interior.height_mm
    )


def save_cabinet(session: Session, cabinet: Cabinet, shape: CabinetShape) -> Cabinet:
    """Save a cabinet's measurements, refusing one its compartments cannot fit."""
    clash = session.scalar(
        select(Cabinet).where(Cabinet.name == shape.name, Cabinet.id != cabinet.id)
    )
    if clash is not None:
        raise CabinetFormError(REASON_TAKEN)

    hanging = _outside(session, cabinet, shape)
    if hanging:
        raise CabinetFormError(REASON_OUTSIDE, hanging)

    cabinet.name = shape.name
    cabinet.label = shape.label
    cabinet.width_mm = shape.width_mm
    cabinet.height_mm = shape.height_mm
    cabinet.depth_front_mm = shape.depth_front_mm
    cabinet.depth_back_mm = shape.depth_back_mm
    cabinet.panel_mm = shape.panel_mm
    cabinet.plinth_mm = shape.plinth_mm
    cabinet.location = shape.location
    cabinet.notes = shape.notes
    session.flush()
    return cabinet


def parse_compartment(session: Session, cabinet: Cabinet, form: Any) -> Compartment:  # noqa: ANN401
    """Read one compartment out of a form."""
    try:
        kind = CompartmentKind(str(form.get("kind") or ""))
    except ValueError as error:
        raise CabinetFormError(REASON_KIND) from error

    compartment = Compartment(
        cabinet_id=cabinet.id,
        kind=kind,
        label=_text(form.get("label"), MAX_LABEL) or None,
        level=_whole(form.get("level"), 1, MAX_LEVEL, REASON_PLACE),
        column=_whole(form.get("column") or 1, 1, MAX_LEVEL, REASON_PLACE),
        x_mm=_whole(form.get("x_mm") or 0, 0, MAX_COMPARTMENT_MM, REASON_GEOMETRY),
        y_mm=_whole(form.get("y_mm") or 0, 0, MAX_COMPARTMENT_MM, REASON_GEOMETRY),
        width_mm=_whole(form.get("width_mm"), 1, MAX_COMPARTMENT_MM, REASON_GEOMETRY),
        height_mm=_whole(form.get("height_mm"), 1, MAX_COMPARTMENT_MM, REASON_GEOMETRY),
        notes=_text(form.get("notes"), 2000) or None,
    )

    if kind is CompartmentKind.RACK:
        raw = str(form.get("rack_id") or "").strip()
        if not is_whole(raw):
            raise CabinetFormError(REASON_TARGET)
        rack = session.get(Rack, int(raw))
        if rack is None:
            raise CabinetFormError(REASON_TARGET)
        taken = session.scalar(select(Compartment).where(Compartment.rack_id == rack.id))
        if taken is not None:
            # A rack stands in one cabinet, not two.
            raise CabinetFormError(REASON_TARGET, [rack.label or rack.name])
        compartment.rack_id = rack.id
    return compartment


def add(session: Session, cabinet: Cabinet, compartment: Compartment) -> Compartment:
    """Put a compartment into a cabinet once the geometry allows it.

    The compartment is created before it is checked, which looks backwards and
    is not: a terrarium compartment has no enclosure until ``add_compartment``
    makes one for it, and one of the rules is that a compartment for animals
    has to hold something. Checking first would refuse every new terrarium.
    Nothing is committed here, so a refusal is rolled back whole.
    """
    place = session.scalar(
        select(Compartment).where(
            Compartment.cabinet_id == cabinet.id,
            Compartment.level == compartment.level,
            Compartment.column == compartment.column,
        )
    )
    if place is not None:
        raise CabinetFormError(REASON_PLACE)

    made = add_compartment(session, cabinet, compartment)
    problems = validate_compartment(session, cabinet, made)
    if problems:
        raise CabinetFormError(REASON_GEOMETRY, problems)
    return made


def remove(session: Session, compartment: Compartment) -> None:
    """Take a compartment out, keeping any rack and refusing an occupied box."""
    enclosure_id = compartment.enclosure_id
    if enclosure_id is not None:
        living = list(
            session.scalars(
                select(Animal).where(
                    Animal.enclosure_id == enclosure_id, Animal.deleted_at.is_(None)
                )
            )
        )
        if living:
            raise CabinetFormError(
                REASON_OCCUPIED, sorted(animal.name or animal.uid for animal in living)
            )

    for binding in session.scalars(
        select(EntityBinding).where(EntityBinding.compartment_id == compartment.id)
    ):
        session.delete(binding)
    session.flush()
    session.delete(compartment)
    session.flush()

    # A rack goes on existing without a cabinet; the enclosure a terrarium
    # compartment owns does not, because nothing else points at it.
    if enclosure_id is not None:
        enclosure = session.get(Enclosure, enclosure_id)
        if enclosure is not None:
            for binding in session.scalars(
                select(EntityBinding).where(EntityBinding.enclosure_id == enclosure.id)
            ):
                session.delete(binding)
            session.flush()
            session.delete(enclosure)
    session.flush()


__all__ = [
    "REASON_DEPTH",
    "REASON_GEOMETRY",
    "REASON_KIND",
    "REASON_NAME",
    "REASON_OCCUPIED",
    "REASON_OUTSIDE",
    "REASON_PANEL",
    "REASON_PLACE",
    "REASON_PLINTH",
    "REASON_SIZE",
    "REASON_TAKEN",
    "REASON_TARGET",
    "CabinetFormError",
    "CabinetShape",
    "add",
    "parse_cabinet",
    "parse_compartment",
    "remove",
    "save_cabinet",
]
