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

# Below this, a label would be smaller than the line it sits on, so the shape
# carries only its tooltip.
MIN_LABEL_WIDTH_MM: Final[int] = 240
MIN_LABEL_HEIGHT_MM: Final[int] = 130
MIN_SUBLABEL_HEIGHT_MM: Final[int] = 300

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

    @property
    def centre_x(self) -> int:
        """The horizontal middle, where a label is anchored."""
        return self.x + self.width // 2

    @property
    def label_y(self) -> int:
        """Where the first line of the label sits."""
        if self.sub is None:
            return self.y + self.height // 2 + 22
        return self.y + self.height // 2 - 18

    @property
    def sub_y(self) -> int:
        """Where the second line of the label sits."""
        return self.y + self.height // 2 + 62

    @property
    def roomy(self) -> bool:
        """Whether a label fits inside at all."""
        return self.width >= MIN_LABEL_WIDTH_MM and self.height >= MIN_LABEL_HEIGHT_MM

    @property
    def roomy_for_two(self) -> bool:
        """Whether a second line fits inside."""
        return self.width >= MIN_LABEL_WIDTH_MM and self.height >= MIN_SUBLABEL_HEIGHT_MM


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


def box_rect(drawing_height_mm: int, slot: BoxSlot, href: str | None, warn: bool = False) -> Rect:
    """Return one rack box as a rectangle."""
    if slot.occupied and slot.animal is not None:
        css = "s-box-warn" if warn else "s-box"
        label = slot.animal.name or slot.code
        title = f"{slot.code} · {slot.animal.uid}"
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
    )


def compartment_rect(drawing_height_mm: int, rect: CompartmentRect, href: str | None) -> Rect:
    """Return one compartment as a rectangle."""
    compartment = rect.compartment
    label = compartment.label or None
    sub: str | None = None
    if rect.rack is not None:
        sub = f"{len(rect.boxes)} / {rect.occupied}"
    elif rect.animal is not None:
        sub = rect.animal.name or rect.animal.uid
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
    rects: list[Rect] = []

    for rect in view.compartments:
        target: str | None = None
        if rect.rack is not None and rack_href:
            target = rack_href.format(id=rect.rack.id)
        elif rect.enclosure is not None and enclosure_href:
            target = enclosure_href.format(id=rect.enclosure.id)
        elif cabinet_href:
            target = cabinet_href.format(id=view.cabinet.id)
        rects.append(compartment_rect(height, rect, target))

        if with_boxes and rect.rack is not None:
            for slot in rect.boxes:
                box_target = (
                    enclosure_href.format(id=slot.enclosure.id)
                    if enclosure_href and slot.enclosure is not None
                    else None
                )
                rects.append(box_rect(height, slot, box_target))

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

    rects: list[Rect] = []
    for row in view.shelves:
        for slot in row:
            placed = BoxSlot(
                shelf=slot.shelf,
                column=slot.column,
                code=slot.code,
                enclosure=slot.enclosure,
                animal=slot.animal,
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
            rects.append(box_rect(height, placed, target))

    return Drawing(width_mm=width, height_mm=height, rects=rects)
