"""Racks: how a grid of boxes is labelled, filled and read.

A rack is described by how many shelves and columns it has, so the same code
draws a three box snake rack and a twenty box cabinet. Every position in the
grid is an enclosure of its own, which is what lets a box be empty, carry its
own sensors and keep its own history.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from string import ascii_uppercase
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import AxisLabelling, EnclosureKind, EntityRole, EntityScope
from app.i18n import N_, gettext
from app.models import Animal, Enclosure, EntityBinding, Rack

MAX_SHELVES: Final[int] = 40
MAX_COLUMNS: Final[int] = 20
MIN_AXIS: Final[int] = 1
DEFAULT_TEMPLATE: Final[str] = "{rack}-{shelf}{column}"

PLACEHOLDER: Final[re.Pattern[str]] = re.compile(r"\{([a-z]+)\}")
KNOWN_PLACEHOLDERS: Final[frozenset[str]] = frozenset({"rack", "shelf", "column"})

ERROR_TEMPLATE_PLACEHOLDER: Final[str] = N_("A position may only use {rack}, {shelf} and {column}.")
ERROR_TEMPLATE_BRACES: Final[str] = N_("The position pattern has an unmatched brace.")
ERROR_TEMPLATE_EMPTY: Final[str] = N_("The position pattern has to name at least one part.")
ERROR_LABEL_COUNT: Final[str] = N_("Give exactly {count} names, one per position.")
ERROR_LABEL_EMPTY: Final[str] = N_("A name cannot be empty.")
ERROR_LABEL_DUPLICATE: Final[str] = N_("Two positions cannot share a name.")
ERROR_AXIS_RANGE: Final[str] = N_("Enter a number between {low} and {high}.")
ERROR_NAME_TAKEN: Final[str] = N_("The position {position} is already used by another enclosure.")
ERROR_SHRINK_OCCUPIED: Final[str] = N_(
    "The positions being removed are not empty: {positions}. Move those animals first."
)


def letter_label(index: int) -> str:
    """Return the spreadsheet style label of a one based index: 1 is A, 27 is AA."""
    label = ""
    remaining = index
    while remaining > 0:
        remaining, offset = divmod(remaining - 1, len(ascii_uppercase))
        label = ascii_uppercase[offset] + label
    return label


def axis_labels(count: int, labelling: AxisLabelling, custom: list[str] | None) -> list[str]:
    """Return one label per position along an axis, in order."""
    if labelling is AxisLabelling.CUSTOM and custom is not None:
        return [str(label) for label in custom[:count]]
    if labelling is AxisLabelling.LETTER:
        return [letter_label(index) for index in range(1, count + 1)]
    return [str(index) for index in range(1, count + 1)]


def validate_axis_labels(
    count: int, labelling: AxisLabelling, custom: list[str] | None
) -> str | None:
    """Return the reason a set of custom labels is unusable, or None."""
    if labelling is not AxisLabelling.CUSTOM:
        return None
    labels = [str(label).strip() for label in custom or []]
    if len(labels) != count:
        return gettext(ERROR_LABEL_COUNT).format(count=count)
    if any(not label for label in labels):
        return gettext(ERROR_LABEL_EMPTY)
    if len(set(labels)) != len(labels):
        return gettext(ERROR_LABEL_DUPLICATE)
    return None


def validate_axis_count(value: int, high: int) -> str | None:
    """Return the reason a shelf or column count is unusable, or None."""
    if MIN_AXIS <= value <= high:
        return None
    return gettext(ERROR_AXIS_RANGE).format(low=MIN_AXIS, high=high)


def validate_position_template(template: str) -> str | None:
    """Return the reason a position pattern is unusable, or None."""
    stripped = template.strip()
    if stripped.count("{") != stripped.count("}"):
        return gettext(ERROR_TEMPLATE_BRACES)
    names = PLACEHOLDER.findall(stripped)
    if not names:
        return gettext(ERROR_TEMPLATE_EMPTY)
    if any(name not in KNOWN_PLACEHOLDERS for name in names):
        return gettext(ERROR_TEMPLATE_PLACEHOLDER)
    if PLACEHOLDER.sub("", stripped).count("{") or PLACEHOLDER.sub("", stripped).count("}"):
        return gettext(ERROR_TEMPLATE_PLACEHOLDER)
    return None


def position_code(rack: Rack, shelf: int, column: int) -> str:
    """Return the label of one position, built from the rack's own pattern."""
    shelves = axis_labels(rack.shelf_count, rack.shelf_labelling, rack.shelf_labels)
    columns = axis_labels(rack.column_count, rack.column_labelling, rack.column_labels)
    return rack.position_template.format(
        rack=rack.name,
        shelf=shelves[shelf - 1] if shelf <= len(shelves) else str(shelf),
        column=columns[column - 1] if column <= len(columns) else str(column),
    )


