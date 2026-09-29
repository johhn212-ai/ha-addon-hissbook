"""Reading a rack out of a form, and refusing what would lose a box.

The geometry of a rack is not decoration. The number of shelves and the width
of each column decide how many boxes exist, what each one is called, and what
the drawing of the rack looks like — so a careless save here is a keeper's own
furniture drawn wrong and, worse, a box with an animal in it disappearing.

The rule that matters: **a change never silently loses an occupied box.**
Shrinking a rack past a box that holds an animal is refused and the boxes are
named, so the keeper moves the animal first and then shrinks it. An empty box
outside the new grid goes, because that is what shrinking means.

The arithmetic itself — which positions exist, what they are called, what fits
— already lives in ``app.racks`` and is not repeated here. This is the layer
that reads a form and decides whether to let it through.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import racks
from app.digits import is_whole
from app.enums import AxisLabelling
from app.models import BoxModel, Rack, RackColumn

REASON_NAME: Final[str] = "name"
REASON_TAKEN: Final[str] = "taken"
REASON_SHELVES: Final[str] = "shelves"
REASON_PITCH: Final[str] = "pitch"
REASON_THICKNESS: Final[str] = "thickness"
REASON_DIVIDER: Final[str] = "divider"
REASON_WIDTH: Final[str] = "width"
REASON_BOX: Final[str] = "box"
REASON_TEMPLATE: Final[str] = "template"
REASON_OCCUPIED: Final[str] = "occupied"
REASON_LAST_COLUMN: Final[str] = "last_column"

MAX_NAME: Final[int] = 32
MAX_LABEL: Final[int] = 64
MIN_PITCH_MM: Final[int] = 10
MAX_PITCH_MM: Final[int] = 1000
MAX_THICKNESS_MM: Final[int] = 100
MAX_DIVIDER_MM: Final[int] = 100
MIN_COLUMN_WIDTH_MM: Final[int] = 20
MAX_COLUMN_WIDTH_MM: Final[int] = 2000
MIN_BOX_MM: Final[int] = 20
MAX_BOX_MM: Final[int] = 2000


class RackFormError(Exception):
    """A rack that cannot be saved, carrying the reason and what it names."""

    def __init__(self, reason: str, names: list[str] | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.names = names or []


@dataclass
class RackShape:
    """What a keeper typed about a rack."""

    name: str
    label: str | None
    shelf_count: int
    shelf_pitch_mm: int
    shelf_thickness_mm: int
    divider_mm: int
    position_template: str
    location: str | None
    notes: str | None
    problems: list[str] = field(default_factory=list)


def _text(raw: Any, limit: int) -> str:  # noqa: ANN401
    return str(raw or "").strip()[:limit]


def _whole(raw: Any, low: int, high: int, reason: str) -> int:  # noqa: ANN401
    text = str(raw or "").strip()
    try:
        value = int(text)
    except ValueError as error:
        raise RackFormError(reason) from error
    if not low <= value <= high:
        raise RackFormError(reason)
    return value


def parse_rack(form: Any) -> RackShape:  # noqa: ANN401
    """Read a rack out of a form, refusing a figure no rack could have."""
    name = _text(form.get("name"), MAX_NAME)
    if not name:
        raise RackFormError(REASON_NAME)

    shelves = _whole(form.get("shelf_count"), 1, racks.MAX_SHELVES, REASON_SHELVES)
    pitch = _whole(form.get("shelf_pitch_mm"), MIN_PITCH_MM, MAX_PITCH_MM, REASON_PITCH)
    thickness = _whole(form.get("shelf_thickness_mm"), 0, MAX_THICKNESS_MM, REASON_THICKNESS)
    if thickness >= pitch:
        # A shelf as thick as the pitch leaves no box between two shelves.
        raise RackFormError(REASON_THICKNESS)
    divider = _whole(form.get("divider_mm"), 0, MAX_DIVIDER_MM, REASON_DIVIDER)

    template = _text(form.get("position_template"), 64) or "{rack}-{shelf}{column}"
    if racks.validate_position_template(template) is not None:
        raise RackFormError(REASON_TEMPLATE)

    return RackShape(
        name=name,
        label=_text(form.get("label"), MAX_LABEL) or None,
        shelf_count=shelves,
        shelf_pitch_mm=pitch,
        shelf_thickness_mm=thickness,
        divider_mm=divider,
        position_template=template,
        location=_text(form.get("location"), 128) or None,
        notes=_text(form.get("notes"), 2000) or None,
    )


def save_rack(session: Session, rack: Rack, shape: RackShape) -> Rack:
    """Save a rack's shape, refusing anything that would lose an occupied box."""
    clash = session.scalar(select(Rack).where(Rack.name == shape.name, Rack.id != rack.id))
    if clash is not None:
        raise RackFormError(REASON_TAKEN)

    if shape.shelf_count < rack.shelf_count:
        columns = racks.load_columns(session, rack)
        busy = racks.occupied_beyond(
            session, rack, shape.shelf_count, max((item.index for item in columns), default=0)
        )
        if busy:
            raise RackFormError(REASON_OCCUPIED, busy)

    rack.label = shape.label
    rack.shelf_pitch_mm = shape.shelf_pitch_mm
    rack.shelf_thickness_mm = shape.shelf_thickness_mm
    rack.divider_mm = shape.divider_mm
    rack.position_template = shape.position_template
    rack.location = shape.location
    rack.notes = shape.notes
    rack.name = shape.name

    if shape.shelf_count != rack.shelf_count:
        racks.resize_rack(session, rack, shape.shelf_count)
    session.flush()

    # The boxes are named from the rack's own pattern, so renaming the rack or
    # changing the pattern renames every box in it. Leaving them on the old
    # names is how a printed label stops matching the box it is stuck to.
    columns = racks.load_columns(session, rack)
    wanted = [
        racks.position_code(rack, columns, shelf, column)
        for shelf, column in racks.positions(rack, columns)
    ]
    clashes = racks.taken_names(session, wanted, rack.id)
    if clashes:
        raise RackFormError(REASON_TAKEN, clashes)
    racks.relabel_positions(session, rack)
    session.flush()
    return rack


