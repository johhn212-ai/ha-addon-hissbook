"""Cabinets and their compartments, measured so they can be drawn as they stand.

A keeper's housing is rarely one uniform rack. It is a cabinet with a terrarium
across the middle, an incubator beside a second terrarium, a column of tubs at
the bottom and a compartment full of wiring. Everything here is millimetres
taken from the same figures a joiner works to, which is why an elevation drawn
from this data is the keeper's own cabinet rather than a diagram of one.

The origin of a compartment is the inner bottom left corner of the cabinet and
y grows upwards, the way a drawing is read: the floor of a terrarium sits at
1000 mm. Turning that into a picture is the drawing's job, not the database's.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import CompartmentKind, EnclosureKind
from app.i18n import N_, gettext
from app.models import Animal, Cabinet, Compartment, Enclosure, EntityBinding, Rack
from app.racks import (
    BoxSlot,
    box_height_mm,
    column_offsets_mm,
    delete_rack,
    load_columns,
    position_code,
    rack_view,
    required_height_mm,
    required_width_mm,
)

ANIMAL_KINDS: Final[frozenset[CompartmentKind]] = frozenset(
    {CompartmentKind.TERRARIUM, CompartmentKind.RACK, CompartmentKind.INCUBATOR}
)

ERROR_OUTSIDE: Final[str] = N_(
    "The compartment does not fit: it needs {needed} mm of the {available} mm there are."
)
ERROR_OVERLAP: Final[str] = N_("The compartment overlaps {label}.")
ERROR_RACK_ONLY: Final[str] = N_("Only a rack compartment can hold a rack.")
ERROR_ENCLOSURE_ONLY: Final[str] = N_(
    "Only a terrarium or an incubator compartment can hold an enclosure."
)
ERROR_NEEDS_TARGET: Final[str] = N_("A compartment for animals has to hold something.")


@dataclass(frozen=True)
class Interior:
    """The usable box inside a cabinet, in millimetres from its bottom left."""

    x_mm: int
    y_mm: int
    width_mm: int
    height_mm: int


def interior_of(cabinet: Cabinet) -> Interior:
    """Return the space inside a cabinet, once its panels and plinth are taken off."""
    return Interior(
        x_mm=cabinet.panel_mm,
        y_mm=cabinet.plinth_mm + cabinet.panel_mm,
        width_mm=max(cabinet.width_mm - 2 * cabinet.panel_mm, 0),
        height_mm=max(
            cabinet.height_mm - cabinet.plinth_mm - 2 * cabinet.panel_mm,
            0,
        ),
    )


def _overlaps(first: Compartment, x_mm: int, y_mm: int, width_mm: int, height_mm: int) -> bool:
    return (
        x_mm < first.x_mm + first.width_mm
        and first.x_mm < x_mm + width_mm
        and y_mm < first.y_mm + first.height_mm
        and first.y_mm < y_mm + height_mm
    )


def validate_compartment(session: Session, cabinet: Cabinet, compartment: Compartment) -> list[str]:
    """Return the reasons a compartment cannot sit where it is being put."""
    problems: list[str] = []
    interior = interior_of(cabinet)

    if compartment.x_mm + compartment.width_mm > interior.width_mm:
        problems.append(
            gettext(ERROR_OUTSIDE).format(
                needed=compartment.x_mm + compartment.width_mm, available=interior.width_mm
            )
        )
    if compartment.y_mm + compartment.height_mm > interior.height_mm:
        problems.append(
            gettext(ERROR_OUTSIDE).format(
                needed=compartment.y_mm + compartment.height_mm, available=interior.height_mm
            )
        )

    others = session.scalars(select(Compartment).where(Compartment.cabinet_id == cabinet.id))
    for other in others:
        if other.id == compartment.id:
            continue
        if _overlaps(
            other, compartment.x_mm, compartment.y_mm, compartment.width_mm, compartment.height_mm
        ):
            problems.append(gettext(ERROR_OVERLAP).format(label=other.label or f"#{other.id}"))

    if compartment.rack_id is not None and compartment.kind is not CompartmentKind.RACK:
        problems.append(gettext(ERROR_RACK_ONLY))
    if compartment.enclosure_id is not None and compartment.kind not in {
        CompartmentKind.TERRARIUM,
        CompartmentKind.INCUBATOR,
    }:
        problems.append(gettext(ERROR_ENCLOSURE_ONLY))
    if (
        compartment.kind in ANIMAL_KINDS
        and compartment.rack_id is None
        and compartment.enclosure_id is None
    ):
        problems.append(gettext(ERROR_NEEDS_TARGET))
    return problems


def add_compartment(session: Session, cabinet: Cabinet, compartment: Compartment) -> Compartment:
    """Put a compartment into a cabinet, creating its enclosure when it needs one.

    A terrarium or an incubator is one enclosure, so the compartment gets one
    made for it under the compartment's own label. A rack compartment points at
    a rack that already exists.
    """
    compartment.cabinet_id = cabinet.id
    if (
        compartment.kind in {CompartmentKind.TERRARIUM, CompartmentKind.INCUBATOR}
        and compartment.enclosure_id is None
    ):
        kind = (
            EnclosureKind.TERRARIUM
            if compartment.kind is CompartmentKind.TERRARIUM
            else EnclosureKind.INCUBATOR
        )
        enclosure = Enclosure(
            name=compartment.label or f"{cabinet.name}-{compartment.level}-{compartment.column}",
            kind=kind,
        )
        session.add(enclosure)
        session.flush()
        compartment.enclosure_id = enclosure.id
    session.add(compartment)
    session.flush()
    return compartment


def build_level(
    session: Session,
    cabinet: Cabinet,
    level: int,
    y_mm: int,
    height_mm: int,
    sections: list[tuple[CompartmentKind, str | None, int]],
) -> list[Compartment]:
    """Fill one level of a cabinet with sections given left to right.

    Each section is its kind, its label and its clear width; the gap the
    cabinet's panels take between sections is added automatically. This is what
    the level builder in the interface calls, so a keeper types four widths
    rather than eight coordinates.
    """
    created: list[Compartment] = []
    cursor = 0
    for position, (kind, label, width_mm) in enumerate(sections, start=1):
        compartment = Compartment(
            cabinet_id=cabinet.id,
            level=level,
            column=position,
            kind=kind,
            label=label,
            x_mm=cursor,
            y_mm=y_mm,
            width_mm=width_mm,
            height_mm=height_mm,
        )
        created.append(add_compartment(session, cabinet, compartment))
        cursor += width_mm + cabinet.panel_mm
    session.flush()
    return created


@dataclass(frozen=True)
class CompartmentRect:
    """One compartment placed in the cabinet, ready to draw.

    The coordinates are absolute millimetres inside the cabinet's outer box,
    still measured from its bottom left, so a drawing only has to flip y.
    """

    compartment: Compartment
    x_mm: int
    y_mm: int
    width_mm: int
    height_mm: int
    enclosure: Enclosure | None = None
    rack: Rack | None = None
    animal: Animal | None = None
    boxes: list[BoxSlot] = field(default_factory=list)
    reserve_mm: int = 0
    # Everyone living in the enclosure, ``animal`` being the first of them.
    animals: tuple[Animal, ...] = ()

    @property
    def residents(self) -> tuple[Animal, ...]:
        """Everyone living in this compartment's enclosure, in order of their codes."""
        if self.animals:
            return self.animals
        return (self.animal,) if self.animal is not None else ()

    @property
    def names(self) -> str:
        """The names of everyone living here, joined for a label."""
        return ", ".join(animal.name or animal.uid for animal in self.residents)

    @property
    def holds_animals(self) -> bool:
        """Whether this compartment is part of the collection at all."""
        return self.compartment.kind in ANIMAL_KINDS

    @property
    def places(self) -> int:
        """How many animals this compartment has room for."""
        if self.rack is not None:
            return len(self.boxes)
        return 1 if self.holds_animals else 0

    @property
    def occupied(self) -> int:
        """How many of those places hold an animal."""
        if self.rack is not None:
            return sum(1 for box in self.boxes if box.occupied)
        return 1 if self.animal is not None else 0


