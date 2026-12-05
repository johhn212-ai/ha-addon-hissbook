"""Changing a cabinet, and refusing a change the drawing could not show."""

from __future__ import annotations

from http import HTTPStatus
from typing import Any

import httpx2
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import cabinet_forms, racks
from app.db import session_scope
from app.enums import CompartmentKind, EnclosureKind
from app.ingress import CSRF_COOKIE
from app.models import Animal, Cabinet, Compartment, Enclosure, Rack, RackColumn, Species
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


def _form(**values: Any) -> dict[str, str]:  # noqa: ANN401
    base = {
        "name": "SA",
        "width_mm": "1000",
        "height_mm": "2000",
        "panel_mm": "18",
        "plinth_mm": "60",
    }
    base.update({key: str(value) for key, value in values.items()})
    return base


def _cabinet(session: Session, name: str = "SA") -> Cabinet:
    cabinet = Cabinet(name=name, width_mm=1000, height_mm=2000, panel_mm=18, plinth_mm=60)
    session.add(cabinet)
    session.flush()
    return cabinet


def _compartment(session: Session, cabinet: Cabinet, **values: Any) -> Compartment:  # noqa: ANN401
    fields = {
        "kind": CompartmentKind.TERRARIUM.value,
        "label": "Terarium",
        "level": "1",
        "column": "1",
        "x_mm": "0",
        "y_mm": "0",
        "width_mm": "900",
        "height_mm": "600",
    }
    fields.update({key: str(value) for key, value in values.items()})
    compartment = cabinet_forms.parse_compartment(session, cabinet, fields)
    return cabinet_forms.add(session, cabinet, compartment)


def test_a_cabinet_is_remeasured(seeded_session: Session) -> None:
    cabinet = _cabinet(seeded_session)

    cabinet_forms.save_cabinet(
        seeded_session, cabinet, cabinet_forms.parse_cabinet(_form(width_mm=1200))
    )

    assert cabinet.width_mm == 1200


def test_panels_thicker_than_the_cabinet_leave_no_inside(seeded_session: Session) -> None:
    with pytest.raises(cabinet_forms.CabinetFormError) as raised:
        cabinet_forms.parse_cabinet(_form(width_mm=100, panel_mm=60))

    assert raised.value.reason == cabinet_forms.REASON_PANEL


def test_a_cabinet_will_not_shrink_past_its_own_compartments(
    seeded_session: Session,
) -> None:
    """A compartment hanging over the side is a drawing of nothing."""
    cabinet = _cabinet(seeded_session)
    _compartment(seeded_session, cabinet, label="Velke terarium", width_mm=900)

    with pytest.raises(cabinet_forms.CabinetFormError) as raised:
        cabinet_forms.save_cabinet(
            seeded_session, cabinet, cabinet_forms.parse_cabinet(_form(width_mm=600))
        )

    assert raised.value.reason == cabinet_forms.REASON_OUTSIDE
    assert "Velke terarium" in raised.value.names
    assert cabinet.width_mm == 1000


def test_a_name_another_cabinet_already_has_is_refused(seeded_session: Session) -> None:
    _cabinet(seeded_session, "SA")
    second = _cabinet(seeded_session, "SB")

    with pytest.raises(cabinet_forms.CabinetFormError) as raised:
        cabinet_forms.save_cabinet(seeded_session, second, cabinet_forms.parse_cabinet(_form()))

    assert raised.value.reason == cabinet_forms.REASON_TAKEN


def test_a_terrarium_compartment_gets_an_enclosure_of_its_own(
    seeded_session: Session,
) -> None:
    cabinet = _cabinet(seeded_session)

    compartment = _compartment(seeded_session, cabinet, label="TA")

    assert compartment.enclosure_id is not None
    place = seeded_session.get(Enclosure, compartment.enclosure_id)
    assert place is not None
    assert place.name == "TA"
    assert place.kind is EnclosureKind.TERRARIUM


