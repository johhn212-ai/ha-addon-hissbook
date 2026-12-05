"""A feed that takes what it fed off the stock, in the same transaction.

Everything here is synthetic: invented colonies, invented litters, invented
animals. The dates are fixed so a litter's size does not depend on the day the
tests happen to run.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import diet, feeders, feeding
from app import events as log
from app.db import session_scope
from app.enums import ColonyKind, EventType, PreyState, StockReason
from app.events import REASON_NOT_BACK, REASON_SOURCE, EventError
from app.migrate import upgrade_to_head
from app.models import (
    Animal,
    Colony,
    Event,
    FeederItem,
    FeederSpecies,
    Litter,
    Species,
    StockMovement,
)
from app.overview import feeder_stock
from app.seeding import load_seed

NOW = datetime(2026, 9, 28, 12, tzinfo=UTC)
TODAY = NOW.date()


def _species(session: Session, code: str) -> Species:
    found = session.scalar(select(Species).where(Species.code == code))
    assert found is not None
    return found


def _animal(session: Session, code: str, uid: str = "T-0001") -> tuple[Animal, Species]:
    species = _species(session, code)
    animal = Animal(uid=uid, name="Test", species_id=species.id)
    session.add(animal)
    session.flush()
    return animal, species


def _size(session: Session, feeder_code: str, size_code: str) -> FeederItem:
    feeder = session.scalar(select(FeederSpecies).where(FeederSpecies.code == feeder_code))
    assert feeder is not None
    item = session.scalar(
        select(FeederItem).where(
            FeederItem.species_id == feeder.id, FeederItem.size_code == size_code
        )
    )
    assert item is not None
    return item


def _colony(session: Session, feeder_code: str, kind: ColonyKind, name: str = "A") -> Colony:
    feeder = session.scalar(select(FeederSpecies).where(FeederSpecies.code == feeder_code))
    assert feeder is not None
    colony = Colony(
        name=name,
        kind=kind,
        species_id=feeder.id,
        founded_at=TODAY - timedelta(days=200),
        active=True,
    )
    session.add(colony)
    session.flush()
    return colony


def _litter(session: Session, colony: Colony, days_old: int, born: int = 7) -> Litter:
    return feeders.add_litter(session, colony, TODAY - timedelta(days=days_old), born)


def _remaining(session: Session, colony: Colony, litter: Litter) -> int:
    return next(
        entry.remaining
        for entry in feeders.litters_of(session, colony.id, None, TODAY, include_spent=True)
        if entry.litter.id == litter.id
    )


def _dubia_bin(session: Session, harvested: int = 100) -> tuple[Colony, FeederItem]:
    colony = _colony(session, "blaptica_dubia", ColonyKind.ROACH, "D")
    medium = _size(session, "blaptica_dubia", "m")
    feeders.record(session, colony, medium, harvested, StockReason.HARVEST, ts=NOW)
    return colony, medium


def test_a_feed_from_a_litter_takes_it_off_that_litter(seeded_session: Session) -> None:
    animal, species = _animal(seeded_session, "python_regius")
    colony = _colony(seeded_session, "mastomys_natalensis", ColonyKind.RODENT_GROWOUT)
    litter = _litter(seeded_session, colony, days_old=16)

    event = feeding.feed(
        seeded_session,
        animal,
        species,
        {"accepted": "true", "count": "2"},
        source=f"litter:{litter.id}",
        now=NOW,
    )

    hopper = _size(seeded_session, "mastomys_natalensis", "hopper")
    moved = seeded_session.scalar(select(StockMovement).where(StockMovement.event_id == event.id))
    assert moved is not None
    assert (moved.delta, moved.reason) == (-2, StockReason.FEED)
    assert (moved.litter_id, moved.feeder_item_id, moved.colony_id) == (
        litter.id,
        hopper.id,
        colony.id,
    )
    assert event.payload["feeder_item_id"] == hopper.id
    assert event.payload["colony_id"] == colony.id
    assert event.payload["litter_id"] == litter.id
    assert _remaining(seeded_session, colony, litter) == 5


def test_a_size_other_than_the_litters_is_refused(seeded_session: Session) -> None:
    animal, species = _animal(seeded_session, "python_regius")
    colony = _colony(seeded_session, "mastomys_natalensis", ColonyKind.RODENT_GROWOUT)
    litter = _litter(seeded_session, colony, days_old=16)
    pinky = _size(seeded_session, "mastomys_natalensis", "pinky")

    with pytest.raises(EventError) as refused:
        feeding.feed(
            seeded_session,
            animal,
            species,
            {"feeder_item_id": str(pinky.id)},
            source=f"litter:{litter.id}",
            now=NOW,
        )

    assert refused.value.reason == REASON_SOURCE
    assert seeded_session.scalar(select(func.count()).select_from(Event)) == 0


def test_a_feed_from_a_bin_takes_it_off_that_size_in_that_bin(seeded_session: Session) -> None:
    animal, species = _animal(seeded_session, "pogona_vitticeps")
    colony, medium = _dubia_bin(seeded_session)

    feeding.feed(
        seeded_session,
        animal,
        species,
        {"food_group": "insect_hard", "count": "15", "dusted": ["calcium"]},
        source=f"stock:{medium.id}:{colony.id}",
        now=NOW,
    )

    assert feeders.colony_quantities(seeded_session, colony.id)[medium.id] == 85
    feeder = seeded_session.get(FeederSpecies, colony.species_id)
    assert feeder is not None
    sizes = {size.item.id: size.quantity for size in feeders.stock_of(seeded_session, feeder).sizes}
    assert sizes[medium.id] == 85


@pytest.mark.parametrize(
    "shape",
    ["rodent-by-size", "closed", "other-species", "nonsense", "missing-litter"],
)
def test_a_source_that_cannot_be_fed_from_is_refused(seeded_session: Session, shape: str) -> None:
    animal, species = _animal(seeded_session, "python_regius")
    mice = _colony(seeded_session, "mastomys_natalensis", ColonyKind.RODENT_GROWOUT)
    litter = _litter(seeded_session, mice, days_old=16)
    crickets = _colony(seeded_session, "cricket", ColonyKind.CRICKET_STORAGE, "C")
    hopper = _size(seeded_session, "mastomys_natalensis", "hopper")
    roach = _size(seeded_session, "blaptica_dubia", "m")
    if shape == "closed":
        mice.active = False
        seeded_session.flush()
    source = {
        # A rodent comes off a litter, never off a size on its own.
        "rodent-by-size": f"stock:{hopper.id}:{mice.id}",
        "closed": f"litter:{litter.id}",
        "other-species": f"stock:{roach.id}:{crickets.id}",
        "nonsense": "colony:1",
        "missing-litter": "litter:99999",
    }[shape]

    with pytest.raises(EventError) as refused:
        feeding.feed(seeded_session, animal, species, {}, source=source, now=NOW)

    assert refused.value.reason == REASON_SOURCE


def test_food_from_elsewhere_takes_nothing_off_anything(seeded_session: Session) -> None:
    animal, species = _animal(seeded_session, "python_regius")
    hopper = _size(seeded_session, "mastomys_natalensis", "hopper")

    event = feeding.feed(
        seeded_session, animal, species, {"accepted": "true"}, source=f"item:{hopper.id}", now=NOW
    )

    assert event.payload["feeder_item_id"] == hopper.id
    assert "colony_id" not in event.payload
    assert seeded_session.scalar(select(func.count()).select_from(StockMovement)) == 0


def test_the_diet_still_decides_what_a_source_may_feed(seeded_session: Session) -> None:
    tortoise, species = _animal(seeded_session, "testudo_hermanni")
    colony = _colony(seeded_session, "mastomys_natalensis", ColonyKind.RODENT_GROWOUT)
    litter = _litter(seeded_session, colony, days_old=16)

    with pytest.raises(EventError) as refused:
        feeding.feed(seeded_session, tortoise, species, {}, source=f"litter:{litter.id}", now=NOW)

    assert refused.value.reason == "diet"


def test_a_feed_is_not_refused_for_running_short(seeded_session: Session) -> None:
    """The stock is an estimate; refusing the feed would only lose the record."""
    animal, species = _animal(seeded_session, "pogona_vitticeps")
    colony, medium = _dubia_bin(seeded_session, harvested=5)

    feeding.feed(
        seeded_session,
        animal,
        species,
        {"food_group": "insect_hard", "count": "15"},
        source=f"stock:{medium.id}:{colony.id}",
        now=NOW,
    )

    blocks, short = feeder_stock(seeded_session, TODAY)
    assert feeders.colony_quantities(seeded_session, colony.id)[medium.id] == -10
    assert [(entry.size.item.id, entry.size.negative) for entry in short] == [(medium.id, True)]
    assert [block.species.code for block in blocks] == ["blaptica_dubia"]


def test_a_size_below_its_threshold_is_running_low(seeded_session: Session) -> None:
    _, medium = _dubia_bin(seeded_session, harvested=30)
    medium.min_stock = 50
    seeded_session.flush()

    _blocks, short = feeder_stock(seeded_session, TODAY)

    assert [(entry.size.item.id, entry.size.low) for entry in short] == [(medium.id, True)]


def test_nothing_is_reported_while_no_colony_is_kept(seeded_session: Session) -> None:
    assert feeder_stock(seeded_session, TODAY) == ([], [])


def test_the_feed_and_its_movement_are_stored_together_or_not_at_all(
    isolated_database: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
        animal, _ = _animal(session, "python_regius")
        colony = _colony(session, "mastomys_natalensis", ColonyKind.RODENT_GROWOUT)
        litter = _litter(session, colony, days_old=16)
        animal_id, litter_id = animal.id, litter.id

    def fail(*_args: object, **_kwargs: object) -> StockMovement:
        message = "the disk is full"
        raise OSError(message)

    monkeypatch.setattr(feeding.feeders, "record", fail)
    with pytest.raises(OSError, match="disk is full"), session_scope() as session:
        animal = session.get(Animal, animal_id)
        assert animal is not None
        feeding.feed(
            session,
            animal,
            _species(session, "python_regius"),
            {"accepted": "true"},
            source=f"litter:{litter_id}",
            now=NOW,
        )

    with session_scope() as session:
        assert session.scalar(select(func.count()).select_from(Event)) == 0
        assert session.scalar(select(func.count()).select_from(StockMovement)) == 0


def test_taking_a_feed_back_gives_the_stock_back(seeded_session: Session) -> None:
    animal, species = _animal(seeded_session, "python_regius")
    colony = _colony(seeded_session, "mastomys_natalensis", ColonyKind.RODENT_GROWOUT)
    litter = _litter(seeded_session, colony, days_old=16)
    event = feeding.feed(seeded_session, animal, species, {}, source=f"litter:{litter.id}", now=NOW)

    log.undo(seeded_session, event, now=NOW + timedelta(minutes=2))

    assert _remaining(seeded_session, colony, litter) == 7
    assert seeded_session.scalar(select(func.count()).select_from(StockMovement)) == 0


def test_removing_a_feed_later_gives_the_stock_back(seeded_session: Session) -> None:
    animal, species = _animal(seeded_session, "pogona_vitticeps")
    colony, medium = _dubia_bin(seeded_session)
    event = feeding.feed(
        seeded_session,
        animal,
        species,
        {"food_group": "insect_hard", "count": "20"},
        source=f"stock:{medium.id}:{colony.id}",
        now=NOW,
    )

    log.remove(seeded_session, event)

    assert feeders.colony_quantities(seeded_session, colony.id)[medium.id] == 100


def test_refused_live_prey_is_put_back_once(seeded_session: Session) -> None:
    animal, species = _animal(seeded_session, "python_regius")
    colony = _colony(seeded_session, "mastomys_natalensis", ColonyKind.RODENT_GROWOUT)
    litter = _litter(seeded_session, colony, days_old=16)
    event = feeding.feed(
        seeded_session,
        animal,
        species,
        {"accepted": "false", "prey_state": "live"},
        source=f"litter:{litter.id}",
        now=NOW,
    )
    assert _remaining(seeded_session, colony, litter) == 6
    assert feeding.returnable(seeded_session, [event]) == {event.id}

    back = feeding.put_back(seeded_session, event)

    assert (back.delta, back.reason, back.litter_id) == (1, StockReason.RETURN, litter.id)
    assert _remaining(seeded_session, colony, litter) == 7
    assert feeding.returnable(seeded_session, [event]) == set()
    assert feeding.put_back_ids(seeded_session, [event]) == {event.id}
    with pytest.raises(EventError) as twice:
        feeding.put_back(seeded_session, event)
    assert twice.value.reason == REASON_NOT_BACK


@pytest.mark.parametrize(
    "given",
    [
        # Thawed prey that was refused is thrown away, not put back.
        {"accepted": "false", "prey_state": "frozen_thawed"},
        # Prey that was eaten is not in the box any more.
        {"accepted": "true", "prey_state": "live"},
    ],
)
def test_only_refused_live_prey_can_be_put_back(
    seeded_session: Session, given: dict[str, str]
) -> None:
    animal, species = _animal(seeded_session, "python_regius")
    colony = _colony(seeded_session, "mastomys_natalensis", ColonyKind.RODENT_GROWOUT)
    litter = _litter(seeded_session, colony, days_old=16)
    event = feeding.feed(
        seeded_session, animal, species, given, source=f"litter:{litter.id}", now=NOW
    )

    with pytest.raises(EventError) as refused:
        feeding.put_back(seeded_session, event)

    assert refused.value.reason == REASON_NOT_BACK
    assert feeding.returnable(seeded_session, [event]) == set()


def test_a_refusal_not_taken_from_stock_cannot_be_put_back(seeded_session: Session) -> None:
    animal, species = _animal(seeded_session, "python_regius")
    event = feeding.feed(
        seeded_session, animal, species, {"accepted": "false", "prey_state": "live"}, now=NOW
    )

    with pytest.raises(EventError):
        feeding.put_back(seeded_session, event)


def test_the_usual_prey_state_is_the_last_one_recorded(seeded_session: Session) -> None:
    animal, species = _animal(seeded_session, "python_regius")
    other, _ = _animal(seeded_session, "python_regius", uid="T-0002")
    assert diet.usual_prey_state(seeded_session, animal.id) is None

    for days, state in ((21, "frozen_thawed"), (14, "prekilled"), (7, "live")):
        feeding.feed(
            seeded_session,
            animal,
            species,
            {"accepted": "false" if state == "live" else "true", "prey_state": state},
            now=NOW - timedelta(days=days),
        )
    feeding.feed(
        seeded_session, other, species, {"accepted": "true", "prey_state": "prekilled"}, now=NOW
    )
    # A feed that says nothing about the prey does not wipe what the others said.
    log.record(
        seeded_session,
        EventType.FEED,
        animal=animal,
        payload={"accepted": "true", "prey": "a synthetic snack"},
        ts=NOW,
    )

    assert diet.usual_prey_state(seeded_session, animal.id) is PreyState.LIVE
    assert diet.usual_prey_state(seeded_session, other.id) is PreyState.PREKILLED


def test_one_tap_feeds_the_way_the_animal_was_last_fed(seeded_session: Session) -> None:
    animal, species = _animal(seeded_session, "python_regius")
    first = feeding.feed(seeded_session, animal, species, {"accepted": "true"}, now=NOW)
    feeding.feed(
        seeded_session,
        animal,
        species,
        {"accepted": "true", "prey_state": "live"},
        now=NOW + timedelta(days=7),
    )

    tapped = feeding.feed(
        seeded_session, animal, species, {"accepted": "true"}, now=NOW + timedelta(days=14)
    )

    assert "prey_state" not in first.payload
    assert tapped.payload["prey_state"] == "live"


def test_the_form_offers_what_is_left_of_what_the_species_eats(seeded_session: Session) -> None:
    mice = _colony(seeded_session, "mastomys_natalensis", ColonyKind.RODENT_GROWOUT)
    live = _litter(seeded_session, mice, days_old=16)
    spent = _litter(seeded_session, mice, days_old=30, born=2)
    weaned = _size(seeded_session, "mastomys_natalensis", "weaned")
    feeders.record(seeded_session, mice, weaned, -2, StockReason.CULL, litter=spent, ts=NOW)
    dubia, medium = _dubia_bin(seeded_session)

    def offered(code: str) -> dict[str, list[str]]:
        menu = diet.menu_for(seeded_session, _species(seeded_session, code))
        return {
            block.species.code: [source.value for source in block.stock]
            for block in feeding.offered(seeded_session, menu, TODAY)
        }

    assert offered("python_regius") == {"mastomys_natalensis": [f"litter:{live.id}"]}
    # A roach bin is kept, so the roaches are what a dragon is offered, not
    # every cricket and locust in the catalogue.
    assert offered("pogona_vitticeps") == {
        "blaptica_dubia": [f"stock:{medium.id}:{dubia.id}"],
    }
    assert offered("testudo_hermanni") == {}


def test_a_colony_fed_from_can_only_be_closed(seeded_session: Session) -> None:
    animal, species = _animal(seeded_session, "pogona_vitticeps")
    colony, medium = _dubia_bin(seeded_session, harvested=0)
    feeding.feed(
        seeded_session,
        animal,
        species,
        {"food_group": "insect_hard"},
        source=f"stock:{medium.id}:{colony.id}",
        now=NOW,
    )

    assert not feeders.delete_colony(seeded_session, colony)


def test_the_feed_event_is_the_one_the_timeline_shows(seeded_session: Session) -> None:
    animal, species = _animal(seeded_session, "python_regius")

    event = feeding.feed(seeded_session, animal, species, {}, now=NOW)

    assert event.type is EventType.FEED
    assert event.ts == NOW
    assert log.last_fed(seeded_session, animal.id) is not None


def test_an_offered_feed_is_neither_a_meal_nor_a_refusal_until_confirmed(
    seeded_session: Session,
) -> None:
    animal, species = _animal(seeded_session, "python_regius")
    event = feeding.feed(
        seeded_session, animal, species, {"pending": "true", "prey_state": "live"}, now=NOW
    )

    assert event.payload["pending"] is True
    assert event.payload["accepted"] is False
    assert log.last_fed(seeded_session, animal.id) is None
    assert log.pending_feeds(seeded_session) == [event]
    assert feeding.returnable(seeded_session, [event]) == set()

    feeding.confirm(seeded_session, event, feeding.TAKEN)

    assert "pending" not in event.payload
    assert event.payload["accepted"] is True
    assert event.ts == NOW
    assert log.last_fed(seeded_session, animal.id) == event
    assert log.pending_feeds(seeded_session) == []
    with pytest.raises(EventError):
        feeding.confirm(seeded_session, event, feeding.REFUSED)


def test_crickets_partly_eaten_give_the_rest_back_to_the_bin(seeded_session: Session) -> None:
    animal, species = _animal(seeded_session, "pogona_vitticeps")
    colony, medium = _dubia_bin(seeded_session)
    event = feeding.feed(
        seeded_session,
        animal,
        species,
        {"food_group": "insect_hard", "count": "10", "pending": "true"},
        source=f"stock:{medium.id}:{colony.id}",
        now=NOW,
    )
    assert feeders.colony_quantities(seeded_session, colony.id)[medium.id] == 90

    feeding.confirm(seeded_session, event, feeding.PARTLY, eaten="7", give_back=True)

    assert event.payload["accepted"] is True
    assert event.payload["eaten"] == 7
    assert feeding.leftover(event) == 3
    assert feeders.colony_quantities(seeded_session, colony.id)[medium.id] == 93
    assert feeding.returnable(seeded_session, [event]) == set()


def test_eating_more_than_was_offered_is_refused(seeded_session: Session) -> None:
    animal, species = _animal(seeded_session, "pogona_vitticeps")
    event = feeding.feed(
        seeded_session,
        animal,
        species,
        {"food_group": "insect_hard", "count": "5", "pending": "true"},
        now=NOW,
    )
    with pytest.raises(EventError) as refused:
        feeding.confirm(seeded_session, event, feeding.PARTLY, eaten="6")
    assert refused.value.reason == log.REASON_COUNT
    # Eating none of them is a refusal, eating all of them a whole meal.
    assert log.validate_payload(EventType.FEED, {"count": 5, "eaten": 0})["accepted"] is False
    whole = log.validate_payload(EventType.FEED, {"count": 5, "eaten": 5})
    assert whole["accepted"] is True
    assert "eaten" not in whole


def test_an_animal_with_prey_in_its_box_is_not_due(seeded_session: Session) -> None:
    from app.overview import feeding_due

    animal, species = _animal(seeded_session, "python_regius")
    feeding.feed(
        seeded_session, animal, species, {"accepted": "true"}, now=NOW - timedelta(days=30)
    )
    due, _ = feeding_due(seeded_session, TODAY)
    assert animal.id in {item.animal.id for item in due}

    feeding.feed(seeded_session, animal, species, {"pending": "true"}, now=NOW)
    due, _ = feeding_due(seeded_session, TODAY)
    assert animal.id not in {item.animal.id for item in due}
