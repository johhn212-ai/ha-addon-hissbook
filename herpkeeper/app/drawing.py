"""Turning measured housing into something a browser can draw.

An elevation is drawn in the cabinet's own millimetres: the SVG gets a viewBox
of the cabinet's outer size, so every rectangle is placed on the figure the
joiner worked to and nothing is scaled by hand. The only conversion is the
direction of y — a cabinet is measured up from its floor and SVG counts down
from the top.

Colour is not decided here. Every shape carries a class name and the stylesheet
decides what it looks like, so the same drawing works in the light theme, the
dark one and on paper.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final

from app.enums import CompartmentKind
from app.housing import CabinetElevation, CompartmentRect
from app.racks import BoxSlot, RackView, box_height_mm, column_offsets_mm, required_width_mm

# Lettering is measured in the drawing's own millimetres, like everything else.
# A label is set as large as it can be and dropped once it would have to be
# smaller than MIN_TEXT_MM, which is the point where it stops being readable on
# a phone. CHAR_WIDTH is how wide an average character of the display face is
# as a fraction of its size; it is deliberately generous, because a label that
# runs out of its own box and across the next one is worse than no label.
MAX_LABEL_MM: Final[int] = 62
MIN_TEXT_MM: Final[int] = 24
SIDE_PADDING_MM: Final[int] = 18
CHAR_WIDTH: Final[float] = 0.62
# A drawing is shown at whatever width its card allows, so a size fixed in
# millimetres reads as huge on a small rack and as small on a tall cabinet.
# The ceiling therefore follows the drawing itself.
LABEL_OF_WIDTH: Final[int] = 16
SUB_SHARE: Final[float] = 0.87

KIND_CLASS: Final[dict[CompartmentKind, str]] = {
    CompartmentKind.TERRARIUM: "s-terrarium",
    CompartmentKind.RACK: "s-rack",
    CompartmentKind.INCUBATOR: "s-incubator",
    CompartmentKind.TECHNICAL: "s-technical",
    CompartmentKind.STORAGE: "s-storage",
    CompartmentKind.WARDROBE: "s-storage",
    CompartmentKind.DRAWERS: "s-storage",
    CompartmentKind.APPLIANCE: "s-technical",
    CompartmentKind.EMPTY: "s-empty",
}


@dataclass(frozen=True)
class Rect:
    """One rectangle of a drawing, in millimetres, y already flipped."""

    x: int
    y: int
    width: int
    height: int
    css: str
    title: str
    label: str | None = None
    sub: str | None = None
    href: str | None = None
    # The largest the lettering may be, taken from the drawing this shape is
    # part of rather than from the shape.
    largest_mm: int = MAX_LABEL_MM

    @property
    def centre_x(self) -> int:
        """The horizontal middle, where a label is anchored."""
        return self.x + self.width // 2

    def _size_for(self, text: str | None, largest: int, share_of_height: float) -> int:
        """Return the size this text can be set in, or 0 if it cannot fit."""
        if not text:
            return 0
        room = self.width - 2 * SIDE_PADDING_MM
        if room <= 0:
            return 0
        size = min(
            float(largest),
            room / (len(text) * CHAR_WIDTH),
            self.height * share_of_height,
        )
        return int(size) if size >= MIN_TEXT_MM else 0

    @property
    def label_size(self) -> int:
        """The size of the first line, 0 when it does not fit."""
        share = 0.38 if self.sub else 0.55
        return self._size_for(self.label, self.largest_mm, share)

    @property
    def sub_size(self) -> int:
        """The size of the second line, 0 when it does not fit."""
        if not self.label_size:
            return 0
        return self._size_for(self.sub, int(self.largest_mm * SUB_SHARE), 0.32)

    @property
    def label_y(self) -> int:
        """The baseline of the first line, the block centred in the shape."""
        middle = self.y + self.height / 2
        if not self.sub_size:
            return int(middle + self.label_size * 0.36)
        block = self.label_size + self.sub_size * 1.4
        return int(middle - block / 2 + self.label_size)

    @property
    def sub_y(self) -> int:
        """The baseline of the second line."""
        return int(self.label_y + self.sub_size * 1.4)


@dataclass(frozen=True)
class Drawing:
    """A whole elevation: its size in millimetres and the shapes on it."""

    width_mm: int
    height_mm: int
    rects: list[Rect] = field(default_factory=list)
    plinth: Rect | None = None

    @property
    def view_box(self) -> str:
        """The SVG viewBox, so the drawing is in millimetres."""
        return f"0 0 {self.width_mm} {self.height_mm}"

    @property
    def aspect(self) -> str:
        """The height as a percentage of the width, for a CSS aspect ratio."""
        return f"{self.width_mm} / {self.height_mm}"


def _flip(height_mm: int, y_mm: int, shape_height_mm: int) -> int:
    """Turn a height above the floor into an SVG y, which counts down."""
    return height_mm - y_mm - shape_height_mm


def largest_text_mm(drawing_width_mm: int) -> int:
    """The ceiling for lettering on a drawing of this width."""
    return max(MIN_TEXT_MM, min(MAX_LABEL_MM, drawing_width_mm // LABEL_OF_WIDTH))


def box_rect(
    drawing_height_mm: int,
    slot: BoxSlot,
    href: str | None,
    warn: bool = False,
    largest_mm: int = MAX_LABEL_MM,
) -> Rect:
    """Return one rack box as a rectangle."""
    if slot.occupied and slot.animal is not None:
        css = "s-box-warn" if warn else "s-box"
        label = slot.names or slot.code
        title = f"{slot.code} · " + ", ".join(animal.uid for animal in slot.residents)
    else:
        css = "s-box-free"
        label = slot.code
        title = slot.code
    return Rect(
        x=slot.x_mm,
        y=_flip(drawing_height_mm, slot.y_mm, slot.height_mm),
        width=slot.width_mm,
        height=slot.height_mm,
        css=css,
        title=title,
        label=label,
        href=href,
        largest_mm=largest_mm,
    )


def compartment_rect(
    drawing_height_mm: int,
    rect: CompartmentRect,
    href: str | None,
    lettered: bool = True,
    largest_mm: int = MAX_LABEL_MM,
) -> Rect:
    """Return one compartment as a rectangle.

    A compartment whose boxes are drawn over it is left blank: its own name in
    the middle would sit on top of the codes of the boxes covering it, and the
    boxes are the more useful thing to read.
    """
    compartment = rect.compartment
    label = compartment.label or None
    sub: str | None = None
    if rect.rack is not None:
        sub = f"{len(rect.boxes)} / {rect.occupied}"
    elif rect.animal is not None:
        sub = rect.names
    if not lettered:
        label = None
        sub = None
    return Rect(
        x=rect.x_mm,
        y=_flip(drawing_height_mm, rect.y_mm, rect.height_mm),
        width=rect.width_mm,
        height=rect.height_mm,
        css=KIND_CLASS.get(compartment.kind, "s-empty"),
        # A proper multiplication sign, because these are dimensions.
        title=f"{label or compartment.kind.value} · {rect.width_mm} × {rect.height_mm} mm",  # noqa: RUF001
        label=label,
        sub=sub,
        href=href,
        largest_mm=largest_mm,
    )


def cabinet_drawing(
    view: CabinetElevation,
    cabinet_href: str | None = None,
    enclosure_href: str | None = None,
    rack_href: str | None = None,
    with_boxes: bool = True,
) -> Drawing:
    """Return the cabinet as a drawing, its racks subdivided into boxes.

    The hrefs are patterns with a single ``{id}`` in them, so this module needs
    to know nothing about how the application names its routes.
    """
    height = view.cabinet.height_mm
    largest = largest_text_mm(view.cabinet.width_mm)
    rects: list[Rect] = []

    for rect in view.compartments:
        target: str | None = None
        if rect.rack is not None and rack_href:
            target = rack_href.format(id=rect.rack.id)
        elif rect.enclosure is not None and enclosure_href:
            target = enclosure_href.format(id=rect.enclosure.id)
        elif cabinet_href:
            target = cabinet_href.format(id=view.cabinet.id)
        covered = with_boxes and rect.rack is not None and bool(rect.boxes)
        rects.append(
            compartment_rect(height, rect, target, lettered=not covered, largest_mm=largest)
        )

        if with_boxes and rect.rack is not None:
            for slot in rect.boxes:
                box_target = (
                    enclosure_href.format(id=slot.enclosure.id)
                    if enclosure_href and slot.enclosure is not None
                    else None
                )
                rects.append(box_rect(height, slot, box_target, largest_mm=largest))

    plinth = None
    if view.cabinet.plinth_mm:
        plinth = Rect(
            x=0,
            y=height - view.cabinet.plinth_mm,
            width=view.cabinet.width_mm,
            height=view.cabinet.plinth_mm,
            css="s-plinth",
            title="sokl",
        )

    return Drawing(width_mm=view.cabinet.width_mm, height_mm=height, rects=rects, plinth=plinth)


def rack_drawing(view: RackView, enclosure_href: str | None = None) -> Drawing:
    """Return a rack on its own as a drawing, without a cabinet around it."""
    width = required_width_mm(view.rack, view.columns)
    height = view.rack.shelf_count * view.rack.shelf_pitch_mm
    offsets = column_offsets_mm(view.rack, view.columns)
    box_height = box_height_mm(view.rack)
    largest = largest_text_mm(width)

    rects: list[Rect] = []
    for row in view.shelves:
        for slot in row:
            placed = BoxSlot(
                shelf=slot.shelf,
                column=slot.column,
                code=slot.code,
                enclosure=slot.enclosure,
                animal=slot.animal,
                animals=slot.animals,
                definition=slot.definition,
                x_mm=offsets[slot.column],
                y_mm=(slot.shelf - 1) * view.rack.shelf_pitch_mm,
                width_mm=slot.width_mm,
                height_mm=box_height,
            )
            target = (
                enclosure_href.format(id=slot.enclosure.id)
                if enclosure_href and slot.enclosure is not None
                else None
            )
            rects.append(box_rect(height, placed, target, largest_mm=largest))

    return Drawing(width_mm=width, height_mm=height, rects=rects)
