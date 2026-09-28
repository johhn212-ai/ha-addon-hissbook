"""Changing a rack, and refusing every change that would lose an occupied box.

The geometry itself is tested in test_racks.py. What is tested here is the one
promise this layer makes: a rack never silently loses a box with an animal in
it, whichever way the change is made.
"""

from __future__ import annotations

from http import HTTPStatus
from typing import Any

import httpx2
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import rack_forms, racks
from app.db import session_scope
from app.ingress import CSRF_COOKIE
from app.models import Animal, BoxModel, Enclosure, Rack, RackColumn, Species
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


def _form(**values: Any) -> dict[str, Any]:  # noqa: ANN401
    base = {
        "name": "R1",
        "shelf_count": "3",
        "shelf_pitch_mm": "120",
        "shelf_thickness_mm": "18",
        "divider_mm": "0",
        "position_template": "{rack}-{shelf}{column}",
    }
    base.update({key: str(value) for key, value in values.items()})
    return base


def _rack(session: Session, shelves: int = 3, columns: int = 2) -> Rack:
    rack = Rack(name="R1", shelf_count=shelves, shelf_pitch_mm=120, shelf_thickness_mm=18)
    made = racks.create_rack(
        session,
        rack,
        [
            RackColumn(index=index, width_mm=250, box_width_mm=234, box_depth_mm=550)
            for index in range(1, columns + 1)
        ],
    )
    session.flush()
    return made


def _occupy(session: Session, name: str) -> Animal:
    place = session.scalar(select(Enclosure).where(Enclosure.name == name))
    species = session.scalar(select(Species).order_by(Species.id))
    assert place is not None
    assert species is not None
    animal = Animal(uid="PR-0001", species_id=species.id, enclosure_id=place.id)
    session.add(animal)
    session.flush()
    return animal


def _names(session: Session, rack: Rack) -> list[str]:
    return sorted(session.scalars(select(Enclosure.name).where(Enclosure.rack_id == rack.id)))


def test_a_rack_grows_and_the_new_boxes_appear(seeded_session: Session) -> None:
    rack = _rack(seeded_session, shelves=2, columns=2)
    assert len(_names(seeded_session, rack)) == 4

    rack_forms.save_rack(seeded_session, rack, rack_forms.parse_rack(_form(shelf_count=4)))

    assert rack.shelf_count == 4
    assert len(_names(seeded_session, rack)) == 8


def test_a_rack_shrinks_and_the_empty_boxes_go(seeded_session: Session) -> None:
    rack = _rack(seeded_session, shelves=4, columns=2)

    rack_forms.save_rack(seeded_session, rack, rack_forms.parse_rack(_form(shelf_count=2)))

    assert len(_names(seeded_session, rack)) == 4


def test_a_rack_will_not_shrink_past_an_animal(seeded_session: Session) -> None:
    """The one promise this layer makes."""
    rack = _rack(seeded_session, shelves=4, columns=2)
    top = sorted(_names(seeded_session, rack))[-1]
    _occupy(seeded_session, top)

    with pytest.raises(rack_forms.RackFormError) as raised:
        rack_forms.save_rack(seeded_session, rack, rack_forms.parse_rack(_form(shelf_count=1)))

    assert raised.value.reason == rack_forms.REASON_OCCUPIED
    assert top in raised.value.names
    assert rack.shelf_count == 4


def test_renaming_a_rack_renames_its_boxes(seeded_session: Session) -> None:
    """The boxes are named from the pattern, so the labels have to be reprinted."""
    rack = _rack(seeded_session, shelves=2, columns=2)
    assert all(name.startswith("R1-") for name in _names(seeded_session, rack))

    rack_forms.save_rack(seeded_session, rack, rack_forms.parse_rack(_form(name="R2")))

    assert all(name.startswith("R2-") for name in _names(seeded_session, rack))