def test_a_compartment_that_would_hang_outside_is_refused(seeded_session: Session) -> None:
    cabinet = _cabinet(seeded_session)

    with pytest.raises(cabinet_forms.CabinetFormError) as raised:
        _compartment(seeded_session, cabinet, width_mm=2000)

    assert raised.value.reason == cabinet_forms.REASON_GEOMETRY
    assert raised.value.names


def test_two_compartments_in_the_same_space_are_refused(seeded_session: Session) -> None:
    cabinet = _cabinet(seeded_session)
    _compartment(seeded_session, cabinet, label="First", y_mm=0, height_mm=600)

    with pytest.raises(cabinet_forms.CabinetFormError) as raised:
        _compartment(seeded_session, cabinet, label="Second", level=2, y_mm=300, height_mm=600)

    assert raised.value.reason == cabinet_forms.REASON_GEOMETRY


def test_two_compartments_on_the_same_level_and_column_are_refused(
    seeded_session: Session,
) -> None:
    cabinet = _cabinet(seeded_session)
    _compartment(seeded_session, cabinet, label="First", y_mm=0, height_mm=400)

    with pytest.raises(cabinet_forms.CabinetFormError) as raised:
        _compartment(seeded_session, cabinet, label="Second", y_mm=800, height_mm=400)

    assert raised.value.reason == cabinet_forms.REASON_PLACE


def test_a_rack_compartment_wants_a_rack_that_is_free(seeded_session: Session) -> None:
    cabinet = _cabinet(seeded_session)
    rack = racks.create_rack(
        seeded_session,
        Rack(name="R1", shelf_count=2, shelf_pitch_mm=120, shelf_thickness_mm=18),
        [RackColumn(index=1, width_mm=250)],
    )

    first = _compartment(
        seeded_session,
        cabinet,
        kind=CompartmentKind.RACK.value,
        label="Rack",
        rack_id=rack.id,
        y_mm=800,
        height_mm=600,
    )

    assert first.rack_id == rack.id

    with pytest.raises(cabinet_forms.CabinetFormError) as raised:
        _compartment(
            seeded_session,
            cabinet,
            kind=CompartmentKind.RACK.value,
            label="Again",
            rack_id=rack.id,
            level=2,
            y_mm=0,
            height_mm=600,
        )

    assert raised.value.reason == cabinet_forms.REASON_TARGET


def test_a_rack_compartment_with_no_rack_named_is_refused(seeded_session: Session) -> None:
    cabinet = _cabinet(seeded_session)

    with pytest.raises(cabinet_forms.CabinetFormError) as raised:
        _compartment(seeded_session, cabinet, kind=CompartmentKind.RACK.value, rack_id="")

    assert raised.value.reason == cabinet_forms.REASON_TARGET


def test_removing_a_compartment_takes_the_enclosure_it_owns(
    seeded_session: Session,
) -> None:
    cabinet = _cabinet(seeded_session)
    compartment = _compartment(seeded_session, cabinet, label="TA")
    place_id = compartment.enclosure_id

    cabinet_forms.remove(seeded_session, compartment)

    assert seeded_session.get(Enclosure, place_id) is None
    assert seeded_session.scalar(select(Compartment)) is None


def test_a_compartment_will_not_go_while_an_animal_lives_in_it(
    seeded_session: Session,
) -> None:
    cabinet = _cabinet(seeded_session)
    compartment = _compartment(seeded_session, cabinet, label="TA")
    species = seeded_session.scalar(select(Species).order_by(Species.id))
    assert species is not None
    seeded_session.add(
        Animal(
            uid="PR-0001",
            name="Bystrouška",
            species_id=species.id,
            enclosure_id=compartment.enclosure_id,
        )
    )
    seeded_session.flush()

    with pytest.raises(cabinet_forms.CabinetFormError) as raised:
        cabinet_forms.remove(seeded_session, compartment)

    assert raised.value.reason == cabinet_forms.REASON_OCCUPIED
    assert "Bystrouška" in raised.value.names


