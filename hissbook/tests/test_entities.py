"""Which Home Assistant entity applies where.

Every entity id here is made up. Nothing in this file may reference a real Home
Assistant entity, because the repository is public.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.entities import attach_to_shelves, chain_of, resolve_for_enclosure
from app.enums import CompartmentKind, EnclosureKind, EntityRole, EntityScope
from app.housing import add_compartment
from app.models import Cabinet, Compartment, Enclosure, EntityBinding, Rack, RackColumn, Room
from app.racks import create_rack


def _housing(session: Session) -> tuple[Room, Cabinet, Compartment, Rack]:
    room = Room(name="chovná místnost")
    session.add(room)
    session.flush()

    cabinet = Cabinet(
        name="S2", room_id=room.id, width_mm=1000, height_mm=2600, panel_mm=18, plinth_mm=0
    )
    session.add(cabinet)
    session.flush()

    rack = create_rack(
        session,
        Rack(name="R2", shelf_count=9, shelf_pitch_mm=94, shelf_thickness_mm=4, divider_mm=18),
        [
            RackColumn(index=1, width_mm=244),
            RackColumn(index=2, width_mm=244),
            RackColumn(index=3, width_mm=244),
            RackColumn(index=4, width_mm=178),
        ],
    )
    compartment = add_compartment(
        session,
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
    return room, cabinet, compartment, rack


def _box(session: Session, rack: Rack, shelf: int, column: int) -> Enclosure:
    box = session.scalar(
        select(Enclosure).where(
            Enclosure.rack_id == rack.id, Enclosure.shelf == shelf, Enclosure.column == column
        )
    )
    assert box is not None
    return box


def test_the_chain_walks_from_the_box_to_the_room(seeded_session: Session) -> None:
    room, cabinet, compartment, rack = _housing(seeded_session)
    box = _box(seeded_session, rack, 2, 1)

    chain = chain_of(seeded_session, box)

    assert chain.rack is not None
    assert chain.rack.id == rack.id
    assert chain.compartment is not None
    assert chain.compartment.id == compartment.id
    assert chain.cabinet is not None
    assert chain.cabinet.id == cabinet.id
    assert chain.room_id == room.id


def test_the_nearest_attachment_wins(seeded_session: Session) -> None:
    room, cabinet, compartment, rack = _housing(seeded_session)
    box = _box(seeded_session, rack, 2, 1)
    seeded_session.add_all(
        [
            EntityBinding(
                scope=EntityScope.ROOM,
                room_id=room.id,
                role=EntityRole.TEMP_WARM,
                entity_id="sensor.made_up_room_warm",
            ),
            EntityBinding(
                scope=EntityScope.CABINET,
                cabinet_id=cabinet.id,
                role=EntityRole.TEMP_WARM,
                entity_id="sensor.made_up_cabinet_warm",
            ),
            EntityBinding(
                scope=EntityScope.COMPARTMENT,
                compartment_id=compartment.id,
                role=EntityRole.TEMP_WARM,
                entity_id="sensor.made_up_compartment_warm",
            ),
            EntityBinding(
                scope=EntityScope.RACK,
                rack_id=rack.id,
                role=EntityRole.TEMP_WARM,
                entity_id="sensor.made_up_rack_warm",
            ),
            EntityBinding(
                scope=EntityScope.COLUMN,
                rack_id=rack.id,
                column=1,
                role=EntityRole.TEMP_WARM,
                entity_id="sensor.made_up_column_warm",
            ),
            EntityBinding(
                scope=EntityScope.SHELF,
                rack_id=rack.id,
                shelf=2,
                role=EntityRole.TEMP_WARM,
                entity_id="sensor.made_up_shelf_warm",
            ),
            EntityBinding(
                scope=EntityScope.ENCLOSURE,
                enclosure_id=box.id,
                role=EntityRole.TEMP_WARM,
                entity_id="sensor.made_up_box_warm",
            ),
        ]
    )
    seeded_session.flush()

    resolved = resolve_for_enclosure(seeded_session, box)

    assert resolved[EntityRole.TEMP_WARM].entity_id == "sensor.made_up_box_warm"
    assert resolved[EntityRole.TEMP_WARM].scope is EntityScope.ENCLOSURE
    assert not resolved[EntityRole.TEMP_WARM].inherited


def test_each_level_takes_over_when_the_nearer_one_is_missing(seeded_session: Session) -> None:
    room, cabinet, compartment, rack = _housing(seeded_session)
    box = _box(seeded_session, rack, 2, 1)
    seeded_session.add_all(
        [
            EntityBinding(
                scope=EntityScope.ROOM,
                room_id=room.id,
                role=EntityRole.TEMP_AMBIENT,
                entity_id="sensor.made_up_room_ambient",
            ),
            EntityBinding(
                scope=EntityScope.CABINET,
                cabinet_id=cabinet.id,
                role=EntityRole.HUMIDITY,
                entity_id="sensor.made_up_cabinet_humidity",
            ),
            EntityBinding(
                scope=EntityScope.COMPARTMENT,
                compartment_id=compartment.id,
                role=EntityRole.CAMERA,
                entity_id="camera.made_up_compartment",
            ),
            EntityBinding(
                scope=EntityScope.SHELF,
                rack_id=rack.id,
                shelf=2,
                role=EntityRole.TEMP_WARM,
                entity_id="sensor.made_up_shelf_warm",
            ),
        ]
    )
    seeded_session.flush()

    resolved = resolve_for_enclosure(seeded_session, box)

    assert resolved[EntityRole.TEMP_AMBIENT].scope is EntityScope.ROOM
    assert resolved[EntityRole.HUMIDITY].scope is EntityScope.CABINET
    assert resolved[EntityRole.CAMERA].scope is EntityScope.COMPARTMENT
    assert resolved[EntityRole.TEMP_WARM].scope is EntityScope.SHELF
    assert all(entity.inherited for entity in resolved.values())


def test_a_shelf_sensor_covers_that_shelf_only(seeded_session: Session) -> None:
    _room, _cabinet, _compartment, rack = _housing(seeded_session)
    seeded_session.add(
        EntityBinding(
            scope=EntityScope.SHELF,
            rack_id=rack.id,
            shelf=1,
            role=EntityRole.TEMP_COOL,
            entity_id="sensor.made_up_shelf_one_cool",
        )
    )
    seeded_session.flush()

    on_shelf = resolve_for_enclosure(seeded_session, _box(seeded_session, rack, 1, 2))
    elsewhere = resolve_for_enclosure(seeded_session, _box(seeded_session, rack, 2, 2))

    assert on_shelf[EntityRole.TEMP_COOL].entity_id == "sensor.made_up_shelf_one_cool"
    assert EntityRole.TEMP_COOL not in elsewhere


def test_a_heating_zone_is_one_entity_on_a_run_of_shelves(seeded_session: Session) -> None:
    _room, _cabinet, _compartment, rack = _housing(seeded_session)

    attach_to_shelves(
        seeded_session,
        rack,
        [1, 2, 3, 4, 5],
        EntityRole.THERMOSTAT,
        "climate.made_up_rack_lower",
        label="zóna dolní",
    )
    attach_to_shelves(
        seeded_session,
        rack,
        [6, 7, 8, 9],
        EntityRole.THERMOSTAT,
        "climate.made_up_rack_upper",
        label="zóna horní",
    )

    lower = resolve_for_enclosure(seeded_session, _box(seeded_session, rack, 5, 1))
    upper = resolve_for_enclosure(seeded_session, _box(seeded_session, rack, 6, 1))

    assert lower[EntityRole.THERMOSTAT].entity_id == "climate.made_up_rack_lower"
    assert lower[EntityRole.THERMOSTAT].label == "zóna dolní"
    assert upper[EntityRole.THERMOSTAT].entity_id == "climate.made_up_rack_upper"


def test_one_shelf_of_a_zone_can_still_be_overridden(seeded_session: Session) -> None:
    _room, _cabinet, _compartment, rack = _housing(seeded_session)
    attach_to_shelves(
        seeded_session, rack, [1, 2, 3], EntityRole.TEMP_WARM, "sensor.made_up_zone_warm"
    )
    box = _box(seeded_session, rack, 2, 3)
    seeded_session.add(
        EntityBinding(
            scope=EntityScope.ENCLOSURE,
            enclosure_id=box.id,
            role=EntityRole.TEMP_WARM,
            entity_id="sensor.made_up_single_box_warm",
        )
    )
    seeded_session.flush()

    overridden = resolve_for_enclosure(seeded_session, box)
    neighbour = resolve_for_enclosure(seeded_session, _box(seeded_session, rack, 2, 2))

    assert overridden[EntityRole.TEMP_WARM].entity_id == "sensor.made_up_single_box_warm"
    assert neighbour[EntityRole.TEMP_WARM].entity_id == "sensor.made_up_zone_warm"


def test_a_standalone_terrarium_inherits_only_its_room(seeded_session: Session) -> None:
    room = Room(name="obývák")
    seeded_session.add(room)
    seeded_session.flush()
    terrarium = Enclosure(name="T9", kind=EnclosureKind.TERRARIUM, room_id=room.id)
    seeded_session.add(terrarium)
    seeded_session.flush()
    seeded_session.add_all(
        [
            EntityBinding(
                scope=EntityScope.ROOM,
                room_id=room.id,
                role=EntityRole.TEMP_AMBIENT,
                entity_id="sensor.made_up_living_room",
            ),
            EntityBinding(
                scope=EntityScope.ENCLOSURE,
                enclosure_id=terrarium.id,
                role=EntityRole.UVB,
                entity_id="light.made_up_terrarium_uvb",
            ),
        ]
    )
    seeded_session.flush()

    chain = chain_of(seeded_session, terrarium)
    resolved = resolve_for_enclosure(seeded_session, terrarium)

    assert chain.rack is None
    assert chain.cabinet is None
    assert chain.room_id == room.id
    assert resolved[EntityRole.UVB].scope is EntityScope.ENCLOSURE
    assert resolved[EntityRole.TEMP_AMBIENT].scope is EntityScope.ROOM