def test_a_rename_that_would_collide_with_another_place_is_refused(
    seeded_session: Session,
) -> None:
    rack = _rack(seeded_session, shelves=1, columns=1)
    from app.enums import EnclosureKind

    seeded_session.add(Enclosure(name="R2-1A", kind=EnclosureKind.TERRARIUM))
    seeded_session.flush()

    with pytest.raises(rack_forms.RackFormError) as raised:
        rack_forms.save_rack(seeded_session, rack, rack_forms.parse_rack(_form(name="R2")))

    assert raised.value.reason == rack_forms.REASON_TAKEN
    assert "R2-1A" in raised.value.names


def test_a_rack_name_another_rack_already_has_is_refused(seeded_session: Session) -> None:
    _rack(seeded_session, shelves=1, columns=1)
    second = racks.create_rack(
        seeded_session,
        Rack(name="R9", shelf_count=1, shelf_pitch_mm=120, shelf_thickness_mm=18),
        [RackColumn(index=1, width_mm=250)],
    )

    with pytest.raises(rack_forms.RackFormError) as raised:
        rack_forms.save_rack(
            seeded_session, second, rack_forms.parse_rack(_form(name="R1", shelf_count=1))
        )

    assert raised.value.reason == rack_forms.REASON_TAKEN


def test_a_shelf_as_thick_as_the_pitch_leaves_no_box(seeded_session: Session) -> None:
    with pytest.raises(rack_forms.RackFormError) as raised:
        rack_forms.parse_rack(_form(shelf_pitch_mm=100, shelf_thickness_mm=100))

    assert raised.value.reason == rack_forms.REASON_THICKNESS


def test_an_empty_position_pattern_falls_back_to_the_usual_one() -> None:
    """Leaving the field blank means the ordinary pattern, not no pattern."""
    assert rack_forms.parse_rack(_form(position_template="")).position_template == (
        "{rack}-{shelf}{column}"
    )


@pytest.mark.parametrize(
    "template", ["{rack}-{level}", "{rack}-{shelf}{column}}", "no placeholders"]
)
def test_a_position_pattern_that_cannot_be_used_is_refused(template: str) -> None:
    with pytest.raises(rack_forms.RackFormError) as raised:
        rack_forms.parse_rack(_form(position_template=template))

    assert raised.value.reason == rack_forms.REASON_TEMPLATE


def test_a_column_added_brings_a_box_on_every_shelf(seeded_session: Session) -> None:
    rack = _rack(seeded_session, shelves=3, columns=1)

    rack_forms.add_column(
        seeded_session,
        rack,
        rack_forms.parse_column(seeded_session, {"width_mm": "300"}),
    )

    assert len(_names(seeded_session, rack)) == 6


def test_a_column_takes_a_catalogue_tub_whole(seeded_session: Session) -> None:
    rack = _rack(seeded_session, shelves=1, columns=1)
    model = BoxModel(code="LP10", name="Tub 10 l", width_mm=234, depth_mm=550, height_mm=88)
    seeded_session.add(model)
    seeded_session.flush()

    column = rack_forms.parse_column(
        seeded_session, {"width_mm": "250", "box_model_id": str(model.id)}
    )
    rack_forms.add_column(seeded_session, rack, column)

    assert column.box_width_mm == 234
    assert column.box_depth_mm == 550
    assert column.box_model == "Tub 10 l"


def test_a_tub_typed_in_needs_all_three_measurements(seeded_session: Session) -> None:
    with pytest.raises(rack_forms.RackFormError) as raised:
        rack_forms.parse_column(
            seeded_session, {"width_mm": "250", "box_width_mm": "234", "box_depth_mm": "550"}
        )

    assert raised.value.reason == rack_forms.REASON_BOX


def test_a_column_with_no_tub_at_all_is_allowed(seeded_session: Session) -> None:
    """A rack being described before the tubs are bought is a normal case."""
    column = rack_forms.parse_column(seeded_session, {"width_mm": "250"})

    assert column.box_width_mm is None