def positions(rack: Rack) -> list[tuple[int, int]]:
    """Return every position of a rack, shelf by shelf, left to right."""
    return [
        (shelf, column)
        for shelf in range(1, rack.shelf_count + 1)
        for column in range(1, rack.column_count + 1)
    ]


@dataclass(frozen=True)
class BoxSlot:
    """One position of a rack as the rack view shows it."""

    shelf: int
    column: int
    code: str
    enclosure: Enclosure | None
    animal: Animal | None

    @property
    def occupied(self) -> bool:
        """Whether an animal lives in this position."""
        return self.animal is not None


@dataclass(frozen=True)
class RackView:
    """A rack laid out as the screen draws it."""

    rack: Rack
    shelf_labels: list[str]
    column_labels: list[str]
    shelves: list[list[BoxSlot]]

    @property
    def total(self) -> int:
        """How many positions the rack has."""
        return self.rack.shelf_count * self.rack.column_count

    @property
    def occupied(self) -> int:
        """How many positions hold an animal."""
        return sum(1 for shelf in self.shelves for slot in shelf if slot.occupied)

    @property
    def free(self) -> int:
        """How many positions are empty."""
        return self.total - self.occupied


def rack_view(session: Session, rack: Rack) -> RackView:
    """Return the rack with its boxes and their occupants, ready to draw."""
    boxes = {
        (enclosure.shelf, enclosure.column): enclosure
        for enclosure in session.scalars(select(Enclosure).where(Enclosure.rack_id == rack.id))
    }
    occupants: dict[int, Animal] = {}
    if boxes:
        statement = select(Animal).where(
            Animal.enclosure_id.in_([enclosure.id for enclosure in boxes.values()]),
            Animal.deleted_at.is_(None),
        )
        for animal in session.scalars(statement):
            if animal.enclosure_id is not None:
                occupants[animal.enclosure_id] = animal

    shelf_labels = axis_labels(rack.shelf_count, rack.shelf_labelling, rack.shelf_labels)
    column_labels = axis_labels(rack.column_count, rack.column_labelling, rack.column_labels)
    shelves: list[list[BoxSlot]] = []
    for shelf in range(1, rack.shelf_count + 1):
        row: list[BoxSlot] = []
        for column in range(1, rack.column_count + 1):
            enclosure = boxes.get((shelf, column))
            row.append(
                BoxSlot(
                    shelf=shelf,
                    column=column,
                    code=enclosure.name if enclosure else position_code(rack, shelf, column),
                    enclosure=enclosure,
                    animal=occupants.get(enclosure.id) if enclosure else None,
                )
            )
        shelves.append(row)
    return RackView(
        rack=rack, shelf_labels=shelf_labels, column_labels=column_labels, shelves=shelves
    )


def taken_names(session: Session, wanted: list[str], rack_id: int | None) -> list[str]:
    """Return the wanted position labels that another enclosure already uses."""
    if not wanted:
        return []
    statement = select(Enclosure.name).where(Enclosure.name.in_(wanted))
    if rack_id is not None:
        statement = statement.where((Enclosure.rack_id.is_(None)) | (Enclosure.rack_id != rack_id))
    return sorted(session.scalars(statement))


def create_rack(session: Session, rack: Rack) -> Rack:
    """Add a rack and the enclosure behind every one of its positions."""
    session.add(rack)
    session.flush()
    _add_positions(session, rack, positions(rack))
    session.flush()
    return rack


def _add_positions(session: Session, rack: Rack, wanted: list[tuple[int, int]]) -> None:
    for shelf, column in wanted:
        session.add(
            Enclosure(
                name=position_code(rack, shelf, column),
                kind=EnclosureKind.RACK_BOX,
                rack_id=rack.id,
                shelf=shelf,
                column=column,
            )
        )


def occupied_beyond(session: Session, rack: Rack, shelf_count: int, column_count: int) -> list[str]:
    """Return the labels of boxes outside a smaller grid that are not empty."""
    statement = select(Enclosure).where(Enclosure.rack_id == rack.id)
    doomed = [
        enclosure
        for enclosure in session.scalars(statement)
        if (enclosure.shelf or 0) > shelf_count or (enclosure.column or 0) > column_count
    ]
    if not doomed:
        return []
    ids = [enclosure.id for enclosure in doomed]
    busy = set(
        session.scalars(
            select(Animal.enclosure_id).where(
                Animal.enclosure_id.in_(ids), Animal.deleted_at.is_(None)
            )
        )
    )
    return sorted(enclosure.name for enclosure in doomed if enclosure.id in busy)