@dataclass(frozen=True)
class CabinetElevation:
    """A cabinet and everything in it, in millimetres, bottom left origin."""

    cabinet: Cabinet
    interior: Interior
    compartments: list[CompartmentRect]

    @property
    def width_mm(self) -> int:
        """The cabinet's outer width."""
        return self.cabinet.width_mm

    @property
    def height_mm(self) -> int:
        """The cabinet's outer height."""
        return self.cabinet.height_mm

    @property
    def places(self) -> int:
        """How many places for animals the cabinet has."""
        return sum(rect.places for rect in self.compartments)

    @property
    def occupied(self) -> int:
        """How many of those places hold an animal."""
        return sum(rect.occupied for rect in self.compartments)

    @property
    def free(self) -> int:
        """How many places are empty."""
        return self.places - self.occupied


def elevation(session: Session, cabinet: Cabinet) -> CabinetElevation:
    """Return the cabinet laid out in millimetres, with its racks subdivided."""
    interior = interior_of(cabinet)
    compartments = list(
        session.scalars(
            select(Compartment)
            .where(Compartment.cabinet_id == cabinet.id)
            .order_by(Compartment.level, Compartment.column)
        )
    )

    rects: list[CompartmentRect] = []
    for compartment in compartments:
        absolute_x = interior.x_mm + compartment.x_mm
        absolute_y = interior.y_mm + compartment.y_mm

        enclosure = (
            session.get(Enclosure, compartment.enclosure_id)
            if compartment.enclosure_id is not None
            else None
        )
        rack = session.get(Rack, compartment.rack_id) if compartment.rack_id is not None else None

        boxes: list[BoxSlot] = []
        animal: Animal | None = None
        animals: tuple[Animal, ...] = ()
        reserve = 0
        if rack is not None:
            view = rack_view(session, rack)
            reserve = max(compartment.height_mm - required_height_mm(rack), 0)
            for row in view.shelves:
                for slot in row:
                    boxes.append(
                        BoxSlot(
                            shelf=slot.shelf,
                            column=slot.column,
                            code=slot.code,
                            enclosure=slot.enclosure,
                            animal=slot.animal,
                            animals=slot.animals,
                            definition=slot.definition,
                            x_mm=absolute_x + slot.x_mm,
                            y_mm=absolute_y + slot.y_mm,
                            width_mm=slot.width_mm,
                            height_mm=slot.height_mm,
                        )
                    )
        elif enclosure is not None:
            animals = tuple(
                session.scalars(
                    select(Animal)
                    .where(Animal.enclosure_id == enclosure.id, Animal.deleted_at.is_(None))
                    .order_by(Animal.uid)
                )
            )
            animal = animals[0] if animals else None

        rects.append(
            CompartmentRect(
                compartment=compartment,
                x_mm=absolute_x,
                y_mm=absolute_y,
                width_mm=compartment.width_mm,
                height_mm=compartment.height_mm,
                enclosure=enclosure,
                rack=rack,
                animal=animal,
                animals=animals,
                boxes=boxes,
                reserve_mm=reserve,
            )
        )

    return CabinetElevation(cabinet=cabinet, interior=interior, compartments=rects)