def parse_column(session: Session, form: Any) -> RackColumn:  # noqa: ANN401
    """Read one column out of a form, taking a catalogue tub's size when named."""
    width = _whole(form.get("width_mm"), MIN_COLUMN_WIDTH_MM, MAX_COLUMN_WIDTH_MM, REASON_WIDTH)
    column = RackColumn(width_mm=width, label=_text(form.get("label"), 32) or None)

    raw_model = str(form.get("box_model_id") or "").strip()
    if is_whole(raw_model):
        model = session.get(BoxModel, int(raw_model))
        if model is None:
            raise RackFormError(REASON_BOX)
        column.box_model_id = model.id
        column.box_model = model.name
        column.box_width_mm = model.width_mm
        column.box_depth_mm = model.depth_mm
        column.box_height_mm = model.height_mm
        return column

    # No catalogue tub: the sizes are typed, and either all three or none.
    typed = [form.get(name) for name in ("box_width_mm", "box_depth_mm", "box_height_mm")]
    if all(str(value or "").strip() == "" for value in typed):
        return column
    column.box_width_mm = _whole(typed[0], MIN_BOX_MM, MAX_BOX_MM, REASON_BOX)
    column.box_depth_mm = _whole(typed[1], MIN_BOX_MM, MAX_BOX_MM, REASON_BOX)
    column.box_height_mm = _whole(typed[2], MIN_BOX_MM, MAX_BOX_MM, REASON_BOX)
    column.box_model = _text(form.get("box_model"), 64) or None
    return column


def add_column(session: Session, rack: Rack, column: RackColumn) -> RackColumn:
    """Add a column and the boxes that come with it."""
    existing = racks.load_columns(session, rack)
    if len(existing) >= racks.MAX_COLUMNS:
        raise RackFormError(REASON_WIDTH)
    added = racks.add_column(session, rack, column)
    session.flush()
    return added


def remove_column(session: Session, rack: Rack, index: int) -> None:
    """Remove a column, refusing to take an occupied box with it."""
    columns = racks.load_columns(session, rack)
    if len(columns) <= 1:
        # A rack with no columns has no boxes and no drawing. Deleting the rack
        # is a different button with a different question.
        raise RackFormError(REASON_LAST_COLUMN)

    from app.models import Animal, Enclosure

    doomed = list(
        session.scalars(
            select(Enclosure).where(Enclosure.rack_id == rack.id, Enclosure.column == index)
        )
    )
    busy = set(
        session.scalars(
            select(Animal.enclosure_id).where(
                Animal.enclosure_id.in_([item.id for item in doomed]),
                Animal.deleted_at.is_(None),
            )
        )
    )
    occupied = sorted(item.name for item in doomed if item.id in busy)
    if occupied:
        raise RackFormError(REASON_OCCUPIED, occupied)

    racks.remove_column(session, rack, index)
    racks.relabel_positions(session, rack)
    session.flush()


def labelling_from(raw: Any, fallback: AxisLabelling) -> AxisLabelling:  # noqa: ANN401
    """Return a labelling scheme, falling back rather than refusing."""
    try:
        return AxisLabelling(str(raw or ""))
    except ValueError:
        return fallback


__all__ = [
    "REASON_BOX",
    "REASON_DIVIDER",
    "REASON_LAST_COLUMN",
    "REASON_NAME",
    "REASON_OCCUPIED",
    "REASON_PITCH",
    "REASON_SHELVES",
    "REASON_TAKEN",
    "REASON_TEMPLATE",
    "REASON_THICKNESS",
    "REASON_WIDTH",
    "RackFormError",
    "RackShape",
    "add_column",
    "labelling_from",
    "parse_column",
    "parse_rack",
    "remove_column",
    "save_rack",
]