def resize_rack(session: Session, rack: Rack, shelf_count: int, column_count: int) -> None:
    """Grow or shrink a rack, keeping every box that stays inside the grid."""
    existing = {
        (enclosure.shelf, enclosure.column): enclosure
        for enclosure in session.scalars(select(Enclosure).where(Enclosure.rack_id == rack.id))
    }
    for place, enclosure in existing.items():
        shelf, column = place
        if (shelf or 0) > shelf_count or (column or 0) > column_count:
            session.delete(enclosure)

    rack.shelf_count = shelf_count
    rack.column_count = column_count
    session.flush()

    missing = [place for place in positions(rack) if place not in existing]
    _add_positions(session, rack, missing)
    session.flush()


def delete_rack(session: Session, rack: Rack) -> None:
    """Remove a rack together with its boxes and everything attached to them.

    The database holds no foreign key from a box to its rack, so this is the
    only place a rack may be removed: it takes the boxes and their bindings
    with it rather than leaving them behind pointing at nothing.
    """
    boxes = list(session.scalars(select(Enclosure).where(Enclosure.rack_id == rack.id)))
    box_ids = [box.id for box in boxes]
    if box_ids:
        for binding in session.scalars(
            select(EntityBinding).where(EntityBinding.enclosure_id.in_(box_ids))
        ):
            session.delete(binding)
    for binding in session.scalars(select(EntityBinding).where(EntityBinding.rack_id == rack.id)):
        session.delete(binding)
    for box in boxes:
        session.delete(box)
    session.delete(rack)
    session.flush()


def relabel_positions(session: Session, rack: Rack) -> None:
    """Rewrite the label of every box that still carries a generated one."""
    for enclosure in session.scalars(select(Enclosure).where(Enclosure.rack_id == rack.id)):
        if enclosure.shelf is None or enclosure.column is None:
            continue
        enclosure.name = position_code(rack, enclosure.shelf, enclosure.column)
    session.flush()


@dataclass(frozen=True)
class ResolvedEntity:
    """One entity that applies to a box, and where it was attached."""

    role: EntityRole
    entity_id: str
    scope: EntityScope
    label: str | None


_SCOPE_ORDER: Final[tuple[EntityScope, ...]] = (
    EntityScope.ENCLOSURE,
    EntityScope.SHELF,
    EntityScope.COLUMN,
    EntityScope.RACK,
)


def resolve_entities(session: Session, enclosure: Enclosure) -> dict[EntityRole, ResolvedEntity]:
    """Return the entities that apply to one box, most specific attachment first.

    A sensor on the box itself wins over one on its shelf, which wins over one
    on its column, which wins over one on the whole rack. That way a keeper
    wires one probe per shelf and still reads a value on every box.
    """
    clauses = [
        (EntityBinding.scope == EntityScope.ENCLOSURE)
        & (EntityBinding.enclosure_id == enclosure.id)
    ]
    if enclosure.rack_id is not None:
        clauses.append(
            (EntityBinding.scope == EntityScope.RACK) & (EntityBinding.rack_id == enclosure.rack_id)
        )
        if enclosure.shelf is not None:
            clauses.append(
                (EntityBinding.scope == EntityScope.SHELF)
                & (EntityBinding.rack_id == enclosure.rack_id)
                & (EntityBinding.shelf == enclosure.shelf)
            )
        if enclosure.column is not None:
            clauses.append(
                (EntityBinding.scope == EntityScope.COLUMN)
                & (EntityBinding.rack_id == enclosure.rack_id)
                & (EntityBinding.column == enclosure.column)
            )

    condition = clauses[0]
    for clause in clauses[1:]:
        condition = condition | clause

    ranking = {scope: index for index, scope in enumerate(_SCOPE_ORDER)}
    resolved: dict[EntityRole, ResolvedEntity] = {}
    for binding in session.scalars(select(EntityBinding).where(condition)):
        current = resolved.get(binding.role)
        if current is not None and ranking[current.scope] <= ranking[binding.scope]:
            continue
        resolved[binding.role] = ResolvedEntity(
            role=binding.role,
            entity_id=binding.entity_id,
            scope=binding.scope,
            label=binding.label,
        )
    return resolved