def delete_cabinet(session: Session, cabinet: Cabinet) -> None:
    """Remove a cabinet with its compartments, their enclosures and their racks."""
    compartments = list(
        session.scalars(select(Compartment).where(Compartment.cabinet_id == cabinet.id))
    )
    for compartment in compartments:
        for binding in session.scalars(
            select(EntityBinding).where(EntityBinding.compartment_id == compartment.id)
        ):
            session.delete(binding)
    for binding in session.scalars(
        select(EntityBinding).where(EntityBinding.cabinet_id == cabinet.id)
    ):
        session.delete(binding)

    for compartment in compartments:
        rack_id = compartment.rack_id
        enclosure_id = compartment.enclosure_id
        session.delete(compartment)
        session.flush()
        if rack_id is not None:
            rack = session.get(Rack, rack_id)
            if rack is not None:
                delete_rack(session, rack)
        if enclosure_id is not None:
            enclosure = session.get(Enclosure, enclosure_id)
            if enclosure is not None:
                for binding in session.scalars(
                    select(EntityBinding).where(EntityBinding.enclosure_id == enclosure.id)
                ):
                    session.delete(binding)
                session.delete(enclosure)
    session.flush()
    session.delete(cabinet)
    session.flush()


__all__ = [
    "ANIMAL_KINDS",
    "CabinetElevation",
    "CompartmentRect",
    "Interior",
    "add_compartment",
    "box_height_mm",
    "build_level",
    "column_offsets_mm",
    "delete_cabinet",
    "elevation",
    "interior_of",
    "load_columns",
    "position_code",
    "required_width_mm",
    "validate_compartment",
]
