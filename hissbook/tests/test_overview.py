"""The first screen: what needs doing, what is wrong, what is safe.

The interesting cases are the ones where a figure cannot be worked out. An
animal that has never been fed is not overdue, it is unknown; a species with no
interval cannot make anything due; a sold animal is due nothing at all. Each of
those has to be its own answer rather than a zero folded into a count.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import overview
from app.enums import (
    AnimalStatus,
    EnclosureKind,
    EntityRole,
    EntityScope,
    EventType,
    Season,
)
from app.events import record
from app.models import Animal, ClimateTarget, Enclosure, EntityBinding, Species
from tests.conftest import ClientFactory
from tests.test_readings import Fixed

TODAY = date(2026, 9, 28)
NOW = datetime(2026, 9, 28, 9, tzinfo=UTC)


def _ball_python(session: Session) -> Species:
    species = session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    return species


def _animal(session: Session, uid: str, status: AnimalStatus = AnimalStatus.BREEDING) -> Animal:
    animal = Animal(uid=uid, species_id=_ball_python(session).id, status=status)
    session.add(animal)
    session.flush()
    return animal


def _fed(session: Session, animal: Animal, days_ago: int, accepted: bool = True) -> None:
    record(
        session,
        EventType.FEED,
        animal=animal,
        payload={"accepted": accepted},
        ts=NOW - timedelta(days=days_ago),
    )


def test_an_animal_fed_longer_ago_than_its_interval_is_due(seeded_session: Session) -> None:
    animal = _animal(seeded_session, "PR-9001")
    _fed(seeded_session, animal, days_ago=15)

    due, never = overview.feeding_due(seeded_session, TODAY)

    assert [item.animal.uid for item in due] == ["PR-9001"]
    assert never == []
    assert due[0].interval_days == 14
    assert due[0].overdue_days(TODAY) == 1


def test_an_animal_fed_yesterday_is_not_due(seeded_session: Session) -> None:
    animal = _animal(seeded_session, "PR-9002")
    _fed(seeded_session, animal, days_ago=1)

    due, _ = overview.feeding_due(seeded_session, TODAY)

    assert due == []


def test_a_refusal_does_not_count_as_a_feeding(seeded_session: Session) -> None:
    """An animal that turned its food down two days ago is still due."""
    animal = _animal(seeded_session, "PR-9003")
    _fed(seeded_session, animal, days_ago=20)
    _fed(seeded_session, animal, days_ago=2, accepted=False)

    due, _ = overview.feeding_due(seeded_session, TODAY)

    assert [item.animal.uid for item in due] == ["PR-9003"]


def test_a_juvenile_is_due_on_the_shorter_interval(seeded_session: Session) -> None:
    grown = _animal(seeded_session, "PR-9004")
    young = _animal(seeded_session, "PR-9005", status=AnimalStatus.JUVENILE)
    _fed(seeded_session, grown, days_ago=8)
    _fed(seeded_session, young, days_ago=8)

    due, _ = overview.feeding_due(seeded_session, TODAY)

    assert [item.animal.uid for item in due] == ["PR-9005"]
    assert due[0].interval_days == 7


def test_an_animal_never_fed_is_its_own_answer(seeded_session: Session) -> None:
    _animal(seeded_session, "PR-9006")

    due, never = overview.feeding_due(seeded_session, TODAY)

    assert due == []
    assert [item.animal.uid for item in never] == ["PR-9006"]
    assert never[0].due_on is None
    assert never[0].overdue_days(TODAY) == 0


def test_a_sold_or_dead_animal_is_due_nothing(seeded_session: Session) -> None:
    sold = _animal(seeded_session, "PR-9007", status=AnimalStatus.SOLD)
    dead = _animal(seeded_session, "PR-9008", status=AnimalStatus.DECEASED)
    _fed(seeded_session, sold, days_ago=90)
    _fed(seeded_session, dead, days_ago=90)

    due, never = overview.feeding_due(seeded_session, TODAY)

    assert due == []
    assert never == []


def test_a_removed_animal_is_not_on_the_list(seeded_session: Session) -> None:
    animal = _animal(seeded_session, "PR-9009")
    _fed(seeded_session, animal, days_ago=30)
    animal.deleted_at = NOW
    seeded_session.flush()

    due, never = overview.feeding_due(seeded_session, TODAY)

    assert due == []
    assert never == []


def test_the_longest_overdue_comes_first(seeded_session: Session) -> None:
    for uid, days in (("PR-9010", 16), ("PR-9011", 40), ("PR-9012", 15)):
        _fed(seeded_session, _animal(seeded_session, uid), days_ago=days)

    due, _ = overview.feeding_due(seeded_session, TODAY)

    assert [item.animal.uid for item in due] == ["PR-9011", "PR-9010", "PR-9012"]


def test_a_place_reading_out_of_range_is_listed(seeded_session: Session) -> None:
    place = Enclosure(name="T1", kind=EnclosureKind.TERRARIUM)
    seeded_session.add(place)
    seeded_session.flush()
    seeded_session.add(
        EntityBinding(
            enclosure_id=place.id,
            scope=EntityScope.ENCLOSURE,
            role=EntityRole.TEMP_WARM,
            entity_id="sensor.warm",
        )
    )
    seeded_session.add(
        ClimateTarget(
            enclosure_id=place.id,
            role=EntityRole.TEMP_WARM,
            season=Season.YEAR_ROUND,
            day_min_tenths=310,
            day_max_tenths=325,
        )
    )
    seeded_session.flush()

    wrong = overview.out_of_range(seeded_session, client=Fixed({"sensor.warm": "41.0"}))

    assert [item.enclosure.name for item in wrong] == ["T1"]
    assert wrong[0].reading.verdict == "high"


def test_nothing_is_reported_wrong_before_home_assistant_answers(
    seeded_session: Session,
) -> None:
    """Silence from Home Assistant is not an alarm."""
    from app.ha_client import HomeAssistant

    never_asked = HomeAssistant(url="http://ha.invalid", token="")

    assert overview.out_of_range(seeded_session, client=never_asked) == []


def test_the_screen_says_what_is_due_and_what_is_safe(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        page = client.get("/")

    assert page.status_code == 200
    assert "Overview" in page.text
    assert "Nothing is due today." in page.text
    assert "Nothing has been backed up yet." in page.text


def test_the_screen_offers_to_record_a_feeding_where_it_is_due(
    build_client: ClientFactory,
) -> None:
    from app.db import session_scope

    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            animal = _animal(session, "PR-9100")
            _fed(session, animal, days_ago=30)

        page = client.get("/")

    assert "PR-9100" in page.text
    assert "days late" in page.text
    assert "/events" in page.text