def test_removing_a_rack_compartment_keeps_the_rack(seeded_session: Session) -> None:
    """The rack still exists; it is simply not in a cabinet. Deleting a rack is
    its own button on the rack's own screen."""
    cabinet = _cabinet(seeded_session)
    rack = racks.create_rack(
        seeded_session,
        Rack(name="R1", shelf_count=2, shelf_pitch_mm=120, shelf_thickness_mm=18),
        [RackColumn(index=1, width_mm=250)],
    )
    compartment = _compartment(
        seeded_session,
        cabinet,
        kind=CompartmentKind.RACK.value,
        rack_id=rack.id,
        y_mm=800,
        height_mm=600,
    )

    cabinet_forms.remove(seeded_session, compartment)

    assert seeded_session.get(Rack, rack.id) is not None
    assert (
        len(list(seeded_session.scalars(select(Enclosure).where(Enclosure.rack_id == rack.id))))
        == 2
    )


def _token(client: httpx2.Client, cabinet_id: int) -> str:
    client.get(f"/housing/cabinets/{cabinet_id}/edit")
    return client.cookies[CSRF_COOKIE]


def _built() -> int:
    with session_scope() as session:
        return _cabinet(session).id


def test_the_cabinet_screen_offers_a_way_to_change_it(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        cabinet_id = _built()

        page = client.get(f"/housing/cabinets/{cabinet_id}")

    assert f"/housing/cabinets/{cabinet_id}/edit" in page.text


def test_a_change_made_on_the_screen_redraws_the_elevation(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        cabinet_id = _built()

        saved = client.post(
            f"/housing/cabinets/{cabinet_id}/edit",
            data={"csrf_token": _token(client, cabinet_id), **_form(width_mm=1400)},
            follow_redirects=False,
        )
        page = client.get(saved.headers["location"])

    assert saved.status_code == HTTPStatus.SEE_OTHER
    assert "1400" in page.text
    assert "Saved." in page.text


def test_the_screen_names_the_compartments_in_the_way(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        cabinet_id = _built()
        with session_scope() as session:
            cabinet = session.get(Cabinet, cabinet_id)
            assert cabinet is not None
            _compartment(session, cabinet, label="Velke terarium", width_mm=900)

        response = client.post(
            f"/housing/cabinets/{cabinet_id}/edit",
            data={"csrf_token": _token(client, cabinet_id), **_form(width_mm=600)},
            follow_redirects=False,
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "outside the cabinet" in response.text
    assert "Velke terarium" in response.text


def test_a_compartment_added_on_the_screen_shows_in_the_elevation(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        cabinet_id = _built()

        response = client.post(
            f"/housing/cabinets/{cabinet_id}/compartments",
            data={
                "csrf_token": _token(client, cabinet_id),
                "kind": CompartmentKind.TERRARIUM.value,
                "label": "TA",
                "level": "1",
                "column": "1",
                "x_mm": "0",
                "y_mm": "0",
                "width_mm": "900",
                "height_mm": "600",
            },
            follow_redirects=False,
        )
        page = client.get(f"/housing/cabinets/{cabinet_id}")

    assert response.status_code == HTTPStatus.SEE_OTHER
    assert "TA" in page.text


def test_changing_a_cabinet_without_a_token_is_refused(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        cabinet_id = _built()
        client.get(f"/housing/cabinets/{cabinet_id}/edit")

        response = client.post(
            f"/housing/cabinets/{cabinet_id}/edit", data=_form(name="SZ"), follow_redirects=False
        )

        with session_scope() as session:
            cabinet = session.get(Cabinet, cabinet_id)
            assert cabinet is not None
            assert cabinet.name == "SA"

    assert response.status_code == HTTPStatus.FORBIDDEN


def test_the_edit_screen_of_a_cabinet_that_does_not_exist_is_a_not_found(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        _built()

        response = client.get("/housing/cabinets/4321/edit")

    assert response.status_code == HTTPStatus.NOT_FOUND
