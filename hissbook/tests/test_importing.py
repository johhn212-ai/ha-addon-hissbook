"""Building housing from a written description.

The document in _document is the shape a keeper writes: a room, the tubs they
buy, two racks whose columns differ, a cabinet of mixed compartments, the
circuits that feed it, what each place should read and what wears out in it.
"""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.enums import CompartmentKind, EntityRole
from app.housing import elevation
from app.importing import (
    HousingDocumentError,
    apply_housing,
    apply_housing_file,
)
from app.models import (
    BoxModel,
    Cabinet,
    Circuit,
    ClimateTarget,
    Compartment,
    Enclosure,
    MaintenanceItem,
    Rack,
    RackColumn,
    Room,
)
from app.racks import load_columns, rack_view


def _document() -> dict[str, Any]:
    return {
        "version": 1,
        "rooms": [{"name": "chovná místnost"}],
        "box_models": [
            {
                "code": "TUB-A",
                "vendor": "Vymyšlený výrobce",
                "name": "Tub A",
                "width_mm": 234,
                "depth_mm": 550,
                "height_mm": 88,
            },
            {
                "code": "TUB-B",
                "name": "Tub B",
                "width_mm": 125,
                "depth_mm": 462,
                "height_mm": 87,
            },
        ],
        "racks": [
            {
                "name": "RA",
                "label": "Chovný rack",
                "room": "chovná místnost",
                "shelf_count": 9,
                "shelf_pitch_mm": 94,
                "shelf_thickness_mm": 4,
                "divider_mm": 18,
                "columns": [
                    {"width_mm": 244, "box_model": "TUB-A", "repeat": 3},
                    {"width_mm": 178, "box_model": "TUB-B"},
                ],
            }
        ],
        "cabinets": [
            {
                "name": "SA",
                "label": "Skříň A",
                "room": "chovná místnost",
                "width_mm": 1000,
                "height_mm": 2600,
                "panel_mm": 18,
                "plinth_mm": 0,
                "levels": [
                    {
                        "level": 1,
                        "y_mm": 0,
                        "height_mm": 600,
                        "sections": [
                            {"kind": "drawers", "label": "šuplíky", "width_mm": 646},
                            {"kind": "empty", "label": "PC", "width_mm": 300},
                        ],
                    },
                    {
                        "level": 2,
                        "y_mm": 1116,
                        "height_mm": 860,
                        "sections": [
                            {"kind": "rack", "label": "rack", "width_mm": 964, "rack": "RA"}
                        ],
                    },
                    {
                        "level": 3,
                        "y_mm": 1994,
                        "height_mm": 570,
                        "sections": [
                            {
                                "kind": "terrarium",
                                "label": "TA",
                                "width_mm": 964,
                                "floor_width_mm": 964,
                                "floor_depth_mm": 582,
                            }
                        ],
                    },
                ],
            }
        ],
        "circuits": [
            {
                "name": "SA-RACK-LOW",
                "label": "rack, zóna dolní",
                "kind": "heating",
                "rack": "RA",
                "breaker": "RA1",
                "bimetal_c": 60,
            },
            {
                "name": "SA-TA",
                "label": "TA dno",
                "kind": "heating",
                "cabinet": "SA",
                "rated_w": 40,
            },
        ],
        "climate_targets": [
            {
                "enclosure": "TA",
                "role": "temp_warm",
                "day_min": 31,
                "day_max": 32.5,
            },
            {
                "enclosure": "TA",
                "role": "humidity",
                "day_min": 55,
                "day_max": 65,
            },
        ],
        "maintenance": [
            {
                "enclosure": "TA",
                "kind": "substrate",
                "label": "buková drť",
                "interval_days": 42,
            }
        ],
    }


def test_a_document_builds_the_whole_housing(seeded_session: Session) -> None:
    report = apply_housing(seeded_session, _document())

    assert report.rooms == 1
    assert report.box_models == 2
    assert report.racks == 1
    assert report.cabinets == 1
    assert report.compartments == 4
    assert report.circuits == 2
    assert report.climate_targets == 2
    assert report.maintenance_items == 1
    assert report.skipped == []


def test_a_repeated_column_becomes_that_many_columns(seeded_session: Session) -> None:
    apply_housing(seeded_session, _document())
    rack = seeded_session.scalar(select(Rack).where(Rack.name == "RA"))
    assert rack is not None

    columns = load_columns(seeded_session, rack)

    assert [column.index for column in columns] == [1, 2, 3, 4]
    assert [column.width_mm for column in columns] == [244, 244, 244, 178]
    assert [column.box_model for column in columns] == ["TUB-A", "TUB-A", "TUB-A", "TUB-B"]
    assert all(column.box_model_id is not None for column in columns)