def test_a_column_will_not_go_while_an_animal_is_in_it(seeded_session: Session) -> None:
    rack = _rack(seeded_session, shelves=2, columns=2)
    occupied = sorted(_names(seeded_session, rack))[-1]
    _occupy(seeded_session, occupied)
    index = session_column_of(seeded_session, occupied)

    with pytest.raises(rack_forms.RackFormError) as raised:
        rack_forms.remove_column(seeded_session, rack, index)

    assert raised.value.reason == rack_forms.REASON_OCCUPIED
    assert occupied in raised.value.names
    assert len(_names(seeded_session, rack)) == 4


def session_column_of(session: Session, name: str) -> int:
    place = session.scalar(select(Enclosure).where(Enclosure.name == name))
    assert place is not None
    assert place.column is not None
    return place.column


def test_the_last_column_of_a_rack_cannot_be_removed(seeded_session: Session) -> None:
    rack = _rack(seeded_session, shelves=2, columns=1)

    with pytest.raises(rack_forms.RackFormError) as raised:
        rack_forms.remove_column(seeded_session, rack, 1)

    assert raised.value.reason == rack_forms.REASON_LAST_COLUMN


def _token(client: httpx2.Client, rack_id: int) -> str:
    client.get(f"/housing/racks/{rack_id}/edit")
    return client.cookies[CSRF_COOKIE]


def _built(shelves: int = 3, columns: int = 2) -> int:
    with session_scope() as session:
        return _rack(session, shelves, columns).id


def test_the_rack_screen_offers_a_way_to_change_it(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        rack_id = _built()

        page = client.get(f"/housing/racks/{rack_id}")

    assert f"/housing/racks/{rack_id}/edit" in page.text


def test_a_change_made_on_the_screen_rebuilds_the_grid(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        rack_id = _built(shelves=2, columns=2)

        response = client.post(
            f"/housing/racks/{rack_id}/edit",
            data={"csrf_token": _token(client, rack_id), **_form(shelf_count=4)},
            follow_redirects=False,
        )

        with session_scope() as session:
            boxes = list(session.scalars(select(Enclosure).where(Enclosure.rack_id == rack_id)))

    assert response.status_code == HTTPStatus.SEE_OTHER
    assert len(boxes) == 8


def test_the_screen_names_the_boxes_that_stand_in_the_way(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        rack_id = _built(shelves=4, columns=2)
        with session_scope() as session:
            rack = session.get(Rack, rack_id)
            assert rack is not None
            top = sorted(
                session.scalars(select(Enclosure.name).where(Enclosure.rack_id == rack_id))
            )[-1]
            _occupy(session, top)

        response = client.post(
            f"/housing/racks/{rack_id}/edit",
            data={"csrf_token": _token(client, rack_id), **_form(shelf_count=1)},
            follow_redirects=False,
        )

        with session_scope() as session:
            kept = session.get(Rack, rack_id)
            assert kept is not None
            assert kept.shelf_count == 4

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "still hold an animal" in response.text
    assert top in response.text


def test_a_column_added_on_the_screen_shows_in_the_grid(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        rack_id = _built(shelves=2, columns=1)

        response = client.post(
            f"/housing/racks/{rack_id}/columns",
            data={"csrf_token": _token(client, rack_id), "width_mm": "300"},
            follow_redirects=False,
        )
        grid = client.get(f"/housing/racks/{rack_id}")

    assert response.status_code == HTTPStatus.SEE_OTHER
    assert "2 columns" in grid.text


def test_changing_a_rack_without_a_token_is_refused(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        rack_id = _built()
        client.get(f"/housing/racks/{rack_id}/edit")

        response = client.post(
            f"/housing/racks/{rack_id}/edit", data=_form(name="R9"), follow_redirects=False
        )

        with session_scope() as session:
            rack = session.get(Rack, rack_id)
            assert rack is not None
            assert rack.name == "R1"

    assert response.status_code == HTTPStatus.FORBIDDEN


def test_the_edit_screen_of_a_rack_that_does_not_exist_is_a_not_found(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        _built()

        response = client.get("/housing/racks/4321/edit")

    assert response.status_code == HTTPStatus.NOT_FOUND
