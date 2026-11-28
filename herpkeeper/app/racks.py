"""Racks: how a grid of boxes is labelled, filled and measured.

A rack is described by its shelves and by its columns, and the columns may
differ: three columns of one tub beside a fourth of a narrower one is the
normal case. Every position in the grid is an enclosure of its own, which is
what lets a box be empty, carry its own sensors and keep its own history.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from string import ascii_uppercase
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import AxisLabelling, EnclosureKind
from app.i18n import N_, gettext
from app.models import Animal, Enclosure, EntityBinding, Rack, RackColumn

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
ERROR_NO_COLUMNS: Final[str] = N_("A rack needs at least one column.")
ERROR_COLUMNS_TOO_WIDE: Final[str] = N_(
    "The columns and the dividers add up to {total} mm but the space is {available} mm."
)
ERROR_SHELVES_TOO_TALL: Final[str] = N_(
    "{count} shelves at a pitch of {pitch} mm need {total} mm but the space is {available} mm."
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


def shelf_labels(rack: Rack) -> list[str]:
    """Return the label of every shelf, bottom shelf first."""
    return axis_labels(rack.shelf_count, rack.shelf_labelling, rack.shelf_labels)


def column_labels(rack: Rack, columns: list[RackColumn]) -> list[str]:
    """Return the label of every column, left to right.

    A column that carries its own label keeps it; the rest fall back to the
    rack's way of labelling the axis, so a keeper may name only the odd one out.
    """
    fallback = axis_labels(len(columns), rack.column_labelling, None)
    return [
        (column.label or fallback[index]) for index, column in enumerate(sorted_columns(columns))
    ]


def sorted_columns(columns: list[RackColumn]) -> list[RackColumn]:
    """Return the columns left to right."""
    return sorted(columns, key=lambda column: column.index)


def load_columns(session: Session, rack: Rack) -> list[RackColumn]:
    """Return the columns of a rack, left to right."""
    return list(
        session.scalars(
            select(RackColumn).where(RackColumn.rack_id == rack.id).order_by(RackColumn.index)
        )
    )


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
    remainder = PLACEHOLDER.sub("", stripped)
    if "{" in remainder or "}" in remainder:
        return gettext(ERROR_TEMPLATE_PLACEHOLDER)
    return None


def required_width_mm(rack: Rack, columns: list[RackColumn]) -> int:
    """Return how wide the rack is: its columns plus the dividers between them."""
    ordered = sorted_columns(columns)
    if not ordered:
        return 0
    return sum(column.width_mm for column in ordered) + rack.divider_mm * (len(ordered) - 1)


def required_height_mm(rack: Rack) -> int:
    """Return how tall the rack is: one pitch per shelf."""
    return rack.shelf_count * rack.shelf_pitch_mm


def box_height_mm(rack: Rack) -> int:
    """Return the clear height of one box: the pitch less the shelf above it."""
    return rack.shelf_pitch_mm - rack.shelf_thickness_mm


def validate_fit(
    rack: Rack, columns: list[RackColumn], available_width_mm: int, available_height_mm: int
) -> list[str]:
    """Return the reasons a rack does not fit the space it is put in."""
    problems: list[str] = []
    ordered = sorted_columns(columns)
    if not ordered:
        problems.append(gettext(ERROR_NO_COLUMNS))
        return problems

    width = required_width_mm(rack, ordered)
    if width > available_width_mm:
        problems.append(
            gettext(ERROR_COLUMNS_TOO_WIDE).format(total=width, available=available_width_mm)
        )
    height = required_height_mm(rack)
    if height > available_height_mm:
        problems.append(
            gettext(ERROR_SHELVES_TOO_TALL).format(
                count=rack.shelf_count,
                pitch=rack.shelf_pitch_mm,
                total=height,
                available=available_height_mm,
            )
        )
    return problems


def position_code(rack: Rack, columns: list[RackColumn], shelf: int, column: int) -> str:
    """Return the label of one position, built from the rack's own pattern."""
    shelves = shelf_labels(rack)
    names = column_labels(rack, columns)
    return rack.position_template.format(
        rack=rack.name,
        shelf=shelves[shelf - 1] if shelf <= len(shelves) else str(shelf),
        column=names[column - 1] if column <= len(names) else str(column),
    )


