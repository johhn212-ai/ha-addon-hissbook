"""Changing one place from its own card, and refusing what will not do."""

from __future__ import annotations

from datetime import date
from http import HTTPStatus

import httpx2
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import places
from app.db import session_scope
from app.enums import EnclosureKind, EntityRole, MaintenanceKind, Season
from app.ingress import CSRF_COOKIE
from app.models import (
    ClimateTarget,
    Enclosure,
    EntityBinding,
    MaintenanceItem,
    MaintenanceLog,
    Rack,
    RackColumn,
)
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


class Form(dict[str, str]):
    """A form as the service reads one."""


def _place(session: Session, name: str = "TA") -> Enclosure:
    place = Enclosure(name=name, kind=EnclosureKind.TERRARIUM)
    session.add(place)
    session.flush()
    return place


def test_a_place_is_renamed_and_measured(seeded_session: Session) -> None:
    place = _place(seeded_session)

    form = places.parse_place(
        Form(name="Terárium A", kind="terrarium", floor_width_mm="1200", floor_depth_mm="600")
    )
    places.save_place(seeded_session, place, form)

    assert place.name == "Terárium A"
    assert place.floor_width_mm == 1200
    assert place.floor_depth_mm == 600


def test_half_a_floor_is_not_a_floor(seeded_session: Session) -> None:
    """One side alone leaves the size check answering "not measured" anyway."""
    with pytest.raises(places.PlaceError) as raised:
        places.parse_place(Form(name="TA", kind="terrarium", floor_width_mm="1200"))

    assert raised.value.reason == places.REASON_FLOOR


@pytest.mark.parametrize("width", ["0", "19", "5001", "twelve", "-400"])
def test_a_floor_outside_what_furniture_is_refused(seeded_session: Session, width: str) -> None:
    with pytest.raises(places.PlaceError):
        places.parse_place(
            Form(name="TA", kind="terrarium", floor_width_mm=width, floor_depth_mm="600")
        )


def test_a_name_another_place_already_has_is_refused(seeded_session: Session) -> None:
    _place(seeded_session, "TA")
    second = _place(seeded_session, "TB")

    with pytest.raises(places.PlaceError) as raised:
        places.save_place(
            seeded_session, second, places.parse_place(Form(name="TA", kind="terrarium"))
        )

    assert raised.value.reason == places.REASON_TAKEN


def test_a_place_keeps_its_own_name(seeded_session: Session) -> None:
    """Saving without renaming must not collide with itself."""
    place = _place(seeded_session, "TA")

    places.save_place(seeded_session, place, places.parse_place(Form(name="TA", kind="incubator")))

    assert place.kind is EnclosureKind.INCUBATOR


def test_a_box_in_a_rack_cannot_claim_a_floor_of_its_own(seeded_session: Session) -> None:
    """It is the tub the column holds; letting it differ makes the rack a lie."""
    rack = Rack(name="R1", shelf_count=4, shelf_pitch_mm=120)
    seeded_session.add(rack)
    seeded_session.flush()
    seeded_session.add(
        RackColumn(rack_id=rack.id, index=1, width_mm=250, box_width_mm=234, box_depth_mm=550)
    )
    box = Enclosure(name="R1-1A", kind=EnclosureKind.RACK_BOX, rack_id=rack.id, shelf=1, column=1)
    seeded_session.add(box)
    seeded_session.flush()

    with pytest.raises(places.PlaceError) as raised:
        places.save_place(
            seeded_session,
            box,
            places.parse_place(
                Form(name="R1-1A", kind="rack_box", floor_width_mm="300", floor_depth_mm="200")
            ),
        )

    assert raised.value.reason == places.REASON_FLOOR_FROM_RACK


def test_a_name_with_a_slash_is_refused(seeded_session: Session) -> None:
    with pytest.raises(places.PlaceError) as raised:
        places.parse_place(Form(name="rack/1", kind="terrarium"))

    assert raised.value.reason == places.REASON_NAME


def test_a_target_range_is_stored_in_whole_tenths(seeded_session: Session) -> None:
    place = _place(seeded_session)

    target = places.save_target(
        seeded_session,
        place,
        Form(role="temp_warm", season="year_round", day_min="31,5", day_max="33"),
    )

    assert target.day_min_tenths == 315
    assert target.day_max_tenths == 330
    assert target.night_min_tenths is None


