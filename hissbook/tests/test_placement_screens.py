"""The move screen: what it offers, what it warns about, what it refuses."""

from __future__ import annotations

from datetime import UTC, datetime
from http import HTTPStatus

import httpx2
from sqlalchemy import select

from app.db import session_scope
from app.enums import EnclosureKind, EventType, PlacementReason
from app.ingress import CSRF_COOKIE
from app.models import Animal, Enclosure, Event, HousingRule, Placement, Species
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
NOW = datetime(2026, 9, 28, 9, 0, tzinfo=UTC)


def _collection(weight_g: int | None = None) -> tuple[int, int, int]:
    """One animal, a small place and a large one. Returns their ids."""
    with session_scope() as session:
        species = session.scalar(select(Species).where(Species.code == "python_regius"))
        assert species is not None
        animal = Animal(uid="PR-0001", name="Bystrouška", species_id=species.id)
        small = Enclosure(
            name="T1", kind=EnclosureKind.RACK_BOX, floor_width_mm=400, floor_depth_mm=300
        )
        large = Enclosure(
            name="T2", kind=EnclosureKind.TERRARIUM, floor_width_mm=1200, floor_depth_mm=600
        )
        session.add_all([animal, small, large])
        session.flush()
        if weight_g is not None:
            session.add(
                Event(
                    animal_id=animal.id,
                    type=EventType.WEIGHT,
                    ts=NOW,
                    payload={"grams": weight_g},
                )
            )
        return animal.id, small.id, large.id


def _token(client: httpx2.Client, animal_id: int) -> str:
    client.get(f"/animals/{animal_id}/place")
    return client.cookies[CSRF_COOKIE]


def _move(
    client: httpx2.Client, animal_id: int, place_id: int | str, **extra: str
) -> httpx2.Response:
    token = _token(client, animal_id)
    return client.post(
        f"/animals/{animal_id}/place",
        data={"csrf_token": token, "enclosure_id": str(place_id), **extra},
        follow_redirects=False,
    )


def test_the_form_marks_the_places_the_animal_has_outgrown(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        animal_id, _, _ = _collection(weight_g=1800)

        page = client.get(f"/animals/{animal_id}/place")

    assert page.status_code == HTTPStatus.OK
    assert "T1 · too small" in page.text
    assert "T2 · too small" not in page.text


def test_a_move_into_a_place_that_fits_goes_straight_through(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        animal_id, _, large = _collection(weight_g=1800)

        response = _move(client, animal_id, large, reason=PlacementReason.GROWOUT.value)

        with session_scope() as session:
            animal = session.get(Animal, animal_id)
            record = session.scalar(select(Placement))
            assert animal is not None
            assert record is not None
            assert animal.enclosure_id == large
            assert record.reason is PlacementReason.GROWOUT

    assert response.status_code == HTTPStatus.SEE_OTHER
    assert response.headers["location"].endswith("?moved=1")


def test_a_move_into_a_place_that_is_too_small_is_said_once_and_then_allowed(
    build_client: ClientFactory,
) -> None:
    """The keeper is looking at the animal; the table is not."""
    with build_client(ENGLISH) as client:
        animal_id, small, _ = _collection(weight_g=1800)

        warned = _move(client, animal_id, small)

        with session_scope() as session:
            assert session.scalar(select(Placement)) is None

        confirmed = _move(client, animal_id, small, confirm="1")

        with session_scope() as session:
            animal = session.get(Animal, animal_id)
            assert animal is not None
            assert animal.enclosure_id == small

    assert warned.status_code == HTTPStatus.OK
    assert "smaller than the rule asks for" in warned.text
    assert confirmed.status_code == HTTPStatus.SEE_OTHER


def test_a_rule_the_keeper_marked_strict_refuses_outright(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        animal_id, small, _ = _collection(weight_g=1800)
        with session_scope() as session:
            for rule in session.scalars(select(HousingRule)):
                rule.strict = True

        response = _move(client, animal_id, small, confirm="1")

        with session_scope() as session:
            assert session.scalar(select(Placement)) is None

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "asked to have enforced" in response.text


def test_without_a_weight_the_move_is_not_argued_with(build_client: ClientFactory) -> None:
    """Nothing is known, so nothing is claimed, and the keeper is not nagged."""
    with build_client(ENGLISH) as client:
        animal_id, small, _ = _collection()

        response = _move(client, animal_id, small)

    assert response.status_code == HTTPStatus.SEE_OTHER


def test_moving_an_animal_to_where_it_already_is_is_refused(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        animal_id, _, large = _collection(weight_g=1800)
        _move(client, animal_id, large)

        again = _move(client, animal_id, large)

    assert again.status_code == HTTPStatus.BAD_REQUEST
    assert "already there" in again.text


def test_taking_an_animal_out_of_the_housing_is_offered_and_recorded(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        animal_id, _, large = _collection(weight_g=1800)
        _move(client, animal_id, large)

        out = _move(client, animal_id, "none", reason=PlacementReason.SALE.value)

        with session_scope() as session:
            animal = session.get(Animal, animal_id)
            assert animal is not None
            assert animal.enclosure_id is None

    assert out.status_code == HTTPStatus.SEE_OTHER


def test_a_place_that_no_longer_exists_is_a_clear_refusal(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        animal_id, _, large = _collection(weight_g=1800)

        response = _move(client, animal_id, large + 500)

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "no longer exists" in response.text


def test_the_move_screen_shows_where_the_animal_has_been(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        animal_id, small, large = _collection(weight_g=120)
        _move(client, animal_id, small, reason=PlacementReason.ARRIVAL.value, note="from the shop")
        _move(client, animal_id, large, reason=PlacementReason.GROWOUT.value)

        page = client.get(f"/animals/{animal_id}/place")

    assert "from the shop" in page.text
    assert "Arrived" in page.text or "Arrival" in page.text
    assert "T1" in page.text


def test_the_overview_asks_about_an_animal_that_grew_out_of_its_box(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        animal_id, small, _ = _collection(weight_g=120)
        _move(client, animal_id, small)

        quiet = client.get("/")

        with session_scope() as session:
            session.add(
                Event(
                    animal_id=animal_id,
                    type=EventType.WEIGHT,
                    ts=NOW.replace(hour=10),
                    payload={"grams": 1800},
                )
            )

        loud = client.get("/")

    assert "Outgrown its place" not in quiet.text
    assert "Outgrown its place" in loud.text
    assert "Bystrouška" in loud.text


def test_the_animal_card_links_to_the_move_screen(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        animal_id, _, _ = _collection()

        card = client.get(f"/animals/{animal_id}")

    assert f"/animals/{animal_id}/place" in card.text


def test_the_box_card_says_when_its_occupant_has_outgrown_it(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        animal_id, small, _ = _collection(weight_g=1800)
        _move(client, animal_id, small, confirm="1")

        page = client.get(f"/housing/enclosures/{small}")

    assert page.status_code == HTTPStatus.OK
    assert "smaller than the rule asks for" in page.text


def test_a_move_without_a_token_is_refused(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        animal_id, _, large = _collection()
        client.get(f"/animals/{animal_id}/place")

        response = client.post(
            f"/animals/{animal_id}/place",
            data={"enclosure_id": str(large)},
            follow_redirects=False,
        )

        with session_scope() as session:
            assert session.scalar(select(Placement)) is None

    assert response.status_code == HTTPStatus.FORBIDDEN


def test_the_move_screen_of_an_animal_that_is_gone_is_a_not_found(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        animal_id, _, _ = _collection()

        response = client.get(f"/animals/{animal_id + 900}/place")

    assert response.status_code == HTTPStatus.NOT_FOUND
