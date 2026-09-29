"""The guide that builds a cabinet, a rack or a terrarium from a few figures."""

from __future__ import annotations

from http import HTTPStatus
from typing import Any

import httpx2
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import housing_wizard as wizard
from app.db import session_scope
from app.enums import CompartmentKind, EnclosureKind
from app.ingress import CSRF_COOKIE
from app.models import BoxModel, Cabinet, Compartment, Enclosure, Rack, RackColumn, Room
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
CZECH = {"HERPKEEPER_LANGUAGE": "cs"}


def _cabinet_form(**values: Any) -> dict[str, Any]:  # noqa: ANN401
    """A 1200 by 2000 mm cabinet: a rack of 5 by 3 tubs at the bottom, a terrarium above."""
    form: dict[str, Any] = {
        "name": "S1",
        "width_mm": "1200",
        "height_mm": "2000",
        "depth_front_mm": "600",
        "panel_mm": "18",
        "plinth_mm": "60",
        "level_kind": ["rack", "terrarium"],
        "level_height_mm": ["900", "600"],
        "level_label": ["", ""],
        "level_shelves": ["5", ""],
        "level_columns": ["3", ""],
    }
    form.update(values)
    return form


def _rack_form(**values: Any) -> dict[str, Any]:  # noqa: ANN401
    form: dict[str, Any] = {
        "name": "R1",
        "shelf_count": "6",
        "column_count": "2",
        "width_mm": "420",
        "shelf_pitch_mm": "150",
        "shelf_thickness_mm": "18",
        "divider_mm": "18",
    }
    form.update(values)
    return form


def _place_form(**values: Any) -> dict[str, Any]:  # noqa: ANN401
    form: dict[str, Any] = {
        "name": "T1",
        "kind": "terrarium",
        "floor_width_mm": "1000",
        "floor_depth_mm": "500",
    }
    form.update(values)
    return form


def _count(session: Session, model: type[Any]) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


def test_a_cabinet_is_built_level_by_level_from_the_bottom(seeded_session: Session) -> None:
    outcome = wizard.build_cabinet(seeded_session, _cabinet_form())

    compartments = list(
        seeded_session.scalars(
            select(Compartment)
            .where(Compartment.cabinet_id == outcome.cabinet.id)
            .order_by(Compartment.level)
        )
    )
    assert [item.kind for item in compartments] == [
        CompartmentKind.RACK,
        CompartmentKind.TERRARIUM,
    ]
    # The inside is 1200 less two 18 mm panels wide; the terrarium sits a board above the rack.
    assert [item.y_mm for item in compartments] == [0, 918]
    assert all(item.width_mm == 1164 for item in compartments)
    assert outcome.interior.height_mm == 2000 - 60 - 2 * 18
    assert outcome.reserve_mm == 1904 - (900 + 18 + 600)
    assert outcome.problems == []