def test_typing_a_second_range_for_the_same_role_replaces_the_first(
    seeded_session: Session,
) -> None:
    """A keeper typing it again means the first one was wrong."""
    place = _place(seeded_session)
    places.save_target(seeded_session, place, Form(role="temp_warm", day_min="30"))

    places.save_target(seeded_session, place, Form(role="temp_warm", day_min="32"))

    stored = list(
        seeded_session.scalars(select(ClimateTarget).where(ClimateTarget.enclosure_id == place.id))
    )
    assert len(stored) == 1
    assert stored[0].day_min_tenths == 320


def test_a_range_the_wrong_way_round_is_refused(seeded_session: Session) -> None:
    place = _place(seeded_session)

    with pytest.raises(places.PlaceError) as raised:
        places.save_target(
            seeded_session, place, Form(role="temp_warm", day_min="33", day_max="30")
        )

    assert raised.value.reason == places.REASON_ORDER


def test_a_range_with_no_figure_at_all_is_refused(seeded_session: Session) -> None:
    place = _place(seeded_session)

    with pytest.raises(places.PlaceError) as raised:
        places.save_target(seeded_session, place, Form(role="humidity"))

    assert raised.value.reason == places.REASON_RANGE


def test_a_range_for_a_season_stands_beside_the_year_round_one(
    seeded_session: Session,
) -> None:
    place = _place(seeded_session)
    places.save_target(seeded_session, place, Form(role="temp_warm", day_min="32"))

    places.save_target(
        seeded_session, place, Form(role="temp_warm", season="cooling", day_min="26")
    )

    stored = list(
        seeded_session.scalars(select(ClimateTarget).where(ClimateTarget.enclosure_id == place.id))
    )
    assert {target.season for target in stored} == {Season.YEAR_ROUND, Season.COOLING}


def test_removing_a_target_leaves_the_species_default(seeded_session: Session) -> None:
    place = _place(seeded_session)
    target = places.save_target(seeded_session, place, Form(role="temp_warm", day_min="32"))

    places.remove_target(seeded_session, target)

    assert (
        seeded_session.scalar(select(ClimateTarget).where(ClimateTarget.enclosure_id == place.id))
        is None
    )


@pytest.mark.parametrize(
    "entity_id", ["not an entity", "sensor", "sensor.", ".teplo", "Sensor.Teplo!", ""]
)
def test_something_that_is_not_an_entity_identifier_is_refused(
    seeded_session: Session, entity_id: str
) -> None:
    place = _place(seeded_session)

    with pytest.raises(places.PlaceError) as raised:
        places.save_binding(seeded_session, place, Form(role="temp_warm", entity_id=entity_id))

    assert raised.value.reason == places.REASON_ENTITY


def test_an_entity_is_attached_and_attaching_again_replaces_it(
    seeded_session: Session,
) -> None:
    place = _place(seeded_session)
    places.save_binding(
        seeded_session, place, Form(role="temp_warm", entity_id="sensor.terarium_teplo")
    )

    places.save_binding(
        seeded_session, place, Form(role="temp_warm", entity_id="sensor.terarium_teplo_2")
    )

    stored = list(
        seeded_session.scalars(select(EntityBinding).where(EntityBinding.enclosure_id == place.id))
    )
    assert len(stored) == 1
    assert stored[0].entity_id == "sensor.terarium_teplo_2"


def test_an_entity_identifier_is_taken_in_lower_case(seeded_session: Session) -> None:
    place = _place(seeded_session)

    binding = places.save_binding(
        seeded_session, place, Form(role="humidity", entity_id="Sensor.Terarium_Vlhkost")
    )

    assert binding.entity_id == "sensor.terarium_vlhkost"


def test_a_part_is_added_with_its_interval(seeded_session: Session) -> None:
    place = _place(seeded_session)

    part = places.save_part(
        seeded_session,
        place,
        Form(kind="uvb_tube", label="UVB", interval_days="180", installed_on="2026-05-01"),
    )

    assert part.kind is MaintenanceKind.UVB_TUBE
    assert part.interval_days == 180
    assert part.installed_on == date(2026, 5, 1)


def test_an_interval_beyond_ten_years_is_refused(seeded_session: Session) -> None:
    place = _place(seeded_session)

    with pytest.raises(places.PlaceError) as raised:
        places.save_part(seeded_session, place, Form(kind="uvb_tube", interval_days="4000"))

    assert raised.value.reason == places.REASON_INTERVAL


def test_removing_a_part_takes_its_history_with_it(seeded_session: Session) -> None:
    """A log row pointing at a part that is gone is a foreign key waiting to fail."""
    from app import upkeep
    from app.enums import MaintenanceAction

    place = _place(seeded_session)
    part = places.save_part(seeded_session, place, Form(kind="uvb_tube", interval_days="180"))
    upkeep.record(seeded_session, part, MaintenanceAction.REPLACED, date(2026, 5, 1))

    places.remove_part(seeded_session, part)

    assert seeded_session.scalar(select(MaintenanceItem)) is None
    assert seeded_session.scalar(select(MaintenanceLog)) is None


