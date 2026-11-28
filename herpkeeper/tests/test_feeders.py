"""Counting the feeder stock: by the litter, by the movement, and by the batch."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import feeders
from app.enums import ColonyKind, FeederKind, StockReason
from app.models import Colony, FeederItem, FeederSpecies, StockMovement

TODAY = date(2026, 6, 1)


def _feeder(session: Session, code: str) -> FeederSpecies:
    found = session.scalar(select(FeederSpecies).where(FeederSpecies.code == code))
    assert found is not None
    return found


def _size(session: Session, code: str, size_code: str) -> FeederItem:
    feeder = _feeder(session, code)
    found = session.scalar(
        select(FeederItem).where(
            FeederItem.species_id == feeder.id, FeederItem.size_code == size_code
        )
    )
    assert found is not None
    return found


def _colony(session: Session, code: str, kind: ColonyKind, name: str) -> Colony:
    colony = Colony(name=name, kind=kind, species_id=_feeder(session, code).id, active=True)
    session.add(colony)
    session.flush()
    return colony


def test_the_seed_brings_the_feeder_species_with_their_sizes(seeded_session: Session) -> None:
    found = feeders.species(seeded_session)

    assert {"blaptica_dubia", "cricket", "mastomys_natalensis"} <= {one.code for one in found}
    assert len(found) == 28
    assert {one.kind for one in found} == {FeederKind.ROACH, FeederKind.CRICKET, FeederKind.RODENT}
    cricket = feeders.items_of(seeded_session, _feeder(seeded_session, "cricket").id)
    assert [item.size_code for item in cricket] == ["small", "medium", "adult", "mix"]


def test_the_sizes_come_back_in_the_order_they_are_kept_in(seeded_session: Session) -> None:
    mastomys = _feeder(seeded_session, "mastomys_natalensis")

    sizes = feeders.items_of(seeded_session, mastomys.id)

    assert [size.size_code for size in sizes] == ["pinky", "fuzzy", "hopper", "weaned", "adult"]


@pytest.mark.parametrize(
    ("age_days", "expected"),
    [(0, "pinky"), (6, "pinky"), (7, "fuzzy"), (13, "fuzzy"), (14, "hopper"), (22, "weaned")],
)
def test_a_rodents_size_follows_its_age(
    seeded_session: Session, age_days: int, expected: str
) -> None:
    sizes = feeders.items_of(seeded_session, _feeder(seeded_session, "mastomys_natalensis").id)

    assert feeders.size_for_age(sizes, age_days) is not None
    assert feeders.size_for_age(sizes, age_days).size_code == expected  # type: ignore[union-attr]


def test_the_last_size_has_no_upper_age_so_an_old_animal_stays_in_it(
    seeded_session: Session,
) -> None:
    sizes = feeders.items_of(seeded_session, _feeder(seeded_session, "mastomys_natalensis").id)

    found = feeders.size_for_age(sizes, 400)

    assert found is not None
    assert found.size_code == "adult"


def test_a_species_whose_sizes_have_no_ages_answers_that_it_does_not_know(
    seeded_session: Session,
) -> None:
    sizes = feeders.items_of(seeded_session, _feeder(seeded_session, "cricket").id)

    assert feeders.size_for_age(sizes, 10) is None


def test_a_litter_counts_as_stock_of_the_size_its_age_puts_it_in(
    seeded_session: Session,
) -> None:
    colony = _colony(seeded_session, "mastomys_natalensis", ColonyKind.RODENT_BREEDING, "M1")
    feeders.add_litter(seeded_session, colony, TODAY - timedelta(days=10), 8)

    block = feeders.stock_of(
        seeded_session, _feeder(seeded_session, "mastomys_natalensis"), None, TODAY
    )
    quantities = {size.item.size_code: size.quantity for size in block.sizes}

    assert quantities == {"pinky": 0, "fuzzy": 8, "hopper": 0, "weaned": 0, "adult": 0}


def test_a_litter_crossing_an_age_boundary_moves_in_the_totals(seeded_session: Session) -> None:
    colony = _colony(seeded_session, "mastomys_natalensis", ColonyKind.RODENT_BREEDING, "M1")
    born = TODAY - timedelta(days=6)
    feeders.add_litter(seeded_session, colony, born, 8)
    mastomys = _feeder(seeded_session, "mastomys_natalensis")

    before = {
        size.item.size_code: size.quantity
        for size in feeders.stock_of(seeded_session, mastomys, None, TODAY).sizes
    }
    after = {
        size.item.size_code: size.quantity
        for size in feeders.stock_of(
            seeded_session, mastomys, None, TODAY + timedelta(days=1)
        ).sizes
    }

    assert before["pinky"] == 8
    assert before["fuzzy"] == 0
    assert after["pinky"] == 0
    assert after["fuzzy"] == 8


def test_no_birth_movement_is_written_so_a_litter_is_not_counted_twice(
    seeded_session: Session,
) -> None:
    colony = _colony(seeded_session, "mastomys_natalensis", ColonyKind.RODENT_BREEDING, "M1")
    feeders.add_litter(seeded_session, colony, TODAY - timedelta(days=2), 9)

    written = list(seeded_session.scalars(select(StockMovement)))
    block = feeders.stock_of(
        seeded_session, _feeder(seeded_session, "mastomys_natalensis"), None, TODAY
    )

    assert written == []
    assert block.total == 9


def test_a_loss_against_a_litter_takes_it_off_that_litter(seeded_session: Session) -> None:
    colony = _colony(seeded_session, "mastomys_natalensis", ColonyKind.RODENT_BREEDING, "M1")
    litter = feeders.add_litter(seeded_session, colony, TODAY - timedelta(days=3), 10)
    pinky = _size(seeded_session, "mastomys_natalensis", "pinky")

    feeders.record(seeded_session, colony, pinky, -3, StockReason.DEATH, litter=litter)

    left = feeders.litters_of(seeded_session, colony.id, None, TODAY)
    assert [entry.remaining for entry in left] == [7]
    assert (
        feeders.stock_of(
            seeded_session, _feeder(seeded_session, "mastomys_natalensis"), None, TODAY
        ).total
        == 7
    )


def test_a_used_up_litter_drops_off_the_list_but_a_negative_one_does_not(
    seeded_session: Session,
) -> None:
    colony = _colony(seeded_session, "mastomys_natalensis", ColonyKind.RODENT_BREEDING, "M1")
    spent = feeders.add_litter(seeded_session, colony, TODAY - timedelta(days=4), 4)
    wrong = feeders.add_litter(seeded_session, colony, TODAY - timedelta(days=5), 4)
    pinky = _size(seeded_session, "mastomys_natalensis", "pinky")
    feeders.record(seeded_session, colony, pinky, -4, StockReason.FEED, litter=spent)
    feeders.record(seeded_session, colony, pinky, -6, StockReason.FEED, litter=wrong)

    left = feeders.litters_of(seeded_session, colony.id, None, TODAY)

    assert [entry.litter.id for entry in left] == [wrong.id]
    assert left[0].remaining == -2
    assert left[0].negative


def test_a_roach_bin_is_the_sum_of_its_movements(seeded_session: Session) -> None:
    colony = _colony(seeded_session, "blaptica_dubia", ColonyKind.ROACH, "D1")
    medium = _size(seeded_session, "blaptica_dubia", "m")

    feeders.record(seeded_session, colony, medium, 200, StockReason.HARVEST)
    feeders.record(seeded_session, colony, medium, -30, StockReason.FEED)
    feeders.record(seeded_session, colony, medium, -5, StockReason.DEATH)

    block = feeders.stock_of(seeded_session, _feeder(seeded_session, "blaptica_dubia"), None, TODAY)
    quantities = {size.item.size_code: size.quantity for size in block.sizes}

    assert quantities["m"] == 165
    assert block.total == 165


def test_a_count_writes_the_difference_and_nothing_when_it_agrees(
    seeded_session: Session,
) -> None:
    colony = _colony(seeded_session, "blaptica_dubia", ColonyKind.ROACH, "D1")
    large = _size(seeded_session, "blaptica_dubia", "l")
    feeders.record(seeded_session, colony, large, 100, StockReason.HARVEST)

    written = feeders.count_size(seeded_session, colony, large, 84, today=TODAY)
    agreed = feeders.count_size(seeded_session, colony, large, 84, today=TODAY)

    assert written is not None
    assert written.delta == -16
    assert written.reason is StockReason.CENSUS
    assert agreed is None
    assert (
        feeders.stock_of(
            seeded_session, _feeder(seeded_session, "blaptica_dubia"), None, TODAY
        ).total
        == 84
    )


def test_counting_one_litter_writes_the_difference_against_that_litter(
    seeded_session: Session,
) -> None:
    colony = _colony(seeded_session, "mastomys_natalensis", ColonyKind.RODENT_BREEDING, "M1")
    litter = feeders.add_litter(seeded_session, colony, TODAY - timedelta(days=8), 12)
    fuzzy = _size(seeded_session, "mastomys_natalensis", "fuzzy")

    written = feeders.count_litter(seeded_session, colony, litter, fuzzy, 9, today=TODAY)

    assert written is not None
    assert written.delta == -3
    assert written.litter_id == litter.id
    assert feeders.litters_of(seeded_session, colony.id, None, TODAY)[0].remaining == 9


def test_stock_below_the_threshold_is_low_and_below_nothing_is_wrong(
    seeded_session: Session,
) -> None:
    colony = _colony(seeded_session, "blaptica_dubia", ColonyKind.ROACH, "D1")
    small = _size(seeded_session, "blaptica_dubia", "s")
    small.min_stock = 50
    feeders.record(seeded_session, colony, small, 20, StockReason.HARVEST)
    dubia = _feeder(seeded_session, "blaptica_dubia")

    low = next(
        size
        for size in feeders.stock_of(seeded_session, dubia, None, TODAY).sizes
        if size.item.id == small.id
    )
    feeders.record(seeded_session, colony, small, -30, StockReason.FEED)
    wrong = next(
        size
        for size in feeders.stock_of(seeded_session, dubia, None, TODAY).sizes
        if size.item.id == small.id
    )

    assert low.low
    assert not low.negative
    assert wrong.negative
    assert not wrong.low


def test_a_threshold_of_zero_never_calls_the_stock_low(seeded_session: Session) -> None:
    colony = _colony(seeded_session, "blaptica_dubia", ColonyKind.ROACH, "D1")
    small = _size(seeded_session, "blaptica_dubia", "s")
    feeders.record(seeded_session, colony, small, 0 + 1, StockReason.HARVEST)

    block = feeders.stock_of(seeded_session, _feeder(seeded_session, "blaptica_dubia"), None, TODAY)

    assert small.min_stock == 0
    assert not block.low


def _bought(
    session: Session, colony: Colony, item: FeederItem, count: int, days_ago: int
) -> StockMovement:
    return feeders.record(
        session,
        colony,
        item,
        count,
        StockReason.PURCHASE,
        ts=feeders.at_midday(TODAY - timedelta(days=days_ago)),
        unit_price=Decimal("0.80"),
        supplier="A shop",
    )


def test_what_is_left_of_a_purchase_belongs_to_the_newest_batch(
    seeded_session: Session,
) -> None:
    colony = _colony(seeded_session, "cricket", ColonyKind.CRICKET_STORAGE, "C1")
    medium = _size(seeded_session, "cricket", "medium")
    old = _bought(seeded_session, colony, medium, 100, days_ago=30)
    fresh = _bought(seeded_session, colony, medium, 100, days_ago=2)
    feeders.record(seeded_session, colony, medium, -150, StockReason.FEED)

    found = feeders.batches_of(
        seeded_session, _feeder(seeded_session, "cricket").id, None, TODAY, include_spent=True
    )
    remaining = {batch.movement.id: batch.remaining for batch in found}

    assert remaining[fresh.id] == 50
    assert remaining[old.id] == 0


def test_a_spent_batch_is_left_out_unless_it_is_asked_for(seeded_session: Session) -> None:
    colony = _colony(seeded_session, "cricket", ColonyKind.CRICKET_STORAGE, "C1")
    small = _size(seeded_session, "cricket", "small")
    _bought(seeded_session, colony, small, 50, days_ago=20)
    feeders.record(seeded_session, colony, small, -50, StockReason.FEED)
    cricket = _feeder(seeded_session, "cricket")

    assert feeders.batches_of(seeded_session, cricket.id, None, TODAY) == []
    assert len(feeders.batches_of(seeded_session, cricket.id, None, TODAY, include_spent=True)) == 1


def test_the_oldest_batch_with_anything_left_is_the_one_the_warning_is_about(
    seeded_session: Session,
) -> None:
    colony = _colony(seeded_session, "cricket", ColonyKind.CRICKET_STORAGE, "C1")
    adult = _size(seeded_session, "cricket", "adult")
    old = _bought(seeded_session, colony, adult, 40, days_ago=21)
    _bought(seeded_session, colony, adult, 40, days_ago=1)

    oldest = feeders.oldest_live_batch(
        seeded_session, _feeder(seeded_session, "cricket").id, None, TODAY
    )

    assert oldest is not None
    assert oldest.movement.id == old.id
    assert oldest.age_days == 21
    assert oldest.stale


def test_a_batch_younger_than_the_limit_is_not_stale(seeded_session: Session) -> None:
    colony = _colony(seeded_session, "cricket", ColonyKind.CRICKET_STORAGE, "C1")
    adult = _size(seeded_session, "cricket", "adult")
    _bought(seeded_session, colony, adult, 40, days_ago=13)

    batch = feeders.batches_of(seeded_session, _feeder(seeded_session, "cricket").id, None, TODAY)[
        0
    ]

    assert batch.age_days == 13
    assert not batch.stale


def test_a_purchase_entered_for_a_day_keeps_that_day_in_a_nearby_time_zone(
    seeded_session: Session,
) -> None:
    written = feeders.at_midday(date(2026, 6, 1))

    assert written == datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    assert written.date() == date(2026, 6, 1)


def test_the_kinds_of_colony_offered_follow_the_kind_of_feeder() -> None:
    assert feeders.KINDS_FOR[FeederKind.RODENT] == (
        ColonyKind.RODENT_BREEDING,
        ColonyKind.RODENT_GROWOUT,
    )
    assert feeders.KINDS_FOR[FeederKind.ROACH] == (ColonyKind.ROACH,)
    assert feeders.KINDS_FOR[FeederKind.CRICKET] == (ColonyKind.CRICKET_STORAGE,)


def test_a_grow_out_colony_ages_its_litters_the_same_way(seeded_session: Session) -> None:
    breeding = _colony(seeded_session, "mastomys_natalensis", ColonyKind.RODENT_BREEDING, "M1")
    growout = _colony(seeded_session, "mastomys_natalensis", ColonyKind.RODENT_GROWOUT, "M2")
    feeders.add_litter(seeded_session, breeding, TODAY - timedelta(days=3), 5)
    feeders.add_litter(seeded_session, growout, TODAY - timedelta(days=30), 6)

    block = feeders.stock_of(
        seeded_session, _feeder(seeded_session, "mastomys_natalensis"), None, TODAY
    )
    quantities = {size.item.size_code: size.quantity for size in block.sizes}

    assert quantities["pinky"] == 5
    assert quantities["weaned"] == 6
    assert block.total == 11


def test_the_history_of_a_colony_comes_back_newest_first(seeded_session: Session) -> None:
    colony = _colony(seeded_session, "blaptica_dubia", ColonyKind.ROACH, "D1")
    adult = _size(seeded_session, "blaptica_dubia", "adult")
    first = feeders.record(
        seeded_session,
        colony,
        adult,
        10,
        StockReason.HARVEST,
        ts=feeders.at_midday(TODAY - timedelta(days=2)),
    )
    second = feeders.record(
        seeded_session, colony, adult, 20, StockReason.HARVEST, ts=feeders.at_midday(TODAY)
    )

    history = feeders.movements_of(seeded_session, colony.id)

    assert [movement.id for movement in history] == [second.id, first.id]


def test_a_colony_nothing_was_written_against_has_no_history(seeded_session: Session) -> None:
    colony = _colony(seeded_session, "blaptica_dubia", ColonyKind.ROACH, "D2")

    assert feeders.has_history(seeded_session, colony.id) is False


def test_a_movement_gives_a_colony_a_history(seeded_session: Session) -> None:
    colony = _colony(seeded_session, "blaptica_dubia", ColonyKind.ROACH, "D3")
    feeders.record(
        seeded_session,
        colony,
        _size(seeded_session, "blaptica_dubia", "adult"),
        10,
        StockReason.HARVEST,
    )

    assert feeders.has_history(seeded_session, colony.id) is True


def test_a_litter_gives_a_colony_a_history(seeded_session: Session) -> None:
    colony = _colony(seeded_session, "mastomys_natalensis", ColonyKind.RODENT_BREEDING, "M9")
    feeders.add_litter(seeded_session, colony, TODAY, 7)

    assert feeders.has_history(seeded_session, colony.id) is True


def test_an_empty_colony_can_be_taken_away(seeded_session: Session) -> None:
    colony = _colony(seeded_session, "blaptica_dubia", ColonyKind.ROACH, "D4")
    colony_id = colony.id

    assert feeders.delete_colony(seeded_session, colony) is True
    assert seeded_session.get(Colony, colony_id) is None


def test_a_colony_with_a_litter_is_left_where_it_is(seeded_session: Session) -> None:
    colony = _colony(seeded_session, "mastomys_natalensis", ColonyKind.RODENT_BREEDING, "M10")
    feeders.add_litter(seeded_session, colony, TODAY, 7)

    assert feeders.delete_colony(seeded_session, colony) is False
    assert seeded_session.get(Colony, colony.id) is not None


def test_a_colony_with_a_movement_is_left_where_it_is(seeded_session: Session) -> None:
    colony = _colony(seeded_session, "blaptica_dubia", ColonyKind.ROACH, "D5")
    feeders.record(
        seeded_session,
        colony,
        _size(seeded_session, "blaptica_dubia", "adult"),
        10,
        StockReason.HARVEST,
    )

    assert feeders.delete_colony(seeded_session, colony) is False
    assert seeded_session.get(Colony, colony.id) is not None
