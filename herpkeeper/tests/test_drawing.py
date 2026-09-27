"""Turning measured housing into shapes, and keeping the lettering inside them.

The rule this file exists for: a label never leaves the shape it belongs to. A
box 244 mm wide carries a code that would be a third of a metre long at full
size, so the size has to be measured against the shape rather than fixed in the
stylesheet, and dropped when even the smallest readable size would not fit.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.drawing import (
    CHAR_WIDTH,
    MAX_LABEL_MM,
    MIN_TEXT_MM,
    SIDE_PADDING_MM,
    Rect,
    cabinet_drawing,
    largest_text_mm,
    rack_drawing,
)
from app.housing import elevation
from app.importing import apply_housing
from app.models import Cabinet, Rack
from tests.test_importing import _document


def _rect(
    width: int,
    height: int,
    label: str | None,
    sub: str | None = None,
    largest: int = MAX_LABEL_MM,
) -> Rect:
    return Rect(
        x=0,
        y=0,
        width=width,
        height=height,
        css="s-box",
        title="t",
        label=label,
        sub=sub,
        largest_mm=largest,
    )


def _text_width(text: str, size: int) -> float:
    return len(text) * CHAR_WIDTH * size


@pytest.mark.parametrize(
    ("width", "height", "label"),
    [
        (244, 90, "S1-BOX-P1"),
        (964, 846, "Rack"),
        (178, 90, "R2-9D"),
        (300, 600, "Technická skříňka R1"),
        (646, 600, "Šuplíky"),
        (100, 2000, "Šatní sloupec"),
    ],
)
def test_a_label_never_runs_out_of_its_own_shape(width: int, height: int, label: str) -> None:
    rect = _rect(width, height, label)

    if rect.label_size:
        assert _text_width(label, rect.label_size) <= width - 2 * SIDE_PADDING_MM
        assert rect.label_size >= MIN_TEXT_MM


def test_a_shape_too_small_for_readable_lettering_carries_none() -> None:
    rect = _rect(width=40, height=30, label="S1-BOX-P1")

    assert rect.label_size == 0
    assert rect.sub_size == 0


def test_the_second_line_is_dropped_before_the_first() -> None:
    """A shelf-high compartment: the name still fits, the count no longer does."""
    rect = _rect(width=964, height=70, label="Rack", sub="36 / 4")

    assert rect.label_size > 0
    assert rect.sub_size == 0


def test_both_lines_sit_inside_a_roomy_shape() -> None:
    rect = _rect(width=964, height=846, label="Rack", sub="36 / 4")

    assert rect.label_size > 0
    assert rect.sub_size > 0
    assert rect.label_y < rect.sub_y
    assert rect.y < rect.label_y - rect.label_size
    assert rect.sub_y < rect.y + rect.height


def test_a_wide_flat_shape_is_limited_by_its_height() -> None:
    rect = _rect(width=2000, height=80, label="T1")

    assert 0 < rect.label_size <= int(80 * 0.55)


def test_lettering_follows_the_size_of_the_drawing_it_is_on() -> None:
    """The same code on a small rack is set smaller than on a tall cabinet."""
    on_a_rack = _rect(width=486, height=138, label="S1-BOX-P1", largest=largest_text_mm(486))
    on_a_cabinet = _rect(width=486, height=138, label="S1-BOX-P1", largest=largest_text_mm(1980))

    assert on_a_rack.label_size < on_a_cabinet.label_size
    assert largest_text_mm(486) == 30
    assert largest_text_mm(1980) == 62


def test_every_label_of_a_real_cabinet_stays_inside_its_shape(seeded_session: Session) -> None:
    apply_housing(seeded_session, _document())
    cabinet = seeded_session.scalar(select(Cabinet).where(Cabinet.name == "SA"))
    assert cabinet is not None

    drawing = cabinet_drawing(elevation(seeded_session, cabinet))

    assert drawing.rects
    for rect in drawing.rects:
        if rect.label_size:
            assert _text_width(rect.label or "", rect.label_size) <= rect.width
            assert rect.y <= rect.label_y <= rect.y + rect.height
        if rect.sub_size:
            assert _text_width(rect.sub or "", rect.sub_size) <= rect.width
            assert rect.y <= rect.sub_y <= rect.y + rect.height


def test_the_drawing_is_the_cabinet_in_millimetres(seeded_session: Session) -> None:
    apply_housing(seeded_session, _document())
    cabinet = seeded_session.scalar(select(Cabinet).where(Cabinet.name == "SA"))
    assert cabinet is not None

    drawing = cabinet_drawing(elevation(seeded_session, cabinet))

    assert drawing.view_box == "0 0 1000 2600"
    assert drawing.aspect == "1000 / 2600"


def test_a_rack_drawn_alone_is_its_own_size(seeded_session: Session) -> None:
    apply_housing(seeded_session, _document())
    rack = seeded_session.scalar(select(Rack).where(Rack.name == "RA"))
    assert rack is not None

    from app.racks import rack_view

    drawing = rack_drawing(rack_view(seeded_session, rack))

    assert drawing.view_box == "0 0 964 846"
    assert len(drawing.rects) == 36
    for rect in drawing.rects:
        assert rect.x >= 0
        assert rect.x + rect.width <= 964
        assert rect.y >= 0
        assert rect.y + rect.height <= 846


def test_a_rack_compartment_is_left_blank_under_its_own_boxes(seeded_session: Session) -> None:
    """Its name in the middle would sit on top of the box codes covering it."""
    apply_housing(seeded_session, _document())
    cabinet = seeded_session.scalar(select(Cabinet).where(Cabinet.name == "SA"))
    assert cabinet is not None
    view = elevation(seeded_session, cabinet)

    with_boxes = cabinet_drawing(view)
    without = cabinet_drawing(view, with_boxes=False)

    rack_rect = next(rect for rect in without.rects if rect.label == "rack" or rect.sub == "36 / 0")
    assert rack_rect.sub == "36 / 0"
    assert all(rect.label != "rack" for rect in with_boxes.rects)