def positions(rack: Rack, columns: list[RackColumn]) -> list[tuple[int, int]]:
    """Return every position of a rack, shelf by shelf, left to right."""
    return [
        (shelf, column.index)
        for shelf in range(1, rack.shelf_count + 1)
        for column in sorted_columns(columns)
    ]


@dataclass(frozen=True)
class BoxSlot:
    """One position of a rack as the rack view shows it."""

    shelf: int
    column: int
    code: str
    enclosure: Enclosure | None
    animal: Animal | None
    definition: RackColumn | None
    x_mm: int = 0
    y_mm: int = 0
    width_mm: int = 0
    height_mm: int = 0
    # Everyone living in the box, ``animal`` being the first of them. A tub
    # holding a pair or a group of juveniles is ordinary, so the view keeps all.
    animals: tuple[Animal, ...] = ()

    @property
    def occupied(self) -> bool:
        """Whether an animal lives in this position."""
        return self.animal is not None

    @property
    def residents(self) -> tuple[Animal, ...]:
        """Everyone living in this position, in order of their codes."""
        if self.animals:
            return self.animals
        return (self.animal,) if self.animal is not None else ()

    @property
    def names(self) -> str:
        """The names of everyone living here, joined for a label."""
        return ", ".join(animal.name or animal.uid for animal in self.residents)


@dataclass(frozen=True)
class RackView:
    """A rack laid out as the screen draws it, bottom shelf first."""

    rack: Rack
    columns: list[RackColumn]
    shelf_labels: list[str]
    column_labels: list[str]
    shelves: list[list[BoxSlot]]

    @property
    def total(self) -> int:
        """How many positions the rack has."""
        return self.rack.shelf_count * len(self.columns)

    @property
    def occupied(self) -> int:
        """How many positions hold an animal."""
        return sum(1 for shelf in self.shelves for slot in shelf if slot.occupied)

    @property
    def free(self) -> int:
        """How many positions are empty."""
        return self.total - self.occupied

    @property
    def width_mm(self) -> int:
        """How wide the rack is."""
        return required_width_mm(self.rack, self.columns)

    @property
    def height_mm(self) -> int:
        """How tall the rack is."""
        return required_height_mm(self.rack)


def column_offsets_mm(rack: Rack, columns: list[RackColumn]) -> dict[int, int]:
    """Return how far from the left edge each column starts, in millimetres."""
    offsets: dict[int, int] = {}
    cursor = 0
    for column in sorted_columns(columns):
        offsets[column.index] = cursor
        cursor += column.width_mm + rack.divider_mm
    return offsets


def _first(occupants: dict[int, list[Animal]], enclosure: Enclosure | None) -> Animal | None:
    """Return the first animal living in a box, or nobody."""
    if enclosure is None:
        return None
    living = occupants.get(enclosure.id)
    return living[0] if living else None


def rack_view(session: Session, rack: Rack) -> RackView:
    """Return the rack with its boxes, their occupants and their geometry."""
    columns = load_columns(session, rack)
    boxes = {
        (enclosure.shelf, enclosure.column): enclosure
        for enclosure in session.scalars(select(Enclosure).where(Enclosure.rack_id == rack.id))
    }
    occupants: dict[int, list[Animal]] = {}
    if boxes:
        statement = (
            select(Animal)
            .where(
                Animal.enclosure_id.in_([enclosure.id for enclosure in boxes.values()]),
                Animal.deleted_at.is_(None),
            )
            .order_by(Animal.uid)
        )
        for animal in session.scalars(statement):
            if animal.enclosure_id is not None:
                occupants.setdefault(animal.enclosure_id, []).append(animal)

    offsets = column_offsets_mm(rack, columns)
    by_index = {column.index: column for column in columns}
    height = box_height_mm(rack)

    shelves: list[list[BoxSlot]] = []
    for shelf in range(1, rack.shelf_count + 1):
        row: list[BoxSlot] = []
        for column in sorted_columns(columns):
            enclosure = boxes.get((shelf, column.index))
            definition = by_index[column.index]
            row.append(
                BoxSlot(
                    shelf=shelf,
                    column=column.index,
                    code=(
                        enclosure.name
                        if enclosure
                        else position_code(rack, columns, shelf, column.index)
                    ),
                    enclosure=enclosure,
                    animal=_first(occupants, enclosure),
                    animals=tuple(occupants.get(enclosure.id, ())) if enclosure else (),
                    definition=definition,
                    x_mm=offsets[column.index],
                    y_mm=(shelf - 1) * rack.shelf_pitch_mm,
                    width_mm=definition.width_mm,
                    height_mm=height,
                )
            )
        shelves.append(row)

    return RackView(
        rack=rack,
        columns=sorted_columns(columns),
        shelf_labels=shelf_labels(rack),
        column_labels=column_labels(rack, columns),
        shelves=shelves,
    )


