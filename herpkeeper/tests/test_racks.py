"""Racks: labelling, positions, geometry and resizing.

Every entity id here is made up. Nothing in this file may reference a real Home
Assistant entity, because the repository is public.
"""

from __future__ import annotations

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.enums import AxisLabelling, EnclosureKind, EntityRole, EntityScope
from app.models import Animal, Enclosure, EntityBinding, Rack, RackColumn, Species
from app.racks import (
    add_column,
    axis_labels,
    box_height_mm,
    column_labels,
    column_offsets_mm,
    create_rack,
    delete_rack,
    letter_label,
    load_columns,
    occupied_beyond,
    position_code,
    positions,
    rack_view,
    relabel_positions,
    remove_column,
    required_height_mm,
    required_width_mm,
    resize_rack,
    validate_axis_count,
    validate_axis_labels,
    validate_fit,
    validate_position_template,
)


def _rack(**overrides: object) -> Rack:
    values: dict[str, object] = {
        "name": "R1",
        "label": "Odchov",
        "shelf_count": 3,
        "shelf_pitch_mm": 156,
        "shelf_thickness_mm": 18,
        "divider_mm": 0,
        "shelf_labelling": AxisLabelling.NUMBER,
        "column_labelling": AxisLabelling.LETTER,
        "position_template": "{rack}-{shelf}{column}",
    }
    values.update(overrides)
    return Rack(**values)  # type: ignore[arg-type]


def _columns(*widths: int) -> list[RackColumn]:
    return [RackColumn(index=index, width_mm=width) for index, width in enumerate(widths, start=1)]


def _snake_rack(session: Session) -> Rack:
    """The nine shelf rack of a real cabinet: three LP10 columns and one LP05."""
    rack = _rack(
        name="R2",
        label="Chovný rack",
        shelf_count=9,
        shelf_pitch_mm=94,
        shelf_thickness_mm=4,
        divider_mm=18,
    )
    columns = [
        RackColumn(
            index=1,
            width_mm=244,
            box_model="LP10",
            box_width_mm=234,
            box_depth_mm=550,
            box_height_mm=87,
        ),
        RackColumn(
            index=2,
            width_mm=244,
            box_model="LP10",
            box_width_mm=234,
            box_depth_mm=550,
            box_height_mm=87,
        ),
        RackColumn(
            index=3,
            width_mm=244,
            box_model="LP10",
            box_width_mm=234,
            box_depth_mm=550,
            box_height_mm=87,
        ),
        RackColumn(
            index=4,
            width_mm=178,
            box_model="LP05",
            box_width_mm=125,
            box_depth_mm=462,
            box_height_mm=87,
        ),
    ]
    return create_rack(session, rack, columns)


def _place_animal(session: Session, enclosure: Enclosure, uid: str) -> Animal:
    species = session.scalar(select(Species))
    assert species is not None
    animal = Animal(uid=uid, species_id=species.id, enclosure_id=enclosure.id)
    session.add(animal)
    session.flush()
    return animal


def test_letters_run_past_the_alphabet() -> None:
    assert letter_label(1) == "A"
    assert letter_label(26) == "Z"
    assert letter_label(27) == "AA"
    assert letter_label(28) == "AB"


def test_an_axis_is_numbered_lettered_or_named() -> None:
    assert axis_labels(3, AxisLabelling.NUMBER, None) == ["1", "2", "3"]
    assert axis_labels(3, AxisLabelling.LETTER, None) == ["A", "B", "C"]
    assert axis_labels(2, AxisLabelling.CUSTOM, ["vlevo", "vpravo"]) == ["vlevo", "vpravo"]


def test_a_column_keeps_its_own_name_and_the_rest_fall_back() -> None:
    rack = _rack()
    columns = _columns(200, 200, 200)
    columns[1].label = "úzký"

    assert column_labels(rack, columns) == ["A", "úzký", "C"]


def test_a_position_is_built_from_the_racks_own_pattern() -> None:
    rack = _rack()
    columns = _columns(200, 200)

    assert position_code(rack, columns, 1, 1) == "R1-1A"
    assert position_code(rack, columns, 3, 2) == "R1-3B"


def test_a_pattern_may_name_the_parts_in_any_order() -> None:
    rack = _rack(position_template="{column}{shelf} ({rack})")

    assert position_code(rack, _columns(200, 200), 2, 1) == "A2 (R1)"


def test_named_shelves_are_used_verbatim() -> None:
    rack = _rack(
        shelf_labelling=AxisLabelling.CUSTOM,
        shelf_labels=["horní", "střední", "spodní"],
        position_template="{rack} {shelf} {column}",
    )

    assert position_code(rack, _columns(200), 2, 1) == "R1 střední A"


