"""Feeding a round from the overview: a tap per animal, and back to the list."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from http import HTTPStatus

import httpx2
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import overview
from app.db import session_scope
from app.enums import AnimalStatus, EventType
from app.events import record
from app.ingress import CSRF_COOKIE
from app.models import Animal, Event, Species
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


def _python(session: Session, uid: str, name: str | None = None) -> Animal:
    species = session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    animal = Animal(uid=uid, name=name, species_id=species.id, status=AnimalStatus.BREEDING)
    session.add(animal)
    session.flush()
    return animal


def _due(session: Session, uid: str, name: str | None = None) -> int:
    animal = _python(session, uid, name)
    record(
        session,
        EventType.FEED,
        animal=animal,
        payload={"accepted": True},
        ts=datetime.now(UTC) - timedelta(days=30),
    )
    return animal.id


def _token(client: httpx2.Client) -> str:
    client.get("/")
    return client.cookies[CSRF_COOKIE]


def _tap(client: httpx2.Client, animal_id: int, *, accepted: bool) -> httpx2.Response:
    return client.post(
        f"/animals/{animal_id}/events",
        data={
            "csrf_token": _token(client),
            "type": "feed",
            "accepted": "true" if accepted else "false",
            "back": "overview",
        },
        follow_redirects=False,
    )


def test_the_list_offers_fed_and_refused_on_every_row(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            _due(session, "FR-0001")
        page = client.get("/")

    assert 'id="feed"' in page.text
    assert page.text.count('name="back" value="overview"') >= 2
    assert ">Refused</button>" in page.text


def test_a_feed_tapped_on_the_overview_comes_back_to_it(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            animal_id = _due(session, "FR-0002", "Nala")
        response = _tap(client, animal_id, accepted=True)
        page = client.get(response.headers["location"])

    assert response.status_code == HTTPStatus.SEE_OTHER
    assert response.headers["location"].startswith("/?logged=")
    assert response.headers["location"].endswith("#feed")
    assert "Fed: Nala" in page.text
    assert "Take it back" in page.text
    # Fed today, it is no longer on the list of those due.
    assert (
        "FR-0002"
        not in page.text.split('id="feed"')[1].split("</section>")[0].split("Take it back")[1]
    )


def test_a_refusal_tapped_on_the_overview_says_so(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            animal_id = _due(session, "FR-0003")
        response = _tap(client, animal_id, accepted=False)
        page = client.get(response.headers["location"])

    assert "Refused: FR-0003" in page.text


def test_a_feed_taken_back_on_the_overview_is_gone(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            animal_id = _due(session, "FR-0004")
        logged = _tap(client, animal_id, accepted=True).headers["location"]
        event_id = int(logged.split("logged=")[1].split("#")[0])
        response = client.post(
            f"/events/{event_id}/undo",
            data={"csrf_token": _token(client), "back": "overview"},
            follow_redirects=False,
        )
        page = client.get(response.headers["location"])

    assert response.headers["location"] == "/?undone=1#feed"
    assert "Taken back." in page.text
    with session_scope() as session:
        assert session.get(Event, event_id) is None


def test_a_feed_from_the_animal_page_still_goes_back_there(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            animal_id = _due(session, "FR-0005")
        response = client.post(
            f"/animals/{animal_id}/events",
            data={"csrf_token": _token(client), "type": "feed", "accepted": "true"},
            follow_redirects=False,
        )

    assert response.headers["location"].startswith(f"/animals/{animal_id}?logged=")


def test_only_a_recent_feed_is_offered_back(seeded_session: Session) -> None:
    animal = _python(seeded_session, "FR-0006")
    fresh = record(seeded_session, EventType.FEED, animal=animal, payload={"accepted": False})
    old = record(
        seeded_session,
        EventType.FEED,
        animal=animal,
        payload={"accepted": True},
        ts=datetime.now(UTC) - timedelta(hours=2),
    )
    weight = record(seeded_session, EventType.WEIGHT, animal=animal, payload={"grams": 900})

    found = overview.just_fed(seeded_session, str(fresh.id))

    assert found is not None
    assert found.taken is False
    assert overview.just_fed(seeded_session, str(old.id)) is None
    assert overview.just_fed(seeded_session, str(weight.id)) is None
    assert overview.just_fed(seeded_session, "²") is None
    assert overview.just_fed(seeded_session, None) is None


def test_prey_left_in_overnight_is_confirmed_from_the_overview(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            animal_id = _due(session, "FR-0090", "Bubu")
        offered = client.post(
            f"/animals/{animal_id}/events",
            data={
                "csrf_token": _token(client),
                "type": "feed",
                "pending": "true",
                "back": "overview",
            },
            follow_redirects=False,
        )
        page = client.get(offered.headers["location"]).text
        assert "Offered: Bubu" in page
        assert "Waiting to be confirmed" in page
        rows = (
            page[page.index('class="timeline full"') :] if 'class="timeline full"' in page else ""
        )
        assert "FR-0090" not in rows
        with session_scope() as session:
            event = session.scalars(
                select(Event).where(Event.animal_id == animal_id).order_by(Event.id.desc())
            ).first()
            assert event is not None
            event_id = event.id

        confirmed = client.post(
            f"/events/{event_id}/confirm",
            data={"csrf_token": _token(client), "outcome": "taken", "back": "overview"},
            follow_redirects=False,
        )
        after = client.get(confirmed.headers["location"]).text

    assert confirmed.status_code == HTTPStatus.SEE_OTHER
    assert "Feed confirmed." in after
    assert "Waiting to be confirmed" not in after
    with session_scope() as session:
        stored = session.get(Event, event_id)
        assert stored is not None
        assert stored.payload["accepted"] is True
        assert "pending" not in stored.payload
