"""The quick log and the timeline as a keeper uses them: one tap, one record.

Each test goes through the screens rather than the domain, because what is
being checked here is that the button posts what it says it does and that the
answer comes back with a way to take it back.
"""

from __future__ import annotations

from http import HTTPStatus
from typing import Any

import httpx2
from sqlalchemy import func, select

from app.db import session_scope
from app.enums import EventType
from app.ingress import CSRF_COOKIE
from app.models import Animal, Event, Species
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


def _animal(uid: str = "PR-9001", name: str = "Bystrouška") -> int:
    with session_scope() as session:
        species = session.scalar(select(Species).order_by(Species.id))
        assert species is not None
        animal = Animal(uid=uid, name=name, species_id=species.id)
        session.add(animal)
        session.flush()
        return animal.id


def _post(client: httpx2.Client, url: str, payload: dict[str, Any]) -> httpx2.Response:
    client.get("/")
    token = client.cookies[CSRF_COOKIE]
    return client.post(url, data={**payload, "csrf_token": token}, follow_redirects=False)


def _events() -> list[Event]:
    with session_scope() as session:
        return list(session.scalars(select(Event).order_by(Event.id)))


def test_one_tap_records_a_feeding_and_offers_to_take_it_back(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _animal()

        response = _post(
            client, f"/animals/{animal_id}/events", {"type": "feed", "accepted": "true"}
        )

        assert response.status_code == HTTPStatus.SEE_OTHER
        page = client.get(response.headers["location"])

    recorded = _events()
    assert len(recorded) == 1
    assert recorded[0].type is EventType.FEED
    assert recorded[0].payload["accepted"] is True
    assert "Recorded" in page.text
    assert "Undo" in page.text


def test_the_refused_button_records_a_feeding_that_was_not_taken(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _animal()

        _post(client, f"/animals/{animal_id}/events", {"type": "feed", "accepted": "false"})

    recorded = _events()
    assert recorded[0].payload["accepted"] is False


def test_a_weight_outside_what_a_scale_shows_is_refused_with_a_sentence(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _animal()

        response = _post(client, f"/animals/{animal_id}/events", {"type": "weight", "grams": "0"})

        assert response.status_code == HTTPStatus.SEE_OTHER
        page = client.get(response.headers["location"])

    assert _events() == []
    assert "A weight is between 1 and 20000 grams." in page.text


def test_an_undo_takes_the_record_out_again(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _animal()
        _post(client, f"/animals/{animal_id}/events", {"type": "shed"})
        event_id = _events()[0].id

        response = _post(client, f"/events/{event_id}/undo", {})

        assert response.status_code == HTTPStatus.SEE_OTHER
        page = client.get(response.headers["location"])

    assert _events() == []
    assert "Taken back." in page.text


def test_a_record_can_be_removed_from_the_timeline(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _animal()
        _post(client, f"/animals/{animal_id}/events", {"type": "weight", "grams": "1180"})
        event_id = _events()[0].id

        response = _post(client, f"/events/{event_id}/delete", {})

        assert response.status_code == HTTPStatus.SEE_OTHER
        assert response.headers["location"].endswith(f"/animals/{animal_id}/events")

    with session_scope() as session:
        assert session.scalar(select(func.count()).select_from(Event)) == 0


def test_the_card_draws_the_weights_and_lists_what_happened(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _animal()
        for grams in (900, 1050, 1180):
            _post(client, f"/animals/{animal_id}/events", {"type": "weight", "grams": str(grams)})

        page = client.get(f"/animals/{animal_id}")

    assert page.status_code == HTTPStatus.OK
    assert "1180 g" in page.text
    assert '<svg class="chart"' in page.text
    assert "3 weighings" in page.text


def test_a_card_with_no_weighing_says_so_instead_of_drawing_an_empty_box(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _animal()

        page = client.get(f"/animals/{animal_id}")

    assert "No weighing yet." in page.text
    assert '<svg class="chart"' not in page.text


def test_the_timeline_narrows_to_one_kind(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _animal()
        _post(client, f"/animals/{animal_id}/events", {"type": "weight", "grams": "1180"})
        _post(client, f"/animals/{animal_id}/events", {"type": "shed"})

        everything = client.get(f"/animals/{animal_id}/events")
        weighings = client.get(f"/animals/{animal_id}/events?type=weight")

    assert "1180 g" in everything.text
    assert "Shed" in everything.text
    assert "1180 g" in weighings.text
    assert "in one piece" not in weighings.text


def test_an_empty_timeline_points_at_the_quick_log(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _animal()

        page = client.get(f"/animals/{animal_id}/events")

    assert "Nothing recorded yet" in page.text


def test_an_unknown_animal_has_no_quick_log(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        logged = _post(client, "/animals/4242/events", {"type": "shed"})
        timeline = client.get("/animals/4242/events")

    assert logged.status_code == HTTPStatus.NOT_FOUND
    assert timeline.status_code == HTTPStatus.NOT_FOUND


def test_a_record_without_its_token_is_refused(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _animal()

        response = client.post(f"/animals/{animal_id}/events", data={"type": "shed"})

    assert response.status_code == HTTPStatus.FORBIDDEN
    assert _events() == []


def test_the_screens_are_translated(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "cs"}) as client:
        animal_id = _animal()

        card = client.get(f"/animals/{animal_id}")
        timeline = client.get(f"/animals/{animal_id}/events")

    assert "Rychlý zápis" in card.text
    assert "Nakrmeno" in card.text
    assert "Časová osa" in timeline.text


def test_a_weighing_far_from_the_last_one_is_questioned_before_it_is_stored(
    build_client: ClientFactory,
) -> None:
    """The missing zero. Asked once, and the keeper decides."""
    with build_client(env=ENGLISH) as client:
        animal_id = _animal()
        _post(client, f"/animals/{animal_id}/events", {"type": "weight", "grams": "950"})

        asked = _post(client, f"/animals/{animal_id}/events", {"type": "weight", "grams": "9500"})
        card = client.get(asked.headers["location"])

    assert asked.status_code == HTTPStatus.SEE_OTHER
    assert "check=9500" in asked.headers["location"]
    assert len(_events()) == 1
    assert "more than three times" in card.text
    assert "Record it anyway" in card.text


def test_the_questioned_weighing_is_stored_once_the_keeper_says_so(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _animal()
        _post(client, f"/animals/{animal_id}/events", {"type": "weight", "grams": "950"})
        _post(client, f"/animals/{animal_id}/events", {"type": "weight", "grams": "9500"})

        confirmed = _post(
            client,
            f"/animals/{animal_id}/events",
            {"type": "weight", "grams": "9500", "confirm": "1"},
        )

    assert confirmed.status_code == HTTPStatus.SEE_OTHER
    assert "logged=" in confirmed.headers["location"]
    assert [event.payload["grams"] for event in _events()] == [950, 9500]


def test_an_ordinary_weighing_is_never_questioned(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _animal()
        _post(client, f"/animals/{animal_id}/events", {"type": "weight", "grams": "950"})

        response = _post(
            client, f"/animals/{animal_id}/events", {"type": "weight", "grams": "1080"}
        )

    assert "logged=" in response.headers["location"]
    assert len(_events()) == 2


def test_a_weight_outside_the_scale_is_still_refused_rather_than_questioned(
    build_client: ClientFactory,
) -> None:
    """The bounds check comes first; there is nothing to confirm about 40 kg."""
    with build_client(env=ENGLISH) as client:
        animal_id = _animal()
        _post(client, f"/animals/{animal_id}/events", {"type": "weight", "grams": "950"})

        response = _post(
            client,
            f"/animals/{animal_id}/events",
            {"type": "weight", "grams": "40000", "confirm": "1"},
        )

    assert "failed=weight" in response.headers["location"]
    assert len(_events()) == 1