@pytest.mark.parametrize(
    "template",
    ["{rack}-{slot}", "{rack}-{shelf", "plain text", "{rack}}{shelf}"],
)
def test_a_broken_pattern_is_refused(template: str) -> None:
    assert validate_position_template(template) is not None


def test_a_good_pattern_passes() -> None:
    assert validate_position_template("{rack}-{shelf}{column}") is None


def test_named_positions_have_to_match_the_count_and_be_unique() -> None:
    assert validate_axis_labels(3, AxisLabelling.CUSTOM, ["a", "b"]) is not None
    assert validate_axis_labels(2, AxisLabelling.CUSTOM, ["a", "a"]) is not None
    assert validate_axis_labels(2, AxisLabelling.CUSTOM, ["a", " "]) is not None
    assert validate_axis_labels(2, AxisLabelling.CUSTOM, ["a", "b"]) is None
    assert validate_axis_labels(2, AxisLabelling.NUMBER, None) is None


def test_an_impossible_grid_is_refused() -> None:
    assert validate_axis_count(0, 40) is not None
    assert validate_axis_count(41, 40) is not None
    assert validate_axis_count(4, 40) is None


def test_the_rack_measures_itself_from_its_columns_and_pitch() -> None:
    rack = _rack(shelf_count=9, shelf_pitch_mm=94, shelf_thickness_mm=4, divider_mm=18)
    columns = _columns(244, 244, 244, 178)

    assert required_width_mm(rack, columns) == 964
    assert required_height_mm(rack) == 846
    assert box_height_mm(rack) == 90


def test_a_rack_that_does_not_fit_says_so() -> None:
    rack = _rack(shelf_count=9, shelf_pitch_mm=94, shelf_thickness_mm=4, divider_mm=18)
    columns = _columns(244, 244, 244, 178)

    assert validate_fit(rack, columns, 964, 860) == []
    assert len(validate_fit(rack, columns, 900, 860)) == 1
    assert len(validate_fit(rack, columns, 964, 500)) == 1
    assert len(validate_fit(rack, columns, 900, 500)) == 2
    assert len(validate_fit(rack, [], 964, 860)) == 1


def test_columns_sit_side_by_side_with_the_dividers_between_them() -> None:
    rack = _rack(divider_mm=18)
    columns = _columns(244, 244, 244, 178)

    assert column_offsets_mm(rack, columns) == {1: 0, 2: 262, 3: 524, 4: 786}


def test_creating_a_rack_creates_every_box(seeded_session: Session) -> None:
    rack = create_rack(seeded_session, _rack(), _columns(200, 200))
    columns = load_columns(seeded_session, rack)

    names = sorted(
        seeded_session.scalars(select(Enclosure.name).where(Enclosure.rack_id == rack.id))
    )

    assert len(positions(rack, columns)) == 6
    assert names == ["R1-1A", "R1-1B", "R1-2A", "R1-2B", "R1-3A", "R1-3B"]
    kinds = set(seeded_session.scalars(select(Enclosure.kind).where(Enclosure.rack_id == rack.id)))
    assert kinds == {EnclosureKind.RACK_BOX}


def test_a_rack_of_mixed_columns_gets_all_its_boxes(seeded_session: Session) -> None:
    rack = _snake_rack(seeded_session)

    count = seeded_session.scalar(
        select(func.count(Enclosure.id)).where(Enclosure.rack_id == rack.id)
    )
    view = rack_view(seeded_session, rack)

    assert count == 36
    assert view.total == 36
    assert view.column_labels == ["A", "B", "C", "D"]
    assert view.width_mm == 964
    assert [column.box_model for column in view.columns] == ["LP10", "LP10", "LP10", "LP05"]
    assert view.shelves[0][3].width_mm == 178
    assert view.shelves[0][0].width_mm == 244


def test_a_box_knows_where_it_sits_in_millimetres(seeded_session: Session) -> None:
    rack = _snake_rack(seeded_session)

    view = rack_view(seeded_session, rack)

    bottom_left = view.shelves[0][0]
    top_right = view.shelves[8][3]
    assert (bottom_left.x_mm, bottom_left.y_mm) == (0, 0)
    assert bottom_left.height_mm == 90
    assert (top_right.x_mm, top_right.y_mm) == (786, 752)


def test_the_view_counts_what_is_free(seeded_session: Session) -> None:
    rack = create_rack(seeded_session, _rack(), _columns(200, 200))
    first = seeded_session.scalar(
        select(Enclosure).where(Enclosure.rack_id == rack.id, Enclosure.name == "R1-1A")
    )
    assert first is not None
    _place_animal(seeded_session, first, "PR-9001")

    view = rack_view(seeded_session, rack)

    assert (view.total, view.occupied, view.free) == (6, 1, 5)
    assert view.shelves[0][0].occupied
    assert view.shelves[0][0].animal is not None
    assert view.shelves[0][0].animal.uid == "PR-9001"
    assert not view.shelves[0][1].occupied