def test_the_boxes_are_created_and_measured(seeded_session: Session) -> None:
    apply_housing(seeded_session, _document())
    rack = seeded_session.scalar(select(Rack).where(Rack.name == "RA"))
    assert rack is not None

    view = rack_view(seeded_session, rack)

    assert view.total == 36
    assert view.width_mm == 964
    assert view.height_mm == 846
    assert view.shelves[0][0].code == "RA-1A"
    assert view.shelves[8][3].code == "RA-9D"


def test_the_sections_are_placed_left_to_right(seeded_session: Session) -> None:
    apply_housing(seeded_session, _document())
    cabinet = seeded_session.scalar(select(Cabinet).where(Cabinet.name == "SA"))
    assert cabinet is not None

    view = elevation(seeded_session, cabinet)
    level_one = [rect for rect in view.compartments if rect.compartment.level == 1]

    assert [rect.x_mm for rect in level_one] == [18, 682]
    assert [rect.width_mm for rect in level_one] == [646, 300]
    assert view.places == 37


def test_the_terrarium_keeps_its_floor(seeded_session: Session) -> None:
    apply_housing(seeded_session, _document())

    terrarium = seeded_session.scalar(select(Enclosure).where(Enclosure.name == "TA"))

    assert terrarium is not None
    assert terrarium.floor_width_mm == 964
    assert terrarium.floor_depth_mm == 582


def test_a_target_is_stored_in_whole_tenths(seeded_session: Session) -> None:
    apply_housing(seeded_session, _document())
    terrarium = seeded_session.scalar(select(Enclosure).where(Enclosure.name == "TA"))
    assert terrarium is not None

    target = seeded_session.scalar(
        select(ClimateTarget).where(
            ClimateTarget.enclosure_id == terrarium.id,
            ClimateTarget.role == EntityRole.TEMP_WARM,
        )
    )

    assert target is not None
    assert target.day_min_tenths == 310
    assert target.day_max_tenths == 325


def test_a_circuit_records_what_protects_it(seeded_session: Session) -> None:
    apply_housing(seeded_session, _document())

    circuit = seeded_session.scalar(select(Circuit).where(Circuit.name == "SA-RACK-LOW"))

    assert circuit is not None
    assert circuit.breaker == "RA1"
    assert circuit.bimetal_tenths_c == 600
    assert circuit.rack_id is not None


def test_applying_the_same_document_twice_changes_nothing(seeded_session: Session) -> None:
    apply_housing(seeded_session, _document())
    before = {
        table: seeded_session.scalar(select(func.count(table.id)))
        for table in (
            Room,
            BoxModel,
            Rack,
            RackColumn,
            Cabinet,
            Compartment,
            Enclosure,
            Circuit,
            ClimateTarget,
            MaintenanceItem,
        )
    }

    second = apply_housing(seeded_session, _document())
    after = {table: seeded_session.scalar(select(func.count(table.id))) for table in before}

    assert after == before
    assert second.racks == 0
    assert second.cabinets == 0
    assert second.skipped != []


def test_an_unsupported_version_is_refused(seeded_session: Session) -> None:
    with pytest.raises(HousingDocumentError):
        apply_housing(seeded_session, {"version": 99})


def test_a_missing_figure_says_which_one(seeded_session: Session) -> None:
    document = _document()
    del document["cabinets"][0]["width_mm"]

    with pytest.raises(HousingDocumentError, match="width_mm"):
        apply_housing(seeded_session, document)


def test_an_unknown_kind_lists_what_is_allowed(seeded_session: Session) -> None:
    document = _document()
    document["cabinets"][0]["levels"][0]["sections"][0]["kind"] = "kitchen"

    with pytest.raises(HousingDocumentError, match="terrarium"):
        apply_housing(seeded_session, document)


def test_every_compartment_of_a_built_cabinet_is_valid(seeded_session: Session) -> None:
    from app.housing import validate_compartment

    apply_housing(seeded_session, _document())
    cabinet = seeded_session.scalar(select(Cabinet).where(Cabinet.name == "SA"))
    assert cabinet is not None

    for rect in elevation(seeded_session, cabinet).compartments:
        assert validate_compartment(seeded_session, cabinet, rect.compartment) == []
        assert rect.compartment.kind in set(CompartmentKind)


def test_a_document_can_come_from_a_file(seeded_session: Session, tmp_path: object) -> None:
    from pathlib import Path

    import yaml

    assert isinstance(tmp_path, Path)
    path = tmp_path / "housing.yaml"
    path.write_text(yaml.safe_dump(_document(), allow_unicode=True), encoding="utf-8")

    report = apply_housing_file(seeded_session, path)

    assert report.cabinets == 1
    assert report.racks == 1