def test_a_rack_level_is_divided_by_the_cabinet_boards(seeded_session: Session) -> None:
    outcome = wizard.build_cabinet(seeded_session, _cabinet_form())

    rack = outcome.levels[0].rack
    assert rack is not None
    columns = list(seeded_session.scalars(select(RackColumn).where(RackColumn.rack_id == rack.id)))
    assert rack.name == "S1-1"
    assert rack.shelf_count == 5
    assert rack.shelf_pitch_mm == 900 // 5
    assert rack.shelf_thickness_mm == 18
    assert rack.divider_mm == 18
    assert [column.width_mm for column in columns] == [(1164 - 2 * 18) // 3] * 3
    assert outcome.levels[0].boxes == 15
    assert outcome.levels[0].first_code == "S1-1-1A"
    assert outcome.levels[0].last_code == "S1-1-5C"
    assert outcome.boxes == 15
    assert outcome.places == 16


def test_a_terrarium_level_becomes_a_place_named_after_the_cabinet(
    seeded_session: Session,
) -> None:
    outcome = wizard.build_cabinet(seeded_session, _cabinet_form())

    terrarium = seeded_session.scalar(select(Enclosure).where(Enclosure.name == "S1-2"))
    assert terrarium is not None
    assert terrarium.kind is EnclosureKind.TERRARIUM
    assert outcome.levels[1].compartment.enclosure_id == terrarium.id
    # Without an inner depth the floor is left unmeasured rather than guessed.
    assert terrarium.floor_width_mm is None


def test_an_inner_depth_becomes_the_floor_of_every_terrarium(seeded_session: Session) -> None:
    wizard.build_cabinet(seeded_session, _cabinet_form(inner_depth_mm="540"))

    terrarium = seeded_session.scalar(select(Enclosure).where(Enclosure.name == "S1-2"))
    assert terrarium is not None
    assert (terrarium.floor_width_mm, terrarium.floor_depth_mm) == (1164, 540)


def test_an_inner_depth_deeper_than_the_cabinet_is_refused(seeded_session: Session) -> None:
    with pytest.raises(wizard.WizardError) as raised:
        wizard.build_cabinet(seeded_session, _cabinet_form(inner_depth_mm="700"))

    assert raised.value.reason == wizard.REASON_INNER_DEPTH


def test_levels_taller_than_the_cabinet_are_drawn_and_named_short(
    seeded_session: Session,
) -> None:
    outcome = wizard.build_cabinet(seeded_session, _cabinet_form(level_height_mm=["900", "1100"]))

    missing = 900 + 18 + 1100 - 1904
    assert len(outcome.problems) == 1
    assert f"{missing} mm short" in outcome.problems[0]
    assert outcome.reserve_mm == -missing
    assert outcome.drawing.rects


def test_an_empty_row_is_not_a_level(seeded_session: Session) -> None:
    outcome = wizard.build_cabinet(
        seeded_session,
        _cabinet_form(
            level_kind=["rack", "terrarium", "storage"],
            level_height_mm=["900", "600", ""],
            level_label=["", "", ""],
            level_shelves=["5", "", ""],
            level_columns=["3", "", ""],
        ),
    )

    assert len(outcome.levels) == 2


def test_a_cabinet_without_a_level_is_refused(seeded_session: Session) -> None:
    with pytest.raises(wizard.WizardError) as raised:
        wizard.build_cabinet(seeded_session, _cabinet_form(level_height_mm=["", ""]))

    assert raised.value.reason == wizard.REASON_LEVELS


def test_a_rack_level_too_low_for_its_shelves_is_refused(seeded_session: Session) -> None:
    """Forty shelves in 600 mm leave 15 mm between boards thicker than that."""
    with pytest.raises(wizard.WizardError) as raised:
        wizard.build_cabinet(
            seeded_session, _cabinet_form(level_height_mm=["600", "600"], level_shelves=["40", ""])
        )

    assert raised.value.reason == wizard.REASON_GRID
    assert raised.value.names == ["S1-1"]


def test_a_cabinet_name_already_used_is_refused(seeded_session: Session) -> None:
    wizard.build_cabinet(seeded_session, _cabinet_form())

    with pytest.raises(wizard.WizardError) as raised:
        wizard.build_cabinet(seeded_session, _cabinet_form(level_label=["Spodni", "Horni"]))

    assert (raised.value.source, raised.value.reason) == (wizard.SOURCE_CABINET, "taken")


def test_a_box_code_another_place_carries_refuses_the_whole_cabinet(
    seeded_session: Session,
) -> None:
    seeded_session.add(Enclosure(name="S1-1-2B", kind=EnclosureKind.TERRARIUM))
    seeded_session.flush()

    with pytest.raises(wizard.WizardError) as raised:
        wizard.build_cabinet(seeded_session, _cabinet_form())

    assert raised.value.reason == wizard.REASON_TAKEN
    assert raised.value.names == ["S1-1-2B"]
    assert seeded_session.scalar(select(Cabinet).where(Cabinet.name == "S1")) is None


def test_two_levels_cannot_share_a_name(seeded_session: Session) -> None:
    with pytest.raises(wizard.WizardError) as raised:
        wizard.build_cabinet(
            seeded_session,
            _cabinet_form(
                level_kind=["terrarium", "terrarium"],
                level_label=["Dvojce", "Dvojce"],
            ),
        )

    assert raised.value.reason == wizard.REASON_DUPLICATE
    assert raised.value.names == ["Dvojce"]


def test_a_level_name_with_a_slash_is_refused(seeded_session: Session) -> None:
    with pytest.raises(wizard.WizardError) as raised:
        wizard.build_cabinet(seeded_session, _cabinet_form(level_label=["", "A/B"]))

    assert raised.value.reason == wizard.REASON_LABEL


def test_the_cabinet_form_keeps_its_own_reasons(seeded_session: Session) -> None:
    with pytest.raises(wizard.WizardError) as raised:
        wizard.build_cabinet(seeded_session, _cabinet_form(width_mm="50"))

    assert (raised.value.source, raised.value.reason) == (wizard.SOURCE_CABINET, "size")


def test_a_new_room_is_made_once_and_then_found(seeded_session: Session) -> None:
    first = wizard.build_cabinet(seeded_session, _cabinet_form(new_room="Chovatelna"))
    second = wizard.build_rack(seeded_session, _rack_form(new_room="Chovatelna"))

    assert first.room is not None
    assert second.room is not None
    assert first.room.id == second.room.id
    assert first.cabinet.room_id == first.room.id
    rack = first.levels[0].rack
    assert rack is not None
    assert rack.room_id == first.room.id


@pytest.mark.parametrize("room_id", ["99999", "\u00b2", "1e3"])
def test_an_unknown_room_is_refused(seeded_session: Session, room_id: str) -> None:
    with pytest.raises(wizard.WizardError) as raised:
        wizard.build_place(seeded_session, _place_form(room_id=room_id))

    assert raised.value.reason == wizard.REASON_ROOM


@pytest.mark.parametrize(
    ("pattern", "first", "last"),
    [("1A", "R1-1A", "R1-6B"), ("A1", "R1-A1", "R1-B6"), ("1-1", "R1-1-1", "R1-6-2")],
)
def test_the_boxes_are_coded_the_way_the_keeper_picked(
    seeded_session: Session, pattern: str, first: str, last: str
) -> None:
    outcome = wizard.build_rack(seeded_session, _rack_form(pattern=pattern))

    assert (outcome.first_code, outcome.last_code) == (first, last)
    names = set(
        seeded_session.scalars(select(Enclosure.name).where(Enclosure.rack_id.is_not(None)))
    )
    assert {first, last} <= names


def test_an_unknown_pattern_is_refused(seeded_session: Session) -> None:
    with pytest.raises(wizard.WizardError) as raised:
        wizard.build_rack(seeded_session, _rack_form(pattern="Z9"))

    assert raised.value.reason == wizard.REASON_PATTERN


def test_a_rack_on_its_own_gets_a_box_in_every_position(seeded_session: Session) -> None:
    outcome = wizard.build_rack(seeded_session, _rack_form())

    boxes = list(
        seeded_session.scalars(select(Enclosure).where(Enclosure.rack_id == outcome.rack.id))
    )
    assert outcome.boxes == len(boxes) == 12
    assert all(box.kind is EnclosureKind.RACK_BOX for box in boxes)
    assert outcome.width_mm == 2 * 420 + 18
    assert outcome.height_mm == 6 * 150
    assert outcome.box_height_mm == 150 - 18
    assert outcome.problems == []


def test_a_rack_takes_the_tub_from_the_catalogue(seeded_session: Session) -> None:
    model = BoxModel(code="T-40", name="Tub 40", width_mm=400, depth_mm=600, height_mm=120)
    seeded_session.add(model)
    seeded_session.flush()

    outcome = wizard.build_rack(seeded_session, _rack_form(box_model_id=str(model.id)))

    assert {column.box_model_id for column in outcome.columns} == {model.id}
    assert {column.box_height_mm for column in outcome.columns} == {120}


def test_a_tub_taller_than_its_shelf_is_named(seeded_session: Session) -> None:
    outcome = wizard.build_rack(
        seeded_session,
        _rack_form(box_width_mm="400", box_depth_mm="600", box_height_mm="160"),
    )

    assert len(outcome.problems) == 1
    assert "160" in outcome.problems[0]
    assert "132" in outcome.problems[0]


def test_a_tub_wider_than_its_column_is_named(seeded_session: Session) -> None:
    outcome = wizard.build_rack(
        seeded_session,
        _rack_form(box_width_mm="450", box_depth_mm="600", box_height_mm="100"),
    )

    assert len(outcome.problems) == 1
    assert "450" in outcome.problems[0]


def test_a_rack_name_already_used_is_refused(seeded_session: Session) -> None:
    wizard.build_rack(seeded_session, _rack_form())

    with pytest.raises(wizard.WizardError) as raised:
        wizard.build_rack(seeded_session, _rack_form())

    assert (raised.value.source, raised.value.reason) == (wizard.SOURCE_RACK, "taken")


def test_a_terrarium_on_its_own_has_its_floor(seeded_session: Session) -> None:
    outcome = wizard.build_place(seeded_session, _place_form())

    assert outcome.place.kind is EnclosureKind.TERRARIUM
    assert (outcome.place.floor_width_mm, outcome.place.floor_depth_mm) == (1000, 500)
    assert outcome.place.rack_id is None
    assert outcome.drawing.width_mm == 1000
    assert outcome.drawing.height_mm == 500


def test_a_place_without_a_floor_is_refused(seeded_session: Session) -> None:
    with pytest.raises(wizard.WizardError) as raised:
        wizard.build_place(seeded_session, _place_form(floor_width_mm="", floor_depth_mm=""))

    assert raised.value.reason == wizard.REASON_FLOOR


def test_a_rack_box_is_not_a_place_of_its_own(seeded_session: Session) -> None:
    with pytest.raises(wizard.WizardError) as raised:
        wizard.build_place(seeded_session, _place_form(kind="rack_box"))

    assert (raised.value.source, raised.value.reason) == (wizard.SOURCE_PLACE, "kind")


def test_the_suggested_name_is_the_first_free_one(seeded_session: Session) -> None:
    wizard.build_rack(seeded_session, _rack_form(name="R1"))
    wizard.build_rack(seeded_session, _rack_form(name="R3"))

    assert wizard.suggest_name(seeded_session, wizard.WizardKind.RACK) == "R2"
    assert wizard.suggest_name(seeded_session, wizard.WizardKind.CABINET) == "S1"


def _token(client: httpx2.Client) -> str:
    client.get("/housing/new")
    return client.cookies[CSRF_COOKIE]


def _post(client: httpx2.Client, path: str, form: dict[str, Any]) -> httpx2.Response:
    return client.post(path, data={"csrf_token": _token(client), **form}, follow_redirects=False)


def _stored(model: type[Any]) -> int:
    with session_scope() as session:
        return _count(session, model)


def test_the_housing_screen_leads_to_the_guide(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/housing")
        guide = client.get("/housing/new")

    assert "/housing/new" in page.text
    assert guide.status_code == HTTPStatus.OK
    for kind in ("cabinet", "rack", "place"):
        assert f"/housing/new/{kind}" in guide.text


def test_the_guide_opens_with_a_drawing_and_saves_nothing(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/housing/new/cabinet")

    assert page.status_code == HTTPStatus.OK
    assert "<svg" in page.text
    assert "S1-1-1A" in page.text
    assert _stored(Cabinet) == 0
    assert _stored(Rack) == 0
    assert _stored(Enclosure) == 0


def test_the_preview_is_drawn_and_thrown_away(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        response = _post(client, "/housing/new/cabinet/preview", _cabinet_form())

    assert response.status_code == HTTPStatus.OK
    assert "<svg" in response.text
    assert "S1-1-5C" in response.text
    assert "<html" not in response.text
    assert _stored(Cabinet) == 0
    assert _stored(Compartment) == 0
    assert _stored(Enclosure) == 0


def test_a_cabinet_created_on_the_screen_opens_its_card(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        created = _post(client, "/housing/new/cabinet", {**_cabinet_form(), "action": "create"})
        page = client.get(created.headers["location"])

    assert created.status_code == HTTPStatus.SEE_OTHER
    assert "/housing/cabinets/" in created.headers["location"]
    assert "Saved." in page.text
    assert _stored(Cabinet) == 1
    assert _stored(Enclosure) == 16


def test_redraw_shows_the_plan_and_creates_nothing(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        response = _post(client, "/housing/new/cabinet", {**_cabinet_form(), "action": "preview"})

    assert response.status_code == HTTPStatus.OK
    assert "S1-1-1A" in response.text
    assert _stored(Cabinet) == 0


def test_a_plan_that_does_not_fit_is_shown_and_not_created(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        response = _post(
            client,
            "/housing/new/cabinet",
            {**_cabinet_form(level_height_mm=["900", "1100"]), "action": "create"},
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "mm short" in response.text
    assert "<svg" in response.text
    assert _stored(Cabinet) == 0
    assert _stored(Rack) == 0


def test_a_refused_plan_keeps_what_was_typed(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            session.add(Room(name="Obyvak"))
        _post(client, "/housing/new/rack", {**_rack_form(), "action": "create"})

        response = _post(
            client,
            "/housing/new/rack",
            {**_rack_form(shelf_pitch_mm="155"), "action": "create"},
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "That name is already used: R1" in response.text
    assert 'value="155"' in response.text
    assert "Obyvak" in response.text
    assert _stored(Rack) == 1


def test_a_rack_and_a_terrarium_are_created_from_their_own_guides(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        rack = _post(client, "/housing/new/rack", {**_rack_form(), "action": "create"})
        place = _post(client, "/housing/new/place", {**_place_form(), "action": "create"})

    assert rack.status_code == HTTPStatus.SEE_OTHER
    assert "/housing/racks/" in rack.headers["location"]
    assert place.status_code == HTTPStatus.SEE_OTHER
    assert "/housing/enclosures/" in place.headers["location"]
    with session_scope() as session:
        terrarium = session.scalar(select(Enclosure).where(Enclosure.name == "T1"))
        assert terrarium is not None
        assert terrarium.floor_width_mm == 1000


def test_a_guide_for_something_else_is_not_found(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        response = client.get("/housing/new/garage")

    assert response.status_code == HTTPStatus.NOT_FOUND


def test_the_guide_without_a_token_is_refused(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        response = client.post(
            "/housing/new/cabinet",
            data={**_cabinet_form(), "action": "create"},
            follow_redirects=False,
        )

    assert response.status_code == HTTPStatus.FORBIDDEN
    assert _stored(Cabinet) == 0


def test_the_guide_speaks_czech(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        chooser = client.get("/housing/new")
        page = client.get("/housing/new/cabinet")

    assert "Skříň s přihrádkami" in chooser.text
    assert "Nová skříň" in page.text
    assert "Zkontrolovat a založit" in page.text