def taken_names(session: Session, wanted: list[str], rack_id: int | None) -> list[str]:
    """Return the wanted position labels that another enclosure already uses."""
    if not wanted:
        return []
    statement = select(Enclosure.name).where(Enclosure.name.in_(wanted))
    if rack_id is not None:
        statement = statement.where((Enclosure.rack_id.is_(None)) | (Enclosure.rack_id != rack_id))
    return sorted(session.scalars(statement))


def create_rack(session: Session, rack: Rack, columns: list[RackColumn]) -> Rack:
    """Add a rack, its columns, and the enclosure behind every position."""
    session.add(rack)
    session.flush()
    for index, column in enumerate(sorted_columns(columns), start=1):
        column.rack_id = rack.id
        column.index = column.index or index
        session.add(column)
    session.flush()
    stored = load_columns(session, rack)
    _add_positions(session, rack, stored, positions(rack, stored))
    session.flush()
    return rack


def _add_positions(
    session: Session, rack: Rack, columns: list[RackColumn], wanted: list[tuple[int, int]]
) -> None:
    for shelf, column in wanted:
        session.add(
            Enclosure(
                name=position_code(rack, columns, shelf, column),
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


def resize_rack(session: Session, rack: Rack, shelf_count: int) -> None:
    """Add or remove shelves, keeping every box that stays inside the grid."""
    columns = load_columns(session, rack)
    existing = {
        (enclosure.shelf, enclosure.column): enclosure
        for enclosure in session.scalars(select(Enclosure).where(Enclosure.rack_id == rack.id))
    }
    for (shelf, _column), enclosure in existing.items():
        if (shelf or 0) > shelf_count:
            session.delete(enclosure)

    rack.shelf_count = shelf_count
    session.flush()

    missing = [place for place in positions(rack, columns) if place not in existing]
    _add_positions(session, rack, columns, missing)
    session.flush()


def add_column(session: Session, rack: Rack, column: RackColumn) -> RackColumn:
    """Add one column to a rack and the boxes that come with it."""
    columns = load_columns(session, rack)
    column.rack_id = rack.id
    column.index = column.index or (max((item.index for item in columns), default=0) + 1)
    session.add(column)
    session.flush()
    stored = load_columns(session, rack)
    wanted = [(shelf, column.index) for shelf in range(1, rack.shelf_count + 1)]
    _add_positions(session, rack, stored, wanted)
    session.flush()
    return column


def remove_column(session: Session, rack: Rack, index: int) -> None:
    """Remove one column of a rack together with its boxes."""
    for enclosure in session.scalars(
        select(Enclosure).where(Enclosure.rack_id == rack.id, Enclosure.column == index)
    ):
        session.delete(enclosure)
    for column in session.scalars(
        select(RackColumn).where(RackColumn.rack_id == rack.id, RackColumn.index == index)
    ):
        session.delete(column)
    session.flush()


def delete_rack(session: Session, rack: Rack) -> None:
    """Remove a rack together with its columns, boxes and everything attached.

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
    for column in session.scalars(select(RackColumn).where(RackColumn.rack_id == rack.id)):
        session.delete(column)
    for box in boxes:
        session.delete(box)
    # Nothing declares a relationship between a rack and its columns, so the
    # unit of work does not know it has to remove them first. Flush before the
    # rack goes, or the database refuses the delete with its own foreign key.
    session.flush()
    session.delete(rack)
    session.flush()


def relabel_positions(session: Session, rack: Rack) -> None:
    """Rewrite the label of every box of a rack from the rack's pattern."""
    columns = load_columns(session, rack)
    for enclosure in session.scalars(select(Enclosure).where(Enclosure.rack_id == rack.id)):
        if enclosure.shelf is None or enclosure.column is None:
            continue
        enclosure.name = position_code(rack, columns, enclosure.shelf, enclosure.column)
    session.flush()