def test_adding_a_shelf_keeps_the_boxes_there_were(seeded_session: Session) -> None:
    rack = create_rack(seeded_session, _rack(), _columns(200, 200))

    resize_rack(seeded_session, rack, shelf_count=4)

    count = seeded_session.scalar(
        select(func.count(Enclosure.id)).where(Enclosure.rack_id == rack.id)
    )
    assert count == 8
    assert seeded_session.scalar(
        select(Enclosure).where(Enclosure.rack_id == rack.id, Enclosure.name == "R1-4B")
    )


def test_removing_a_shelf_drops_only_the_empty_boxes(seeded_session: Session) -> None:
    rack = create_rack(seeded_session, _rack(), _columns(200, 200))

    resize_rack(seeded_session, rack, shelf_count=2)

    names = sorted(
        seeded_session.scalars(select(Enclosure.name).where(Enclosure.rack_id == rack.id))
    )
    assert names == ["R1-1A", "R1-1B", "R1-2A", "R1-2B"]


def test_an_occupied_box_blocks_shrinking(seeded_session: Session) -> None:
    rack = create_rack(seeded_session, _rack(), _columns(200, 200))
    last = seeded_session.scalar(
        select(Enclosure).where(Enclosure.rack_id == rack.id, Enclosure.name == "R1-3B")
    )
    assert last is not None
    _place_animal(seeded_session, last, "PR-9002")

    assert occupied_beyond(seeded_session, rack, shelf_count=2, column_count=2) == ["R1-3B"]
    assert occupied_beyond(seeded_session, rack, shelf_count=3, column_count=2) == []


def test_a_column_can_be_added_and_removed(seeded_session: Session) -> None:
    rack = create_rack(seeded_session, _rack(), _columns(200, 200))

    add_column(seeded_session, rack, RackColumn(index=3, width_mm=140, box_model="LP05"))

    assert (
        seeded_session.scalar(select(func.count(Enclosure.id)).where(Enclosure.rack_id == rack.id))
        == 9
    )
    assert seeded_session.scalar(
        select(Enclosure).where(Enclosure.rack_id == rack.id, Enclosure.name == "R1-2C")
    )

    remove_column(seeded_session, rack, 3)

    assert (
        seeded_session.scalar(select(func.count(Enclosure.id)).where(Enclosure.rack_id == rack.id))
        == 6
    )
    assert len(load_columns(seeded_session, rack)) == 2


def test_renaming_a_rack_renames_its_boxes(seeded_session: Session) -> None:
    rack = create_rack(seeded_session, _rack(), _columns(200, 200))
    rack.name = "R9"

    relabel_positions(seeded_session, rack)

    names = sorted(
        seeded_session.scalars(select(Enclosure.name).where(Enclosure.rack_id == rack.id))
    )
    assert names[0] == "R9-1A"


def test_two_boxes_cannot_share_one_position(seeded_session: Session) -> None:
    rack = create_rack(seeded_session, _rack(), _columns(200, 200))
    seeded_session.add(
        Enclosure(name="duplicate", kind=EnclosureKind.RACK_BOX, rack_id=rack.id, shelf=1, column=1)
    )

    with pytest.raises(IntegrityError):
        seeded_session.flush()


def test_removing_a_rack_removes_its_columns_boxes_and_bindings(seeded_session: Session) -> None:
    rack = create_rack(seeded_session, _rack(), _columns(200, 200))
    box = seeded_session.scalar(
        select(Enclosure).where(Enclosure.rack_id == rack.id, Enclosure.name == "R1-1A")
    )
    assert box is not None
    seeded_session.add_all(
        [
            EntityBinding(
                scope=EntityScope.ENCLOSURE,
                enclosure_id=box.id,
                role=EntityRole.HUMIDITY,
                entity_id="sensor.made_up_box_humidity",
            ),
            EntityBinding(
                scope=EntityScope.RACK,
                rack_id=rack.id,
                role=EntityRole.THERMOSTAT,
                entity_id="climate.made_up_rack",
            ),
        ]
    )
    seeded_session.flush()

    delete_rack(seeded_session, rack)

    assert seeded_session.scalar(select(func.count(Enclosure.id))) == 0
    assert seeded_session.scalar(select(func.count(EntityBinding.id))) == 0
    assert seeded_session.scalar(select(func.count(RackColumn.id))) == 0
    assert seeded_session.scalar(select(func.count(Rack.id))) == 0
