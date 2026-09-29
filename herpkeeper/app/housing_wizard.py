"""The guide that builds a cabinet, a rack or a single terrarium in one go.

Everything else in the housing is changed from its own screen or written as a
YAML description. Neither suits a keeper standing in front of new furniture
with a tape measure: the description wants a file and the edit screens want
the thing to exist already. The guide asks for the few figures a keeper
actually knows — outer size, panel, plinth, what sits on each level from the
bottom up, how many shelves and columns a rack has — and works out the rest.

The guide does not have geometry of its own. It builds the records with the
same functions the importer and the edit screens use, and the preview is that
same build rolled back: what the keeper sees drawn is exactly what "Create"
will write, down to every box code. Checks that need the database — a name
another cabinet already has, a box code another place already carries — are
made before anything is added, so a refusal never leaves half a cabinet behind.

A figure that cannot be read at all is refused with a reason. A plan that can
be read but does not fit — levels taller than the cabinet, a tub wider than
its column — is still drawn, with the problem named, because seeing how much
is missing is what tells the keeper what to change.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import cabinet_forms, places, rack_forms, racks
from app.drawing import Drawing, Rect, cabinet_drawing, largest_text_mm, rack_drawing
from app.enums import AxisLabelling, CompartmentKind, EnclosureKind
from app.housing import (
    CabinetElevation,
    Interior,
    add_compartment,
    elevation,
    interior_of,
    validate_compartment,
)
from app.i18n import N_, gettext
from app.models import BoxModel, Cabinet, Compartment, Enclosure, Rack, RackColumn, Room

SOURCE_CABINET: Final[str] = "cabinet"
SOURCE_RACK: Final[str] = "rack"
SOURCE_PLACE: Final[str] = "place"
SOURCE_WIZARD: Final[str] = "wizard"

REASON_LEVELS: Final[str] = "levels"
REASON_LEVEL: Final[str] = "level"
REASON_GRID: Final[str] = "grid"
REASON_LABEL: Final[str] = "label"
REASON_DUPLICATE: Final[str] = "duplicate"
REASON_TAKEN: Final[str] = "taken"
REASON_ROOM: Final[str] = "room"
REASON_PATTERN: Final[str] = "pattern"
REASON_COLUMNS: Final[str] = "columns"
REASON_FLOOR: Final[str] = "floor"
REASON_INNER_DEPTH: Final[str] = "inner_depth"

MAX_LEVELS: Final[int] = 20
MIN_LEVEL_MM: Final[int] = 50
MAX_ROOM_NAME: Final[int] = 64
MAX_RACK_NAME: Final[int] = 32

# What a new place standing on its own can be. A rack box belongs to a rack,
# and the feeder bins are made from the feeder screens.
PLACE_KINDS: Final[tuple[EnclosureKind, ...]] = (
    EnclosureKind.TERRARIUM,
    EnclosureKind.INCUBATOR,
    EnclosureKind.QUARANTINE,
)
# A compartment that is one enclosure gets a name of its own; the rest are
# drawn by what they are.
NAMED_KINDS: Final[frozenset[CompartmentKind]] = frozenset(
    {CompartmentKind.TERRARIUM, CompartmentKind.INCUBATOR, CompartmentKind.RACK}
)

PROBLEM_TOO_TALL: Final[str] = N_(
    "The levels need {needed} mm but the inside is {available} mm tall: {missing} mm short."
)
PROBLEM_TUB_WIDE: Final[str] = N_("The tub is {tub} mm wide but a column is only {column} mm.")
PROBLEM_TUB_TALL: Final[str] = N_(
    "The tub is {tub} mm tall but a shelf leaves only {clear} mm above it."
)


class WizardKind(StrEnum):
    """What the guide is building."""

    CABINET = "cabinet"
    RACK = "rack"
    PLACE = "place"


class Pattern(StrEnum):
    """How the boxes of a new rack are coded."""

    SHELF_COLUMN = "1A"
    COLUMN_SHELF = "A1"
    NUMBERS = "1-1"


PATTERNS: Final[dict[Pattern, tuple[AxisLabelling, AxisLabelling, str]]] = {
    Pattern.SHELF_COLUMN: (AxisLabelling.NUMBER, AxisLabelling.LETTER, "{rack}-{shelf}{column}"),
    Pattern.COLUMN_SHELF: (AxisLabelling.NUMBER, AxisLabelling.LETTER, "{rack}-{column}{shelf}"),
    Pattern.NUMBERS: (AxisLabelling.NUMBER, AxisLabelling.NUMBER, "{rack}-{shelf}-{column}"),
}

SUGGESTED_PREFIX: Final[dict[WizardKind, str]] = {
    WizardKind.CABINET: "S",
    WizardKind.RACK: "R",
    WizardKind.PLACE: "T",
}


class WizardError(Exception):
    """A plan that cannot be read, carrying which form refused it and why.

    The reasons of the cabinet, rack and place forms are passed through as
    they are, so the guide says exactly what their own screens say.
    """

    def __init__(self, source: str, reason: str, names: list[str] | None = None) -> None:
        super().__init__(f"{source}:{reason}")
        self.source = source
        self.reason = reason
        self.names = names or []


@dataclass(frozen=True)
class LevelPlan:
    """One level of a new cabinet, as the keeper typed it."""

    kind: CompartmentKind
    height_mm: int
    label: str | None
    shelves: int | None = None
    columns: int | None = None


@dataclass(frozen=True)
class LevelOutcome:
    """One level as it was built: what it is, where it sits and what it holds."""

    number: int
    compartment: Compartment
    rack: Rack | None = None
    boxes: int = 0
    first_code: str | None = None
    last_code: str | None = None
    box_width_mm: int | None = None
    box_height_mm: int | None = None
    floor_width_mm: int | None = None
    floor_depth_mm: int | None = None


@dataclass
class CabinetOutcome:
    """A cabinet built by the guide, with what is wrong with it if anything."""

    cabinet: Cabinet
    room: Room | None
    interior: Interior
    levels: list[LevelOutcome]
    used_mm: int
    view: CabinetElevation
    drawing: Drawing
    problems: list[str] = field(default_factory=list)

    @property
    def reserve_mm(self) -> int:
        """What is left above the top level, negative when the levels do not fit."""
        return self.interior.height_mm - self.used_mm

    @property
    def boxes(self) -> int:
        """How many rack boxes the cabinet holds."""
        return sum(level.boxes for level in self.levels)

    @property
    def places(self) -> int:
        """How many places for animals the cabinet has."""
        return self.view.places


@dataclass
class RackOutcome:
    """A rack built by the guide."""

    rack: Rack
    room: Room | None
    columns: list[RackColumn]
    first_code: str
    last_code: str
    width_mm: int
    height_mm: int
    box_height_mm: int
    drawing: Drawing
    problems: list[str] = field(default_factory=list)

    @property
    def boxes(self) -> int:
        """How many boxes the rack has."""
        return self.rack.shelf_count * len(self.columns)


@dataclass
class PlaceOutcome:
    """A single terrarium, incubator or quarantine box built by the guide."""

    place: Enclosure
    room: Room | None
    drawing: Drawing
    problems: list[str] = field(default_factory=list)


def values_of(form: Any, key: str) -> list[str]:  # noqa: ANN401
    """Return every value a form sent under one name, as text."""
    if hasattr(form, "getlist"):
        return [str(value) for value in form.getlist(key)]
    raw = form.get(key)
    if raw is None:
        return []
    if isinstance(raw, list | tuple):
        return [str(value) for value in raw]
    return [str(raw)]


def _text(raw: Any, limit: int) -> str:  # noqa: ANN401
    return str(raw or "").strip()[:limit]


def _whole(raw: Any, low: int, high: int, source: str, reason: str) -> int:  # noqa: ANN401
    try:
        value = int(str(raw or "").strip())
    except ValueError as error:
        raise WizardError(source, reason) from error
    if not low <= value <= high:
        raise WizardError(source, reason)
    return value


def _optional(raw: Any, low: int, high: int, source: str, reason: str) -> int | None:  # noqa: ANN401
    if str(raw or "").strip() == "":
        return None
    return _whole(raw, low, high, source, reason)


def parse_levels(form: Any) -> list[LevelPlan]:  # noqa: ANN401
    """Read the levels of a new cabinet, bottom first.

    A row whose height is left empty is skipped: the form always offers one
    spare row, and an untouched spare is not a level.
    """
    kinds = values_of(form, "level_kind")
    heights = values_of(form, "level_height_mm")
    labels = values_of(form, "level_label")
    shelves = values_of(form, "level_shelves")
    columns = values_of(form, "level_columns")

    def at(items: list[str], index: int) -> str:
        return items[index] if index < len(items) else ""

    levels: list[LevelPlan] = []
    for index in range(len(heights)):
        if not at(heights, index).strip():
            continue
        try:
            kind = CompartmentKind(at(kinds, index).strip())
        except ValueError as error:
            raise WizardError(SOURCE_WIZARD, REASON_LEVEL) from error
        height = _whole(
            at(heights, index),
            MIN_LEVEL_MM,
            cabinet_forms.MAX_COMPARTMENT_MM,
            SOURCE_WIZARD,
            REASON_LEVEL,
        )
        label = _text(at(labels, index), places.MAX_NAME) or None
        if label is not None and not places.NAME_PATTERN.match(label):
            raise WizardError(SOURCE_WIZARD, REASON_LABEL, [label])
        shelf_count: int | None = None
        column_count: int | None = None
        if kind is CompartmentKind.RACK:
            shelf_count = _whole(
                at(shelves, index), 1, racks.MAX_SHELVES, SOURCE_WIZARD, REASON_GRID
            )
            column_count = _whole(
                at(columns, index), 1, racks.MAX_COLUMNS, SOURCE_WIZARD, REASON_GRID
            )
            if label is not None and len(label) > MAX_RACK_NAME:
                raise WizardError(SOURCE_WIZARD, REASON_LABEL, [label])
        levels.append(
            LevelPlan(
                kind=kind,
                height_mm=height,
                label=label,
                shelves=shelf_count,
                columns=column_count,
            )
        )
    if not levels:
        raise WizardError(SOURCE_WIZARD, REASON_LEVELS)
    if len(levels) > MAX_LEVELS:
        raise WizardError(SOURCE_WIZARD, REASON_LEVELS)
    return levels


def parse_pattern(form: Any) -> Pattern:  # noqa: ANN401
    """Read how the boxes are to be coded, the usual 1A when nothing was picked."""
    raw = _text(form.get("pattern"), 8)
    if not raw:
        return Pattern.SHELF_COLUMN
    try:
        return Pattern(raw)
    except ValueError as error:
        raise WizardError(SOURCE_WIZARD, REASON_PATTERN) from error


def pick_room(session: Session, form: Any) -> Room | None:  # noqa: ANN401
    """Return the room the new housing stands in, making a new one when named.

    A new name that turns out to exist already is that room, not an error: the
    keeper typed the name of the room they are standing in.
    """
    fresh = _text(form.get("new_room"), MAX_ROOM_NAME)
    if fresh:
        room = session.scalar(select(Room).where(Room.name == fresh))
        if room is None:
            room = Room(name=fresh)
            session.add(room)
            session.flush()
        return room
    raw = _text(form.get("room_id"), 12)
    if not raw:
        return None
    # isdigit alone lets "²" through, which int() then refuses.
    if not (raw.isascii() and raw.isdigit()):
        raise WizardError(SOURCE_WIZARD, REASON_ROOM)
    room = session.get(Room, int(raw))
    if room is None:
        raise WizardError(SOURCE_WIZARD, REASON_ROOM)
    return room


def suggest_name(session: Session, kind: WizardKind) -> str:
    """Return the first free short name of the usual form: S1, S2, R1, T1 and so on."""
    model: type[Cabinet] | type[Rack] | type[Enclosure]
    model = {WizardKind.CABINET: Cabinet, WizardKind.RACK: Rack, WizardKind.PLACE: Enclosure}[kind]
    prefix = SUGGESTED_PREFIX[kind]
    taken = set(session.scalars(select(model.name).where(model.name.like(f"{prefix}%"))))
    number = 1
    while f"{prefix}{number}" in taken:
        number += 1
    return f"{prefix}{number}"


def _apply_pattern(rack: Rack, pattern: Pattern) -> None:
    shelf, column, template = PATTERNS[pattern]
    rack.shelf_labelling = shelf
    rack.column_labelling = column
    rack.position_template = template


def _codes(rack: Rack, columns: list[RackColumn]) -> list[str]:
    """Return every box code a rack will have, bottom shelf first."""
    ordered = racks.sorted_columns(columns)
    return [
        racks.position_code(rack, ordered, shelf, column)
        for shelf, column in racks.positions(rack, ordered)
    ]


def _duplicates(names: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    twice: set[str] = set()
    for name in names:
        if name in seen:
            twice.add(name)
        seen.add(name)
    return sorted(twice)


def _refuse_taken(session: Session, rack_names: list[str], place_names: list[str]) -> None:
    """Refuse a plan whose names clash with each other or with what exists."""
    twice = _duplicates(rack_names) + _duplicates(place_names)
    if twice:
        raise WizardError(SOURCE_WIZARD, REASON_DUPLICATE, sorted(set(twice)))
    taken: list[str] = []
    if rack_names:
        taken += list(session.scalars(select(Rack.name).where(Rack.name.in_(rack_names))))
    if place_names:
        taken += racks.taken_names(session, place_names, None)
    if taken:
        raise WizardError(SOURCE_WIZARD, REASON_TAKEN, sorted(set(taken)))


def _cabinet_rack(
    cabinet: Cabinet,
    interior: Interior,
    level: LevelPlan,
    name: str,
    room: Room | None,
    pattern: Pattern,
) -> tuple[Rack, list[RackColumn]]:
    """Plan the rack that fills one level of a cabinet.

    The rack is made of the same boards as the cabinet, so the shelves and the
    dividers are as thick as its panels. The columns share the width equally
    and the shelves share the height equally, rounded down to whole
    millimetres, so the rack always fits the level it was made for.
    """
    shelves = level.shelves or 1
    count = level.columns or 1
    divider = cabinet.panel_mm
    width = (interior.width_mm - divider * (count - 1)) // count
    pitch = level.height_mm // shelves
    if width < rack_forms.MIN_COLUMN_WIDTH_MM or width > rack_forms.MAX_COLUMN_WIDTH_MM:
        raise WizardError(SOURCE_WIZARD, REASON_GRID, [name])
    if not rack_forms.MIN_PITCH_MM <= pitch <= rack_forms.MAX_PITCH_MM:
        raise WizardError(SOURCE_WIZARD, REASON_GRID, [name])
    if cabinet.panel_mm >= pitch or divider > rack_forms.MAX_DIVIDER_MM:
        raise WizardError(SOURCE_WIZARD, REASON_GRID, [name])
    rack = Rack(
        name=name,
        room_id=room.id if room else None,
        shelf_count=shelves,
        shelf_pitch_mm=pitch,
        shelf_thickness_mm=cabinet.panel_mm,
        divider_mm=divider,
    )
    _apply_pattern(rack, pattern)
    columns = [RackColumn(index=index, width_mm=width) for index in range(1, count + 1)]
    return rack, columns


def build_cabinet(session: Session, form: Any) -> CabinetOutcome:  # noqa: ANN401
    """Build a cabinet with every level, rack and box the plan describes.

    Nothing is committed here. The caller commits to create it, or rolls back
    to have shown a preview.
    """
    try:
        shape = cabinet_forms.parse_cabinet(form)
    except cabinet_forms.CabinetFormError as error:
        raise WizardError(SOURCE_CABINET, error.reason, error.names) from error
    if session.scalar(select(Cabinet.id).where(Cabinet.name == shape.name)) is not None:
        raise WizardError(SOURCE_CABINET, cabinet_forms.REASON_TAKEN)

    levels = parse_levels(form)
    pattern = parse_pattern(form)
    inner_depth = _optional(
        form.get("inner_depth_mm"),
        places.MIN_FLOOR_MM,
        places.MAX_FLOOR_MM,
        SOURCE_WIZARD,
        REASON_INNER_DEPTH,
    )
    if inner_depth is not None and shape.depth_front_mm and inner_depth > shape.depth_front_mm:
        raise WizardError(SOURCE_WIZARD, REASON_INNER_DEPTH)
    room = pick_room(session, form)

    cabinet = Cabinet(
        name=shape.name,
        label=shape.label,
        room_id=room.id if room else None,
        width_mm=shape.width_mm,
        height_mm=shape.height_mm,
        depth_front_mm=shape.depth_front_mm,
        depth_back_mm=shape.depth_back_mm,
        panel_mm=shape.panel_mm,
        plinth_mm=shape.plinth_mm,
        location=shape.location,
        notes=shape.notes,
    )
    interior = interior_of(cabinet)

    # Everything is planned and every name checked before the first record is
    # added, so a clash refuses the whole cabinet rather than half of it.
    planned: list[tuple[LevelPlan, str | None, Rack | None, list[RackColumn]]] = []
    rack_names: list[str] = []
    place_names: list[str] = []
    for number, level in enumerate(levels, start=1):
        label = level.label
        if label is None and level.kind in NAMED_KINDS:
            label = f"{shape.name}-{number}"
        if level.kind is CompartmentKind.RACK:
            name = label or f"{shape.name}-{number}"
            if len(name) > MAX_RACK_NAME:
                raise WizardError(SOURCE_WIZARD, REASON_LABEL, [name])
            rack, columns = _cabinet_rack(cabinet, interior, level, name, room, pattern)
            rack_names.append(name)
            place_names.extend(_codes(rack, columns))
            planned.append((level, label, rack, columns))
            continue
        if level.kind in {CompartmentKind.TERRARIUM, CompartmentKind.INCUBATOR} and label:
            place_names.append(label)
        planned.append((level, label, None, []))
    _refuse_taken(session, rack_names, place_names)

    session.add(cabinet)
    session.flush()

    needed = sum(level.height_mm for level in levels) + cabinet.panel_mm * (len(levels) - 1)
    problems: list[str] = []
    if needed > interior.height_mm:
        problems.append(
            gettext(PROBLEM_TOO_TALL).format(
                needed=needed,
                available=interior.height_mm,
                missing=needed - interior.height_mm,
            )
        )

    outcomes: list[LevelOutcome] = []
    y_mm = 0
    for number, (level, label, rack, columns) in enumerate(planned, start=1):
        compartment = Compartment(
            level=number,
            column=1,
            kind=level.kind,
            label=label,
            x_mm=0,
            y_mm=y_mm,
            width_mm=interior.width_mm,
            height_mm=level.height_mm,
        )
        outcome_rack: Rack | None = None
        codes: list[str] = []
        if rack is not None:
            problems.extend(racks.validate_fit(rack, columns, interior.width_mm, level.height_mm))
            outcome_rack = racks.create_rack(session, rack, columns)
            compartment.rack_id = outcome_rack.id
            codes = _codes(outcome_rack, racks.load_columns(session, outcome_rack))
        add_compartment(session, cabinet, compartment)
        if needed <= interior.height_mm:
            # Once the levels are too tall together, every one above the gap
            # would repeat the same complaint; the total says it once.
            problems.extend(validate_compartment(session, cabinet, compartment))

        floor_width: int | None = None
        floor_depth: int | None = None
        if compartment.enclosure_id is not None and inner_depth is not None:
            enclosure = session.get(Enclosure, compartment.enclosure_id)
            if enclosure is not None:
                enclosure.floor_width_mm = compartment.width_mm
                enclosure.floor_depth_mm = inner_depth
                floor_width, floor_depth = compartment.width_mm, inner_depth
        outcomes.append(
            LevelOutcome(
                number=number,
                compartment=compartment,
                rack=outcome_rack,
                boxes=len(codes),
                first_code=codes[0] if codes else None,
                last_code=codes[-1] if codes else None,
                box_width_mm=columns[0].width_mm if columns else None,
                box_height_mm=racks.box_height_mm(outcome_rack) if outcome_rack else None,
                floor_width_mm=floor_width,
                floor_depth_mm=floor_depth,
            )
        )
        y_mm += level.height_mm + cabinet.panel_mm
    session.flush()

    view = elevation(session, cabinet)
    return CabinetOutcome(
        cabinet=cabinet,
        room=room,
        interior=interior,
        levels=outcomes,
        used_mm=needed,
        view=view,
        drawing=cabinet_drawing(view, with_boxes=True),
        problems=problems,
    )


def build_rack(session: Session, form: Any) -> RackOutcome:  # noqa: ANN401
    """Build a rack standing on its own, with every box its grid has."""
    try:
        shape = rack_forms.parse_rack(form)
        template = rack_forms.parse_column(session, form)
    except rack_forms.RackFormError as error:
        raise WizardError(SOURCE_RACK, error.reason, error.names) from error
    if session.scalar(select(Rack.id).where(Rack.name == shape.name)) is not None:
        raise WizardError(SOURCE_RACK, rack_forms.REASON_TAKEN, [shape.name])
    count = _whole(form.get("column_count"), 1, racks.MAX_COLUMNS, SOURCE_WIZARD, REASON_COLUMNS)
    pattern = parse_pattern(form)
    room = pick_room(session, form)

    rack = Rack(
        name=shape.name,
        label=shape.label,
        room_id=room.id if room else None,
        shelf_count=shape.shelf_count,
        shelf_pitch_mm=shape.shelf_pitch_mm,
        shelf_thickness_mm=shape.shelf_thickness_mm,
        divider_mm=shape.divider_mm,
        location=shape.location,
        notes=shape.notes,
    )
    _apply_pattern(rack, pattern)
    columns = [
        RackColumn(
            index=index,
            width_mm=template.width_mm,
            box_model_id=template.box_model_id,
            box_model=template.box_model,
            box_width_mm=template.box_width_mm,
            box_depth_mm=template.box_depth_mm,
            box_height_mm=template.box_height_mm,
        )
        for index in range(1, count + 1)
    ]
    codes = _codes(rack, columns)
    _refuse_taken(session, [], codes)

    problems: list[str] = []
    clear = racks.box_height_mm(rack)
    if template.box_width_mm is not None and template.box_width_mm > template.width_mm:
        problems.append(
            gettext(PROBLEM_TUB_WIDE).format(tub=template.box_width_mm, column=template.width_mm)
        )
    if template.box_height_mm is not None and template.box_height_mm > clear:
        problems.append(gettext(PROBLEM_TUB_TALL).format(tub=template.box_height_mm, clear=clear))

    racks.create_rack(session, rack, columns)
    stored = racks.load_columns(session, rack)
    view = racks.rack_view(session, rack)
    return RackOutcome(
        rack=rack,
        room=room,
        columns=stored,
        first_code=codes[0],
        last_code=codes[-1],
        width_mm=racks.required_width_mm(rack, stored),
        height_mm=racks.required_height_mm(rack),
        box_height_mm=clear,
        drawing=rack_drawing(view),
        problems=problems,
    )


def place_drawing(place: Enclosure) -> Drawing:
    """Return a single place as seen from above: its floor, to scale."""
    width = place.floor_width_mm or 0
    depth = place.floor_depth_mm or 0
    css = "s-incubator" if place.kind is EnclosureKind.INCUBATOR else "s-terrarium"
    return Drawing(
        width_mm=width,
        height_mm=depth,
        rects=[
            Rect(
                x=0,
                y=0,
                width=width,
                height=depth,
                css=css,
                # A proper multiplication sign, because these are dimensions.
                title=f"{place.name} · {width} × {depth} mm",  # noqa: RUF001
                label=place.name,
                sub=f"{width} × {depth} mm",  # noqa: RUF001
                largest_mm=largest_text_mm(width),
            )
        ],
    )


def build_place(session: Session, form: Any) -> PlaceOutcome:  # noqa: ANN401
    """Build one terrarium, incubator or quarantine box standing on its own."""
    try:
        parsed = places.parse_place(form)
    except places.PlaceError as error:
        raise WizardError(SOURCE_PLACE, error.reason) from error
    if parsed.kind not in PLACE_KINDS:
        raise WizardError(SOURCE_PLACE, places.REASON_KIND)
    if parsed.floor_width_mm is None or parsed.floor_depth_mm is None:
        # The size is the one thing the guide asks this for: without a floor
        # the fit of an animal cannot be judged at all.
        raise WizardError(SOURCE_WIZARD, REASON_FLOOR)
    if session.scalar(select(Enclosure.id).where(Enclosure.name == parsed.name)) is not None:
        raise WizardError(SOURCE_PLACE, places.REASON_TAKEN)
    room = pick_room(session, form)

    place = Enclosure(
        name=parsed.name,
        kind=parsed.kind,
        room_id=room.id if room else None,
        floor_width_mm=parsed.floor_width_mm,
        floor_depth_mm=parsed.floor_depth_mm,
        notes=parsed.notes,
    )
    session.add(place)
    session.flush()
    return PlaceOutcome(place=place, room=room, drawing=place_drawing(place))


def box_models(session: Session) -> list[BoxModel]:
    """Return the catalogue tubs a new rack can be filled with."""
    return list(session.scalars(select(BoxModel).order_by(BoxModel.vendor, BoxModel.name)))


__all__ = [
    "PATTERNS",
    "PLACE_KINDS",
    "REASON_COLUMNS",
    "REASON_DUPLICATE",
    "REASON_FLOOR",
    "REASON_GRID",
    "REASON_INNER_DEPTH",
    "REASON_LABEL",
    "REASON_LEVEL",
    "REASON_LEVELS",
    "REASON_PATTERN",
    "REASON_ROOM",
    "REASON_TAKEN",
    "SOURCE_CABINET",
    "SOURCE_PLACE",
    "SOURCE_RACK",
    "SOURCE_WIZARD",
    "CabinetOutcome",
    "LevelOutcome",
    "LevelPlan",
    "Pattern",
    "PlaceOutcome",
    "RackOutcome",
    "WizardError",
    "WizardKind",
    "box_models",
    "build_cabinet",
    "build_place",
    "build_rack",
    "parse_levels",
    "parse_pattern",
    "pick_room",
    "place_drawing",
    "suggest_name",
    "values_of",
]
