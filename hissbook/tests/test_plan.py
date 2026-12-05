"""The feed plan against a hand count.

Synthetic animals, a synthetic colony and a fixed day, so the fortnight and the
ages of the litters are the same whenever the tests run. The expected numbers
are worked out by hand in each test's comments.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import events as log
from app import feeders, plan, reminders
from app.enums import AnimalStatus, ColonyKind, EventType
from app.models import Animal, Colony, FeederItem, FeederSpecies, Litter, Species
from tests.conftest import ClientFactory

TODAY = date(2026, 10, 12)
ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


def _species(session: Session, code: str) -> Species:
    found = session.scalar(select(Species).where(Species.code == code))
    assert found is not None
    return found


def _mastomys(session: Session) -> FeederSpecies:
    found = session.scalar(select(FeederSpecies).where(FeederSpecies.code == "mastomys_natalensis"))
    assert found is not None
    return found


def _sizes(session: Session) -> dict[str, FeederItem]:
    return {item.size_code: item for item in feeders.items_of(session, _mastomys(session).id)}


def _weights(session: Session, grams: dict[str, int]) -> None:
    """Give the sizes the typical weights the test counts with."""
    for code, item in _sizes(session).items():
        item.unit_weight_g = Decimal(grams[code])
    session.flush()


def _colony(session: Session) -> Colony:
    colony = Colony(
        name="A",
        kind=ColonyKind.RODENT_GROWOUT,
        species_id=_mastomys(session).id,
        founded_at=TODAY - timedelta(days=300),
        active=True,
    )
    session.add(colony)
    session.flush()
    return colony


def _litter(session: Session, colony: Colony, days_old: int, born: int) -> Litter:
    litter = Litter(
        colony_id=colony.id, born_date=TODAY - timedelta(days=days_old), count_born=born
    )
    session.add(litter)
    session.flush()
    return litter


def _python(session: Session, uid: str, grams: int | None, fed_days_ago: int | None) -> Animal:
    species = _species(session, "python_regius")
    animal = Animal(uid=uid, species_id=species.id, status=AnimalStatus.BREEDING)
    session.add(animal)
    session.flush()
    moment = datetime(TODAY.year, TODAY.month, TODAY.day, 12, tzinfo=UTC)
    if grams is not None:
        log.record(
            session,
            EventType.WEIGHT,
            animal=animal,
            payload={"grams": str(grams)},
            ts=moment - timedelta(days=30),
        )
    if fed_days_ago is not None:
        log.record(
            session,
            EventType.FEED,
            animal=animal,
            payload={"accepted": "true", "food_group": "rodent", "count": "1"},
            ts=moment - timedelta(days=fed_days_ago),
        )
    return animal


# Typical weights for the five mastomys sizes, invented for the test.
GRAMS = {"pinky": 2, "fuzzy": 5, "hopper": 10, "weaned": 20, "adult": 40}


@pytest.mark.parametrize(
    ("weight", "percent", "expected"),
    [
        # 10 % of 200 g is 20 g: weaned exactly.
        (200, 10, "weaned"),
        # 10 % of 70 g is 7 g: fuzzy (5) and hopper (10) are 2 and 3 away.
        (70, 10, "fuzzy"),
        # 10 % of 75 g is 7.5 g: a tie between fuzzy and hopper goes to the smaller.
        (75, 10, "fuzzy"),
        # 15 % of 2000 g is 300 g: nothing is that big, the largest is nearest.
        (2000, 15, "adult"),
    ],
)
def test_the_size_is_the_one_nearest_the_rule(
    seeded_session: Session, weight: int, percent: int, expected: str
) -> None:
    _weights(seeded_session, GRAMS)
    sizes = feeders.items_of(seeded_session, _mastomys(seeded_session).id)

    chosen = plan.size_for_weight(sizes, weight, percent)

    assert chosen is not None
    assert chosen.size_code == expected


def test_sizes_without_a_typical_weight_give_no_size(seeded_session: Session) -> None:
    sizes = feeders.items_of(seeded_session, _mastomys(seeded_session).id)
    for item in sizes:
        item.unit_weight_g = None

    assert plan.size_for_weight(sizes, 500, 10) is None


def test_demand_matches_a_hand_count(seeded_session: Session) -> None:
    _weights(seeded_session, GRAMS)
    # The ball python's adult interval in the shipped catalogue.
    interval = _species(seeded_session, "python_regius").feed_interval_adult_days
    # Fed 3 days ago: next due in interval - 3 days, then every interval.
    _python(seeded_session, "T-0001", grams=200, fed_days_ago=3)
    # Never fed: due today, then every interval.
    _python(seeded_session, "T-0002", grams=200, fed_days_ago=None)

    result = plan.build(seeded_session, TODAY, percent=10)

    def count(first: int) -> tuple[int, int]:
        days = range(first, plan.HORIZON_DAYS, interval)
        return sum(1 for day in days if day < plan.WEEK_DAYS), len(days)

    week_a, fortnight_a = count(max(interval - 3, 0))
    week_b, fortnight_b = count(0)
    (weaned,) = result.sizes
    assert weaned.item.size_code == "weaned"
    assert weaned.week == week_a + week_b
    assert weaned.fortnight == fortnight_a + fortnight_b


def test_a_litter_that_grows_into_the_size_covers_the_feed(seeded_session: Session) -> None:
    _weights(seeded_session, GRAMS)
    colony = _colony(seeded_session)
    sizes = _sizes(seeded_session)
    weaned_from = sizes["weaned"].age_from_days
    assert weaned_from is not None
    # Two days short of weaned today, so weaned from the third day of the plan.
    _litter(seeded_session, colony, days_old=weaned_from - 2, born=10)
    interval = _species(seeded_session, "python_regius").feed_interval_adult_days
    # Due on the third day of the plan exactly.
    _python(seeded_session, "T-0001", grams=200, fed_days_ago=interval - 2)

    result = plan.build(seeded_session, TODAY, percent=10)

    (weaned,) = result.sizes
    # Nothing is weaned today, but the litter is by the day it is wanted.
    assert weaned.have == 0
    assert not weaned.short
    assert weaned.missing == 0


def test_a_shortfall_is_the_first_day_nothing_is_left(seeded_session: Session) -> None:
    _weights(seeded_session, GRAMS)
    colony = _colony(seeded_session)
    sizes = _sizes(seeded_session)
    adult_from = sizes["adult"].age_from_days
    assert adult_from is not None
    # One adult left in the room, and adults stay adults.
    _litter(seeded_session, colony, days_old=adult_from + 30, born=1)
    # 10 % of 400 g is 40 g: adult. Two pythons due today.
    _python(seeded_session, "T-0001", grams=400, fed_days_ago=None)
    _python(seeded_session, "T-0002", grams=400, fed_days_ago=None)

    result = plan.build(seeded_session, TODAY, percent=10)

    (adult,) = result.sizes
    assert adult.have == 1
    assert adult.short_on == TODAY
    assert adult.missing == adult.fortnight - 1
    assert result.shortfalls == [adult]


def test_an_animal_never_weighed_is_listed_without_a_size(seeded_session: Session) -> None:
    _weights(seeded_session, GRAMS)
    animal = _python(seeded_session, "T-0001", grams=None, fed_days_ago=None)

    result = plan.build(seeded_session, TODAY, percent=10)

    assert [need.animal.id for need in result.unsized] == [animal.id]
    assert result.sizes == []


def test_a_tortoise_is_not_in_the_plan(seeded_session: Session) -> None:
    species = _species(seeded_session, "testudo_hermanni")
    seeded_session.add(Animal(uid="T-0009", species_id=species.id))
    seeded_session.flush()

    assert plan.build(seeded_session, TODAY, percent=10).needs == []


def test_the_plan_screen(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        page = client.get("/feeders/plan")

    assert page.status_code == 200
    assert "Feed plan" in page.text


def test_a_shortfall_in_the_fortnight_is_a_reminder(seeded_session: Session) -> None:
    _weights(seeded_session, GRAMS)
    _python(seeded_session, "T-0001", grams=400, fed_days_ago=None)
    moment = datetime(TODAY.year, TODAY.month, TODAY.day, 9, tzinfo=UTC)

    notices = [
        notice
        for notice in reminders.gather(seeded_session, moment)
        if notice.topic is reminders.Topic.PLAN
    ]

    adult = _sizes(seeded_session)["adult"]
    assert [notice.key for notice in notices] == [f"plan:{adult.id}:{TODAY.isoformat()}"]
    assert notices[0].route == "feeders_plan"


def test_the_plan_counts_the_last_feed_in_local_days(
    seeded_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Half past midnight in Prague is the next day's feed here too, as on the overview."""
    from app.settings import get_settings

    monkeypatch.setenv("HERPKEEPER_TIMEZONE", "Europe/Prague")
    get_settings.cache_clear()
    animal = _python(seeded_session, "PR-7301", grams=None, fed_days_ago=None)
    # 22:30 UTC on 5 October is 00:30 on the 6th in Prague.
    log.record(
        seeded_session,
        EventType.FEED,
        animal=animal,
        payload={"accepted": "true", "food_group": "rodent", "count": "1"},
        ts=datetime(2026, 10, 5, 22, 30, tzinfo=UTC),
    )

    need = next(item for item in plan.needs(seeded_session, TODAY) if item.animal.id == animal.id)

    # Fed on the 6th locally, every 14 days: next due on the 20th, not the 19th.
    assert need.days[0] == date(2026, 10, 20)
    get_settings.cache_clear()
