"""Cabinets and compartments, checked against a cabinet that really exists.

The figures in test_a_real_cabinet_fits_the_model come from a keeper's own
joinery drawing. If the model cannot hold that cabinet it cannot hold anyone's,
so the test is the acceptance criterion for the whole housing model.
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.enums import AxisLabelling, CompartmentKind, EnclosureKind
from app.housing import (
    add_compartment,
    build_level,
    delete_cabinet,
    elevation,
    interior_of,
    validate_compartment,
)
from app.models import Animal, Cabinet, Compartment, Enclosure, Rack, RackColumn, Room, Species
from app.racks import create_rack


def _cabinet(**overrides: object) -> Cabinet:
    values: dict[str, object] = {
        "name": "S1",
        "label": "Chovná skříň",
        "width_mm": 1000,
        "height_mm": 2000,
        "panel_mm": 18,
        "plinth_mm": 0,
    }
    values.update(overrides)
    return Cabinet(**values)  # type: ignore[arg-type]


def _snake_rack(session: Session) -> Rack:
    rack = Rack(
        name="R2",
        shelf_count=9,
        shelf_pitch_mm=94,
        shelf_thickness_mm=4,
        divider_mm=18,
        column_labelling=AxisLabelling.LETTER,
    )
    columns = [
        RackColumn(index=1, width_mm=244, box_model="LP10"),
        RackColumn(index=2, width_mm=244, box_model="LP10"),
        RackColumn(index=3, width_mm=244, box_model="LP10"),
        RackColumn(index=4, width_mm=178, box_model="LP05"),
    ]
    return create_rack(session, rack, columns)


def test_the_interior_is_the_cabinet_less_its_panels_and_plinth() -> None:
    interior = interior_of(_cabinet(width_mm=1600, height_mm=2600, panel_mm=18, plinth_mm=100))

    assert interior.x_mm == 18
    assert interior.y_mm == 118
    assert interior.width_mm == 1564
    assert interior.height_mm == 2464


def test_a_level_is_filled_left_to_right(seeded_session: Session) -> None:
    cabinet = _cabinet()
    seeded_session.add(cabinet)
    seeded_session.flush()

    created = build_level(
        seeded_session,
        cabinet,
        level=1,
        y_mm=0,
        height_mm=800,
        sections=[
            (CompartmentKind.TERRARIUM, "T1", 600),
            (CompartmentKind.TECHNICAL, "technika", 346),
        ],
    )

    assert [item.x_mm for item in created] == [0, 618]
    assert [item.width_mm for item in created] == [600, 346]
    assert [item.column for item in created] == [1, 2]
    terrarium = seeded_session.get(Enclosure, created[0].enclosure_id)
    assert terrarium is not None
    assert terrarium.kind is EnclosureKind.TERRARIUM
    assert created[1].enclosure_id is None


def test_a_compartment_outside_the_cabinet_is_refused(seeded_session: Session) -> None:
    cabinet = _cabinet()
    seeded_session.add(cabinet)
    seeded_session.flush()

    too_wide = Compartment(
        cabinet_id=cabinet.id,
        level=1,
        column=1,
        kind=CompartmentKind.STORAGE,
        x_mm=0,
        y_mm=0,
        width_mm=1200,
        height_mm=400,
    )

    assert validate_compartment(seeded_session, cabinet, too_wide) != []


def test_two_compartments_cannot_overlap(seeded_session: Session) -> None:
    cabinet = _cabinet()
    seeded_session.add(cabinet)
    seeded_session.flush()
    build_level(
        seeded_session,
        cabinet,
        level=1,
        y_mm=0,
        height_mm=800,
        sections=[(CompartmentKind.STORAGE, "úklid", 900)],
    )

    clash = Compartment(
        cabinet_id=cabinet.id,
        level=2,
        column=1,
        kind=CompartmentKind.STORAGE,
        x_mm=100,
        y_mm=400,
        width_mm=500,
        height_mm=400,
    )

    problems = validate_compartment(seeded_session, cabinet, clash)

    assert any("úklid" in problem for problem in problems)


def test_a_compartment_for_animals_has_to_hold_something(seeded_session: Session) -> None:
    cabinet = _cabinet()
    seeded_session.add(cabinet)
    seeded_session.flush()

    empty_rack = Compartment(
        cabinet_id=cabinet.id,
        level=1,
        column=1,
        kind=CompartmentKind.RACK,
        x_mm=0,
        y_mm=0,
        width_mm=900,
        height_mm=800,
    )

    assert validate_compartment(seeded_session, cabinet, empty_rack) != []


def test_a_rack_may_only_go_into_a_rack_compartment(seeded_session: Session) -> None:
    cabinet = _cabinet()
    seeded_session.add(cabinet)
    seeded_session.flush()
    rack = _snake_rack(seeded_session)

    wrong = Compartment(
        cabinet_id=cabinet.id,
        level=1,
        column=1,
        kind=CompartmentKind.STORAGE,
        x_mm=0,
        y_mm=0,
        width_mm=964,
        height_mm=860,
        rack_id=rack.id,
    )

    assert validate_compartment(seeded_session, cabinet, wrong) != []


def test_the_elevation_places_every_box_in_the_cabinet(seeded_session: Session) -> None:
    cabinet = _cabinet(width_mm=1000, height_mm=2600, panel_mm=18, plinth_mm=0)
    seeded_session.add(cabinet)
    seeded_session.flush()
    rack = _snake_rack(seeded_session)
    add_compartment(
        seeded_session,
        cabinet,
        Compartment(
            level=3,
            column=1,
            kind=CompartmentKind.RACK,
            label="rack",
            x_mm=0,
            y_mm=600,
            width_mm=964,
            height_mm=860,
            rack_id=rack.id,
        ),
    )

    view = elevation(seeded_session, cabinet)
    rect = view.compartments[0]

    assert len(rect.boxes) == 36
    assert rect.reserve_mm == 14
    bottom_left = min(rect.boxes, key=lambda box: (box.y_mm, box.x_mm))
    assert bottom_left.x_mm == 18
    assert bottom_left.y_mm == 618
    assert view.places == 36
    assert view.occupied == 0
    assert view.free == 36


def test_a_terrarium_compartment_counts_its_occupant(seeded_session: Session) -> None:
    cabinet = _cabinet()
    seeded_session.add(cabinet)
    seeded_session.flush()
    created = build_level(
        seeded_session,
        cabinet,
        level=1,
        y_mm=0,
        height_mm=600,
        sections=[(CompartmentKind.TERRARIUM, "T1", 900)],
    )
    species = seeded_session.scalar(select(Species))
    assert species is not None
    seeded_session.add(
        Animal(uid="PV-9001", species_id=species.id, enclosure_id=created[0].enclosure_id)
    )
    seeded_session.flush()

    view = elevation(seeded_session, cabinet)

    assert view.places == 1
    assert view.occupied == 1
    assert view.compartments[0].animal is not None
    assert view.compartments[0].animal.uid == "PV-9001"


def test_removing_a_cabinet_removes_what_it_held(seeded_session: Session) -> None:
    cabinet = _cabinet(width_mm=1000, height_mm=2600)
    seeded_session.add(cabinet)
    seeded_session.flush()
    rack = _snake_rack(seeded_session)
    add_compartment(
        seeded_session,
        cabinet,
        Compartment(
            level=1,
            column=1,
            kind=CompartmentKind.RACK,
            x_mm=0,
            y_mm=0,
            width_mm=964,
            height_mm=860,
            rack_id=rack.id,
        ),
    )
    build_level(
        seeded_session,
        cabinet,
        level=2,
        y_mm=900,
        height_mm=570,
        sections=[(CompartmentKind.TERRARIUM, "T4", 964)],
    )

    delete_cabinet(seeded_session, cabinet)

    assert seeded_session.scalar(select(func.count(Cabinet.id))) == 0
    assert seeded_session.scalar(select(func.count(Compartment.id))) == 0
    assert seeded_session.scalar(select(func.count(Rack.id))) == 0
    assert seeded_session.scalar(select(func.count(Enclosure.id))) == 0


def test_a_real_cabinet_fits_the_model(seeded_session: Session) -> None:
    """Build one keeper's cabinet 2 from its drawing and check it comes out right.

    Corpus 1000 x 2600 x 600, four levels: drawers and a computer at the
    bottom, a technical compartment and a printer above them, then a nine shelf
    rack of 27 LP10 and 9 LP05 boxes, and a terrarium across the top.
    """
    room = Room(name="chovná místnost")
    seeded_session.add(room)
    seeded_session.flush()

    cabinet = _cabinet(
        name="S2",
        label="Skříň 2",
        room_id=room.id,
        width_mm=1000,
        height_mm=2600,
        depth_front_mm=600,
        depth_back_mm=600,
        panel_mm=18,
        plinth_mm=0,
    )
    seeded_session.add(cabinet)
    seeded_session.flush()

    build_level(
        seeded_session,
        cabinet,
        level=1,
        y_mm=0,
        height_mm=600,
        sections=[
            (CompartmentKind.DRAWERS, "šuplíky", 646),
            (CompartmentKind.EMPTY, "PC", 300),
        ],
    )
    build_level(
        seeded_session,
        cabinet,
        level=2,
        y_mm=618,
        height_mm=480,
        sections=[
            (CompartmentKind.TECHNICAL, "technická skříňka", 426),
            (CompartmentKind.APPLIANCE, "tiskárna", 520),
        ],
    )
    rack = _snake_rack(seeded_session)
    add_compartment(
        seeded_session,
        cabinet,
        Compartment(
            level=3,
            column=1,
            kind=CompartmentKind.RACK,
            label="rack",
            x_mm=0,
            y_mm=1116,
            width_mm=964,
            height_mm=860,
            rack_id=rack.id,
        ),
    )
    build_level(
        seeded_session,
        cabinet,
        level=4,
        y_mm=1994,
        height_mm=570,
        sections=[(CompartmentKind.TERRARIUM, "T4", 964)],
    )

    view = elevation(seeded_session, cabinet)

    assert len(view.compartments) == 6
    assert view.places == 37
    assert view.occupied == 0
    for rect in view.compartments:
        assert validate_compartment(seeded_session, cabinet, rect.compartment) == []
        assert rect.x_mm + rect.width_mm <= cabinet.width_mm
        assert rect.y_mm + rect.height_mm <= cabinet.height_mm

    rack_rect = next(rect for rect in view.compartments if rect.rack is not None)
    assert len(rack_rect.boxes) == 36
    assert rack_rect.reserve_mm == 14
    assert {box.definition.box_model for box in rack_rect.boxes if box.definition} == {
        "LP10",
        "LP05",
    }