def _token(client: httpx2.Client, place_id: int) -> str:
    client.get(f"/housing/enclosures/{place_id}/edit")
    return client.cookies[CSRF_COOKIE]


def _one_place() -> int:
    with session_scope() as session:
        place = Enclosure(name="TA", kind=EnclosureKind.TERRARIUM)
        session.add(place)
        session.flush()
        return place.id


def test_the_card_offers_a_way_to_change_the_place(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        place_id = _one_place()

        card = client.get(f"/housing/enclosures/{place_id}")

    assert f"/housing/enclosures/{place_id}/edit" in card.text


def test_a_change_made_on_the_screen_shows_on_the_card(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        place_id = _one_place()

        saved = client.post(
            f"/housing/enclosures/{place_id}/edit",
            data={
                "csrf_token": _token(client, place_id),
                "name": "Terárium A",
                "kind": "terrarium",
                "floor_width_mm": "1200",
                "floor_depth_mm": "600",
            },
            follow_redirects=False,
        )
        card = client.get(saved.headers["location"])

    assert saved.status_code == HTTPStatus.SEE_OTHER
    assert "Terárium A" in card.text
    assert "Saved." in card.text


def test_a_refused_change_says_which_figure_was_wrong(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        place_id = _one_place()

        response = client.post(
            f"/housing/enclosures/{place_id}/edit",
            data={
                "csrf_token": _token(client, place_id),
                "name": "TA",
                "kind": "terrarium",
                "floor_width_mm": "9000",
                "floor_depth_mm": "600",
            },
            follow_redirects=False,
        )

        with session_scope() as session:
            place = session.get(Enclosure, place_id)
            assert place is not None
            assert place.floor_width_mm is None

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "between 20 and 5000" in response.text


def test_a_target_typed_on_the_screen_is_judged_against_on_the_card(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        place_id = _one_place()

        client.post(
            f"/housing/enclosures/{place_id}/targets",
            data={
                "csrf_token": _token(client, place_id),
                "role": EntityRole.TEMP_WARM.value,
                "season": Season.YEAR_ROUND.value,
                "day_min": "31.5",
                "day_max": "33",
            },
            follow_redirects=False,
        )
        page = client.get(f"/housing/enclosures/{place_id}/edit")

    assert "31.5" in page.text
    with session_scope() as session:
        # The species come with targets of their own since 0.0.27, so the one
        # typed here is found by the place it was typed for.
        target = session.scalar(select(ClimateTarget).where(ClimateTarget.enclosure_id == place_id))
        assert target is not None
        assert target.day_min_tenths == 315


def test_an_entity_attached_on_the_screen_is_read_on_the_card(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        place_id = _one_place()

        client.post(
            f"/housing/enclosures/{place_id}/entities",
            data={
                "csrf_token": _token(client, place_id),
                "role": EntityRole.HUMIDITY.value,
                "entity_id": "sensor.terarium_vlhkost",
            },
            follow_redirects=False,
        )
        card = client.get(f"/housing/enclosures/{place_id}")

    assert "sensor.terarium_vlhkost" in card.text


def test_a_part_added_on_the_screen_shows_up_in_the_upkeep(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        place_id = _one_place()

        client.post(
            f"/housing/enclosures/{place_id}/parts",
            data={
                "csrf_token": _token(client, place_id),
                "kind": MaintenanceKind.UVB_TUBE.value,
                "label": "UVB above the terrarium",
                "interval_days": "180",
                "installed_on": "2025-01-01",
            },
            follow_redirects=False,
        )
        upkeep_page = client.get("/upkeep")

    assert "UVB above the terrarium" in upkeep_page.text
    assert "overdue" in upkeep_page.text


def test_changing_a_place_without_a_token_is_refused(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        place_id = _one_place()
        client.get(f"/housing/enclosures/{place_id}/edit")

        response = client.post(
            f"/housing/enclosures/{place_id}/edit",
            data={"name": "Whatever", "kind": "terrarium"},
            follow_redirects=False,
        )

        with session_scope() as session:
            place = session.get(Enclosure, place_id)
            assert place is not None
            assert place.name == "TA"

    assert response.status_code == HTTPStatus.FORBIDDEN


def test_the_edit_screen_of_a_place_that_does_not_exist_is_a_not_found(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        _one_place()

        response = client.get("/housing/enclosures/4321/edit")

    assert response.status_code == HTTPStatus.NOT_FOUND
