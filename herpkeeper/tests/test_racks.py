"""Racks: labelling, positions, resizing and where a sensor applies.

Every entity id here is made up. Nothing in this file may reference a real
Home Assistant entity, because the repository is public.
"""

from __future__ import annotations

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.enums import AxisLabelling, EnclosureKind, EntityRole, EntityScope
from app.models import Animal, Enclosure, EntityBinding, Rack, Species
from app.racks import (
    axis_labels,
    create_rack,
    delete_rack,
    letter_label,
    occupied_beyond,
    position_code,
    positions,
    rack_view,
    relabel_positions,
    resize_rack,
    resolve_entities,
    validate_axis_count,
    validate_axis_labels,
    validate_position_template,
)


def _rack(**overrides: object) -> Rack:
    values: dict[str, object] = {
        "name": "R1",
        "label": "Odchov",
        "shelf_count": 3,
        "column_count": 2,
        "shelf_labelling": AxisLabelling.NUMBER,
        "column_labelling": AxisLabelling.LETTER,
        "position_template": "{rack}-{shelf}{column}",
    }
    values.update(overrides)
    return Rack(**values)  # type: ignore[arg-type]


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


def test_a_position_is_built_from_the_racks_own_pattern() -> None:
    rack = _rack()

    assert position_code(rack, 1, 1) == "R1-1A"
    assert position_code(rack, 3, 2) == "R1-3B"


def test_a_pattern_may_name_the_parts_in_any_order() -> None:
    rack = _rack(position_template="{column}{shelf} ({rack})")

    assert position_code(rack, 2, 1) == "A2 (R1)"


def test_named_positions_are_used_verbatim() -> None:
    rack = _rack(
        shelf_labelling=AxisLabelling.CUSTOM,
        shelf_labels=["horní", "střední", "spodní"],
        position_template="{rack} {shelf} {column}",
    )

    assert position_code(rack, 2, 1) == "R1 střední A"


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


def test_creating_a_rack_creates_every_box(seeded_session: Session) -> None:
    rack = create_rack(seeded_session, _rack())

    names = sorted(
        seeded_session.scalars(select(Enclosure.name).where(Enclosure.rack_id == rack.id))
    )

    assert len(positions(rack)) == 6
    assert names == ["R1-1A", "R1-1B", "R1-2A", "R1-2B", "R1-3A", "R1-3B"]
    kinds = set(seeded_session.scalars(select(Enclosure.kind).where(Enclosure.rack_id == rack.id)))
    assert kinds == {EnclosureKind.RACK_BOX}


def test_the_view_counts_what_is_free(seeded_session: Session) -> None:
    rack = create_rack(seeded_session, _rack())
    first = seeded_session.scalar(
        select(Enclosure).where(Enclosure.rack_id == rack.id, Enclosure.name == "R1-1A")
    )
    assert first is not None
    _place_animal(seeded_session, first, "PR-9001")

    view = rack_view(seeded_session, rack)

    assert view.total == 6
    assert view.occupied == 1
    assert view.free == 5
    assert len(view.shelves) == 3
    assert len(view.shelves[0]) == 2
    assert view.shelves[0][0].occupied
    assert view.shelves[0][0].animal is not None
    assert view.shelves[0][0].animal.uid == "PR-9001"
    assert not view.shelves[0][1].occupied
    assert view.column_labels == ["A", "B"]


def test_growing_a_rack_keeps_the_boxes_it_had(seeded_session: Session) -> None:
    rack = create_rack(seeded_session, _rack())

    resize_rack(seeded_session, rack, shelf_count=4, column_count=3)

    count = seeded_session.scalar(
        select(func.count(Enclosure.id)).where(Enclosure.rack_id == rack.id)
    )
    assert count == 12
    assert seeded_session.scalar(
        select(Enclosure).where(Enclosure.rack_id == rack.id, Enclosure.name == "R1-4C")
    )


def test_shrinking_a_rack_drops_only_the_empty_boxes(seeded_session: Session) -> None:
    rack = create_rack(seeded_session, _rack())

    resize_rack(seeded_session, rack, shelf_count=2, column_count=2)

    names = sorted(
        seeded_session.scalars(select(Enclosure.name).where(Enclosure.rack_id == rack.id))
    )
    assert names == ["R1-1A", "R1-1B", "R1-2A", "R1-2B"]


