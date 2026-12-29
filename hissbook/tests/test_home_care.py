"""Water and cleaning, the page of a scanned label, and the card in parts."""

from __future__ import annotations

from datetime import date
from http import HTTPStatus

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import events, home_care, tags, upkeep
from app.db import session_scope
from app.enums import EnclosureKind, EventType, MaintenanceKind
from app.ingress import CSRF_COOKIE
from app.models import Animal, Enclosure, Event, MaintenanceItem, MaintenanceLog, Species
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


def _place(session: Session, name: str = "T2") -> Enclosure:
    place = Enclosure(name=name, kind=EnclosureKind.TERRARIUM)
    session.add(place)
    session.flush()
    return place


def _animal(session: Session, uid: str, place: Enclosure | None = None) -> Animal:
    species = session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    animal = Animal(
        uid=uid, name=uid, species_id=species.id, enclosure_id=place.id if place else None
    )
    session.add(animal)
    session.flush()
    return animal


def test_water_belongs_to_the_place_and_not_to_an_animal(seeded_session: Session) -> None:
    place = _place(seeded_session)
    animal = _animal(seeded_session, "PR-0700", place)

    home_care.record(seeded_session, place, EventType.WATER, {})

    seen = home_care.of(seeded_session, place.id)
    assert seen.water is not None
    assert seen.cleaned is None
    with pytest.raises(events.EventError):
        events.record(seeded_session, EventType.WATER, animal=animal)


def test_a_thorough_cleaning_starts_its_countdown_over_and_can_be_taken_back(
    seeded_session: Session,
) -> None:
    place = _place(seeded_session)
    item = MaintenanceItem(
        enclosure_id=place.id, kind=MaintenanceKind.CLEANING, interval_days=30, installed_on=None
    )
    tube = MaintenanceItem(
        enclosure_id=place.id,
        kind=MaintenanceKind.UVB_TUBE,
        interval_days=330,
        installed_on=date(2026, 1, 1),
    )
    seeded_session.add_all([item, tube])
    seeded_session.flush()

    spot = home_care.record(seeded_session, place, EventType.CLEANING, {})
    assert upkeep.logs_for(seeded_session, item.id) == []
    assert spot.payload == {"scope": "spot"}

    full = home_care.record(seeded_session, place, EventType.CLEANING, {"scope": "full"})
    assert len(upkeep.logs_for(seeded_session, item.id)) == 1
    assert upkeep.logs_for(seeded_session, tube.id) == []
    assert item.installed_on is not None

    events.undo(seeded_session, full)
    assert upkeep.logs_for(seeded_session, item.id) == []
    assert item.installed_on is None
    assert tube.installed_on == date(2026, 1, 1)


def test_a_form_cannot_name_the_upkeep_a_cleaning_takes_back(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            place_id = _place(session).id
        client.get("/")
        client.post(
            f"/enclosures/{place_id}/events",
            data={
                "csrf_token": client.cookies[CSRF_COOKIE],
                "type": "cleaning",
                "scope": "spot",
                "upkeep_logs": "1",
            },
        )
        with session_scope() as session:
            written = session.scalar(select(Event).where(Event.enclosure_id == place_id))
            assert written is not None
            assert written.payload == {"scope": "spot"}


def test_every_tap_on_a_scanned_label_comes_back_to_the_label(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            place = _place(session)
            animal = _animal(session, "PR-0701", place)
            animal_id, place_id, tag = animal.id, place.id, tags.tag_id_for(animal)
        page = client.get(f"/tag/{tag}").text
        token = {"csrf_token": client.cookies[CSRF_COOKIE], "tag": tag}
        fed = client.post(
            f"/animals/{animal_id}/events",
            data=token | {"type": "feed", "accepted": "true", "count": "2"},
        )
        water = client.post(f"/enclosures/{place_id}/events", data=token | {"type": "water"})
        with session_scope() as session:
            event_id = session.scalar(select(Event.id).where(Event.type == EventType.WATER))
        undone = client.post(f"/events/{event_id}/undo", data=token)
        with session_scope() as session:
            waters = session.scalar(
                select(func.count()).select_from(Event).where(Event.type == EventType.WATER)
            )

    assert 'name="feeder"' in page
    assert 'name="count"' in page
    assert "Cleaned all through" in page
    for answer in (fed, water, undone):
        assert answer.status_code == HTTPStatus.OK
        assert answer.url.path == f"/tag/{tag}"
    assert "Recorded: Feeding" in fed.text
    assert "Recorded: Water changed" in water.text
    assert "Taken back." in undone.text
    assert waters == 0


def test_the_label_of_a_shared_place_offers_everyone_and_the_place(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            place = _place(session)
            first, _second = (_animal(session, uid, place) for uid in ("PR-0702", "PR-0703"))
            first_id, place_id, tag = first.id, place.id, tags.tag_id_for(place)
            first_tag = tags.tag_id_for(first)
        page = client.get(f"/tag/{tag}").text
        token = {"csrf_token": client.cookies[CSRF_COOKIE], "tag": tag}
        one = client.post(
            f"/animals/{first_id}/events", data=token | {"type": "feed", "accepted": "true"}
        )
        everyone = client.post(
            f"/housing/enclosures/{place_id}/feed", data=token | {"outcome": "taken"}
        )

    assert "Fresh water" in page
    assert f"/tag/{first_tag}" in page
    assert "Feed everyone" in page
    assert one.url.path == everyone.url.path == f"/tag/{tag}"
    assert "Recorded: Feeding" in one.text
    assert "Fed 2 animals." in everyone.text


def test_the_place_shows_and_records_its_water(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            place_id = _place(session).id
        client.get("/")
        page = client.post(
            f"/enclosures/{place_id}/events",
            data={"csrf_token": client.cookies[CSRF_COOKIE], "type": "water"},
        )

    assert page.url.path == f"/housing/enclosures/{place_id}"
    assert "Recorded: Water changed" in page.text
    assert "What was done here lately" in page.text


@pytest.mark.parametrize(
    ("query", "opened"),
    [
        ("", "overview"),
        ("?tab=about", "about"),
        ("?tab=nonsense", "overview"),
        ("?failed=weight&reason=weight", "log"),
        ("?quarantine=dates", "health"),
        ("?sale_error=amount", "sale"),
        ("?mix=365", "overview"),
    ],
)
def test_the_card_opens_the_part_that_is_asked_for(
    build_client: ClientFactory, query: str, opened: str
) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            animal_id = _animal(session, "PR-0704").id
        page = client.get(f"/animals/{animal_id}{query}").text

    shown = [
        name
        for name in ("overview", "log", "health", "care", "about", "photos", "sale")
        if f'data-part="{name}">' in page
    ]
    assert shown == [opened]
    assert f'data-tab="{opened}" aria-current="page"' in page


def test_a_deleted_cleaning_leaves_other_upkeep_alone(seeded_session: Session) -> None:
    place = _place(seeded_session)
    item = MaintenanceItem(enclosure_id=place.id, kind=MaintenanceKind.CLEANING, interval_days=30)
    seeded_session.add(item)
    seeded_session.flush()
    first = home_care.record(seeded_session, place, EventType.CLEANING, {"scope": "full"})
    home_care.record(seeded_session, place, EventType.CLEANING, {"scope": "full"})

    events.remove(seeded_session, first)

    left = seeded_session.scalar(select(func.count()).select_from(MaintenanceLog))
    assert left == 1
    assert item.installed_on is not None
