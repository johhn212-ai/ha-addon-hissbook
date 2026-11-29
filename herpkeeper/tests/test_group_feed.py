"""Feeding everyone in a place or a rack with one form."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from http import HTTPStatus

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import feeders, group_feed
from app.db import session_scope
from app.enums import AnimalStatus, ColonyKind, EnclosureKind, EventType, StockReason
from app.ingress import CSRF_COOKIE
from app.models import (
    Animal,
    Colony,
    Enclosure,
    Event,
    FeederItem,
    FeederSpecies,
    Rack,
    RackColumn,
    Species,
)
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
NOW = datetime(2026, 9, 28, 12, tzinfo=UTC)


def _species(session: Session, code: str) -> Species:
    found = session.scalar(select(Species).where(Species.code == code))
    assert found is not None
    return found


def _place(session: Session, name: str, rack: Rack | None = None, shelf: int = 1) -> Enclosure:
    place = Enclosure(
        name=name,
        kind=EnclosureKind.RACK_BOX if rack else EnclosureKind.TERRARIUM,
        rack_id=rack.id if rack else None,
        shelf=shelf if rack else None,
        column=1 if rack else None,
    )
    session.add(place)
    session.flush()
    return place


def _animal(
    session: Session,
    uid: str,
    code: str,
    place: Enclosure,
    status: AnimalStatus = AnimalStatus.BREEDING,
) -> Animal:
    animal = Animal(
        uid=uid, species_id=_species(session, code).id, enclosure_id=place.id, status=status
    )
    session.add(animal)
    session.flush()
    return animal


def _crickets(session: Session) -> tuple[Colony, FeederItem]:
    feeder = session.scalar(select(FeederSpecies).where(FeederSpecies.code == "blaptica_dubia"))
    assert feeder is not None
    item = session.scalar(
        select(FeederItem).where(FeederItem.species_id == feeder.id, FeederItem.size_code == "m")
    )
    assert item is not None
    colony = Colony(
        name="D",
        kind=ColonyKind.ROACH,
        species_id=feeder.id,
        founded_at=NOW.date() - timedelta(days=100),
        active=True,
    )
    session.add(colony)
    session.flush()
    feeders.record(session, colony, item, 100, StockReason.HARVEST, ts=NOW)
    return colony, item


def test_every_resident_gets_a_feed_of_its_own_off_the_stock(seeded_session: Session) -> None:
    place = _place(seeded_session, "T1")
    dragons = [_animal(seeded_session, f"PV-000{n}", "pogona_vitticeps", place) for n in (1, 2, 3)]
    _animal(seeded_session, "PV-0009", "pogona_vitticeps", place, AnimalStatus.SOLD)
    colony, item = _crickets(seeded_session)

    result = group_feed.feed_all(
        seeded_session,
        [*dragons, seeded_session.scalar(select(Animal).where(Animal.uid == "PV-0009"))],
        {"food_group": "insect_hard", "count": "8"},
        source=f"stock:{item.id}:{colony.id}",
    )

    assert len(result.fed) == 3
    assert {event.animal_id for event in result.fed} == {animal.id for animal in dragons}
    assert all(event.payload["count"] == 8 for event in result.fed)
    assert feeders.colony_quantities(seeded_session, colony.id)[item.id] == 76


def test_an_animal_that_does_not_eat_it_is_left_out_and_the_rest_are_fed(
    seeded_session: Session,
) -> None:
    place = _place(seeded_session, "Mixed")
    dragon = _animal(seeded_session, "PV-0101", "pogona_vitticeps", place)
    python = _animal(seeded_session, "PR-0101", "python_regius", place)

    result = group_feed.feed_all(seeded_session, [python, dragon], {"food_group": "insect_hard"})

    assert [event.animal_id for event in result.fed] == [dragon.id]
    assert [animal.id for animal, _ in result.skipped] == [python.id]
    assert seeded_session.scalar(select(Event).where(Event.animal_id == python.id)) is None


def test_a_rack_is_fed_from_its_page(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            rack = Rack(name="R1", shelf_count=2)
            session.add(rack)
            session.flush()
            session.add(RackColumn(rack_id=rack.id, index=1, width_mm=400))
            session.flush()
            for shelf in (1, 2):
                box = _place(session, f"R1-{shelf}", rack=rack, shelf=shelf)
                _animal(session, f"PR-020{shelf}", "python_regius", box)
            rack_id = rack.id
        page = client.get(f"/housing/racks/{rack_id}")
        assert page.status_code == HTTPStatus.OK
        assert "Feed everyone" in page.text
        token = client.cookies[CSRF_COOKIE]
        response = client.post(
            f"/housing/racks/{rack_id}/feed",
            data={"csrf_token": token, "food_group": "rodent", "outcome": "pending"},
            follow_redirects=False,
        )
        after = client.get(response.headers["location"])

    assert response.status_code == HTTPStatus.SEE_OTHER
    assert "Fed 2 animals." in after.text
    with session_scope() as session:
        feeds = list(session.scalars(select(Event).where(Event.type == EventType.FEED)))
    assert len(feeds) == 2
    assert all(event.payload.get("pending") for event in feeds)


def test_a_terrarium_of_several_offers_the_form_and_a_lone_animal_does_not(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            shared = _place(session, "T1")
            _animal(session, "PV-0301", "pogona_vitticeps", shared)
            _animal(session, "PV-0302", "pogona_vitticeps", shared)
            alone = _place(session, "T2")
            _animal(session, "PR-0301", "python_regius", alone)
            shared_id, alone_id = shared.id, alone.id
        two = client.get(f"/housing/enclosures/{shared_id}").text
        one = client.get(f"/housing/enclosures/{alone_id}").text

    assert "One feed each is written for the 2 animals living here." in two
    assert 'name="count"' in two
    assert "Feed everyone" not in one