def test_an_occupied_box_blocks_shrinking(seeded_session: Session) -> None:
    rack = create_rack(seeded_session, _rack())
    last = seeded_session.scalar(
        select(Enclosure).where(Enclosure.rack_id == rack.id, Enclosure.name == "R1-3B")
    )
    assert last is not None
    _place_animal(seeded_session, last, "PR-9002")

    assert occupied_beyond(seeded_session, rack, shelf_count=2, column_count=2) == ["R1-3B"]
    assert occupied_beyond(seeded_session, rack, shelf_count=3, column_count=2) == []


def test_renaming_a_rack_renames_its_boxes(seeded_session: Session) -> None:
    rack = create_rack(seeded_session, _rack())
    rack.name = "R9"

    relabel_positions(seeded_session, rack)

    names = sorted(
        seeded_session.scalars(select(Enclosure.name).where(Enclosure.rack_id == rack.id))
    )
    assert names[0] == "R9-1A"


def test_two_boxes_cannot_share_one_position(seeded_session: Session) -> None:
    rack = create_rack(seeded_session, _rack())
    seeded_session.add(
        Enclosure(name="duplicate", kind=EnclosureKind.RACK_BOX, rack_id=rack.id, shelf=1, column=1)
    )

    with pytest.raises(IntegrityError):
        seeded_session.flush()


def test_removing_a_rack_removes_its_boxes_and_bindings(seeded_session: Session) -> None:
    rack = create_rack(seeded_session, _rack())
    box = seeded_session.scalar(
        select(Enclosure).where(Enclosure.rack_id == rack.id, Enclosure.name == "R1-1A")
    )
    assert box is not None
    seeded_session.add(
        EntityBinding(
            scope=EntityScope.ENCLOSURE,
            enclosure_id=box.id,
            role=EntityRole.HUMIDITY,
            entity_id="sensor.made_up_box_humidity",
        )
    )
    seeded_session.add(
        EntityBinding(
            scope=EntityScope.RACK,
            rack_id=rack.id,
            role=EntityRole.THERMOSTAT,
            entity_id="climate.made_up_rack",
        )
    )
    seeded_session.flush()

    delete_rack(seeded_session, rack)

    assert seeded_session.scalar(select(func.count(Enclosure.id))) == 0
    assert seeded_session.scalar(select(func.count(EntityBinding.id))) == 0
    assert seeded_session.scalar(select(func.count(Rack.id))) == 0


def test_the_most_specific_sensor_wins(seeded_session: Session) -> None:
    rack = create_rack(seeded_session, _rack())
    box = seeded_session.scalar(
        select(Enclosure).where(Enclosure.rack_id == rack.id, Enclosure.name == "R1-2A")
    )
    assert box is not None
    seeded_session.add_all(
        [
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
            EntityBinding(
                scope=EntityScope.RACK,
                rack_id=rack.id,
                role=EntityRole.HUMIDITY,
                entity_id="sensor.made_up_rack_humidity",
            ),
        ]
    )
    seeded_session.flush()

    resolved = resolve_entities(seeded_session, box)

    assert resolved[EntityRole.TEMP_WARM].entity_id == "sensor.made_up_box_warm"
    assert resolved[EntityRole.TEMP_WARM].scope is EntityScope.ENCLOSURE
    assert resolved[EntityRole.HUMIDITY].entity_id == "sensor.made_up_rack_humidity"
    assert resolved[EntityRole.HUMIDITY].scope is EntityScope.RACK


def test_a_shelf_sensor_covers_the_boxes_on_that_shelf_only(seeded_session: Session) -> None:
    rack = create_rack(seeded_session, _rack())
    boxes = {
        enclosure.name: enclosure
        for enclosure in seeded_session.scalars(
            select(Enclosure).where(Enclosure.rack_id == rack.id)
        )
    }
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

    on_shelf = resolve_entities(seeded_session, boxes["R1-1B"])
    elsewhere = resolve_entities(seeded_session, boxes["R1-2B"])

    assert on_shelf[EntityRole.TEMP_COOL].entity_id == "sensor.made_up_shelf_one_cool"
    assert EntityRole.TEMP_COOL not in elsewhere


def test_a_terrarium_has_no_rack_and_still_takes_sensors(seeded_session: Session) -> None:
    terrarium = Enclosure(name="T1", kind=EnclosureKind.TERRARIUM)
    seeded_session.add(terrarium)
    seeded_session.flush()
    seeded_session.add(
        EntityBinding(
            scope=EntityScope.ENCLOSURE,
            enclosure_id=terrarium.id,
            role=EntityRole.UVB,
            entity_id="light.made_up_terrarium_uvb",
        )
    )
    seeded_session.flush()

    resolved = resolve_entities(seeded_session, terrarium)

    assert terrarium.rack_id is None
    assert resolved[EntityRole.UVB].entity_id == "light.made_up_terrarium_uvb"
