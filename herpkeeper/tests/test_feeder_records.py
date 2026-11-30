"""Correcting feeder colonies: the breeding group, litters, records, the colony itself."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from http import HTTPStatus

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.datastructures import FormData

from app import feeder_records as records
from app import feeders
from app.db import session_scope
from app.enums import ColonyKind, EventType, FeederKind, Sex, StockReason
from app.i18n import local_today
from app.ingress import CSRF_COOKIE
from app.models import (
    Animal,
    Colony,
    ColonyBreeders,
    Event,
    FeederItem,
    FeederSpecies,
    Litter,
    StockMovement,
)
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
TODAY = date(2026, 11, 30)


def _feeder(session: Session, kind: FeederKind) -> FeederSpecies:
    feeder = session.scalar(select(FeederSpecies).where(FeederSpecies.kind == kind))
    assert feeder is not None
    return feeder


def _colony(session: Session, kind: FeederKind = FeederKind.RODENT, name: str = "M1") -> Colony:
    feeder = _feeder(session, kind)
    colony = Colony(
        kind=ColonyKind.RODENT_BREEDING if kind is FeederKind.RODENT else ColonyKind.ROACH,
        species_id=feeder.id,
        name=name,
    )
    session.add(colony)
    session.flush()
    return colony


def _size(session: Session, colony: Colony) -> FeederItem:
    item = feeders.items_of(session, colony.species_id)[0]
    return item


def test_the_breeding_group_keeps_its_history(seeded_session: Session) -> None:
    colony = _colony(seeded_session)
    records.set_group(
        seeded_session, colony, FormData({"males": "1", "females": "4", "day": "2026-10-01"}), TODAY
    )
    records.set_group(
        seeded_session,
        colony,
        FormData({"males": "1", "females": "5", "note": "one more female"}),
        TODAY,
    )
    group = records.group_of(seeded_session, colony.id)

    assert (group.males, group.females, group.unsexed, group.notation) == (1, 5, 0, "1.5.0")
    assert len(group.history) == 2
    with pytest.raises(records.RecordError):
        records.set_group(seeded_session, colony, FormData({"males": "0"}), TODAY)
    with pytest.raises(records.RecordError):
        records.set_group(seeded_session, colony, FormData({"males": "-1"}), TODAY)
    with pytest.raises(records.RecordError):
        records.set_group(
            seeded_session, colony, FormData({"males": "1", "day": "2030-01-01"}), TODAY
        )


def test_adults_kept_back_leave_the_litter(seeded_session: Session) -> None:
    colony = _colony(seeded_session)
    litter = feeders.add_litter(seeded_session, colony, TODAY - timedelta(days=60), 10)
    records.set_group(
        seeded_session,
        colony,
        FormData({"males": "1", "females": "2", "litter_id": str(litter.id)}),
        TODAY,
    )
    left = next(
        entry
        for entry in feeders.litters_of(seeded_session, colony.id, None, TODAY)
        if entry.litter.id == litter.id
    )

    assert left.remaining == 7
    with pytest.raises(records.RecordError):
        records.set_group(
            seeded_session,
            colony,
            FormData({"males": "1", "females": "20", "litter_id": str(litter.id)}),
            TODAY,
        )


def test_the_breeding_figures(seeded_session: Session) -> None:
    colony = _colony(seeded_session)
    for days, born in ((10, 8), (40, 10), (200, 12)):
        feeders.add_litter(seeded_session, colony, TODAY - timedelta(days=days), born)
    records.set_group(seeded_session, colony, FormData({"males": "1", "females": "3"}), TODAY)
    group = records.group_of(seeded_session, colony.id)
    figures = records.breeding(seeded_session, colony, group, TODAY)

    assert (figures.litters_year, figures.born_year) == (3, 30)
    assert (figures.litters_recent, figures.born_recent) == (2, 18)
    assert figures.average == Decimal("10.0")
    assert figures.per_female_month == Decimal("2.0")


def test_a_litter_is_corrected_and_removed(seeded_session: Session) -> None:
    colony = _colony(seeded_session)
    litter = feeders.add_litter(seeded_session, colony, TODAY - timedelta(days=5), 111)
    records.update_litter(
        seeded_session,
        litter,
        FormData({"born_date": "2026-11-20", "count_born": "11", "note": "typo"}),
        TODAY,
    )
    assert (litter.count_born, litter.born_date, litter.note) == (11, date(2026, 11, 20), "typo")
    with pytest.raises(records.RecordError):
        records.update_litter(seeded_session, litter, FormData({"count_born": "0"}), TODAY)
    item = _size(seeded_session, colony)
    feeders.record(seeded_session, colony, item, -2, StockReason.DEATH, litter=litter)
    records.remove_litter(seeded_session, litter)

    assert seeded_session.scalar(select(func.count(Litter.id))) == 0
    assert seeded_session.scalar(select(func.count(StockMovement.id))) == 0


def test_a_litter_fed_from_stays(seeded_session: Session) -> None:
    snake = Animal(uid="PR-0777", species_id=1, sex=Sex.FEMALE)
    seeded_session.add(snake)
    seeded_session.flush()
    fed = Event(animal_id=snake.id, type=EventType.FEED, ts=datetime.now(UTC), payload={})
    seeded_session.add(fed)
    seeded_session.flush()
    animal_with_event = fed.id
    colony = _colony(seeded_session)
    litter = feeders.add_litter(seeded_session, colony, TODAY - timedelta(days=5), 10)
    item = _size(seeded_session, colony)
    feeders.record(
        seeded_session,
        colony,
        item,
        -1,
        StockReason.FEED,
        litter=litter,
        event_id=animal_with_event,
    )
    with pytest.raises(records.RecordError):
        records.remove_litter(seeded_session, litter)


def test_records_are_corrected_with_their_sign(seeded_session: Session) -> None:
    colony = _colony(seeded_session, FeederKind.ROACH, "R1")
    item = _size(seeded_session, colony)
    bought = feeders.record(seeded_session, colony, item, 500, StockReason.PURCHASE)
    lost = feeders.record(seeded_session, colony, item, -5, StockReason.DEATH)
    counted = feeders.record(seeded_session, colony, item, 3, StockReason.CENSUS)
    records.update_movement(
        seeded_session,
        bought,
        FormData({"amount": "50", "day": "2026-11-29", "price_total": "395", "supplier": "X"}),
        TODAY,
    )
    records.update_movement(seeded_session, lost, FormData({"amount": "4"}), TODAY)
    records.update_movement(seeded_session, counted, FormData({"amount": "-2"}), TODAY)

    assert (bought.delta, bought.price_total, bought.supplier) == (50, Decimal("395.00"), "X")
    assert bought.ts.date() == date(2026, 11, 29)
    assert lost.delta == -4
    assert counted.delta == -2
    with pytest.raises(records.RecordError):
        records.update_movement(seeded_session, lost, FormData({"amount": "0"}), TODAY)


def test_a_sorting_is_removed_whole(seeded_session: Session) -> None:
    colony = _colony(seeded_session, FeederKind.ROACH, "R2")
    sizes = feeders.items_of(seeded_session, colony.species_id)
    taken, added = feeders.sort_mix(seeded_session, colony, sizes[0], sizes[1], 20)

    assert not records.editable(taken)
    assert records.remove_movement(seeded_session, added) == 2
    assert seeded_session.scalar(select(func.count(StockMovement.id))) == 0


def test_a_colony_with_records_is_removed_with_them(seeded_session: Session) -> None:
    colony = _colony(seeded_session)
    litter = feeders.add_litter(seeded_session, colony, TODAY - timedelta(days=5), 10)
    feeders.record(
        seeded_session, colony, _size(seeded_session, colony), -1, StockReason.DEATH, litter=litter
    )
    records.set_group(seeded_session, colony, FormData({"males": "1", "females": "2"}), TODAY)
    found = records.remove_colony(seeded_session, colony)

    assert (found.litters, found.records, found.group) == (1, 1, 1)
    assert seeded_session.scalar(select(func.count(Colony.id))) == 0
    assert seeded_session.scalar(select(func.count(ColonyBreeders.id))) == 0


def test_the_colony_card_on_screen(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            colony = _colony(session, name="Mastomys A")
            feeders.add_litter(session, colony, TODAY - timedelta(days=3), 9)
            colony_id = colony.id
        page = client.get(f"/feeders/{colony_id}").text
        token = client.cookies[CSRF_COOKIE]
        set_group = client.post(
            f"/feeders/{colony_id}/breeders",
            data={"csrf_token": token, "males": "1", "females": "5", "unsexed": "0"},
        )
        refused = client.post(
            f"/feeders/{colony_id}/delete", data={"csrf_token": token}, follow_redirects=False
        )
        removed = client.post(
            f"/feeders/{colony_id}/delete",
            data={"csrf_token": token, "confirm": "1"},
            follow_redirects=False,
        )

    assert "Breeding adults" in page
    assert "Remove the colony" in page
    assert "1 litter goes with it." in page
    assert "The breeding group is written down." in set_group.text
    assert refused.status_code == HTTPStatus.CONFLICT
    assert removed.status_code == HTTPStatus.SEE_OTHER


def test_weaners_move_into_a_grow_out_cage(seeded_session: Session) -> None:
    breeding = _colony(seeded_session, name="Mastomys A")
    growout = Colony(
        kind=ColonyKind.RODENT_GROWOUT, species_id=breeding.species_id, name="Odchov 1"
    )
    seeded_session.add(growout)
    seeded_session.flush()
    litter = feeders.add_litter(seeded_session, breeding, TODAY - timedelta(days=25), 12)
    before = sum(
        size.quantity
        for size in feeders.stock_of(
            seeded_session, seeded_session.get(FeederSpecies, breeding.species_id), None, TODAY
        ).sizes
    )

    assert [colony.id for colony in records.move_targets(seeded_session, breeding)] == [growout.id]
    moved = records.move_litter(
        seeded_session,
        breeding,
        FormData({"litter_id": str(litter.id), "target_id": str(growout.id), "count": "8"}),
        TODAY,
    )
    after = sum(
        size.quantity
        for size in feeders.stock_of(
            seeded_session, seeded_session.get(FeederSpecies, breeding.species_id), None, TODAY
        ).sizes
    )
    left = feeders.litters_of(seeded_session, breeding.id, None, TODAY)

    assert (moved.colony_id, moved.born_date, moved.count_born) == (
        growout.id,
        litter.born_date,
        8,
    )
    assert [entry.remaining for entry in left] == [4]
    assert before == after
    with pytest.raises(records.RecordError):
        records.move_litter(
            seeded_session,
            breeding,
            FormData({"litter_id": str(litter.id), "target_id": str(growout.id), "count": "5"}),
            TODAY,
        )
    transfer = seeded_session.scalar(
        select(StockMovement).where(StockMovement.litter_id == litter.id)
    )
    assert transfer is not None
    with pytest.raises(records.RecordError):
        records.remove_movement(seeded_session, transfer)


def test_young_without_a_record_are_added_by_their_size(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            breeding = _colony(session, name="Mastomys B")
            growout = Colony(
                kind=ColonyKind.RODENT_GROWOUT, species_id=breeding.species_id, name="Odchov 2"
            )
            session.add(growout)
            session.flush()
            growout_id = growout.id
            sized = [
                item
                for item in feeders.items_of(session, breeding.species_id)
                if item.age_from_days is not None and item.age_to_days is not None
            ]
            item = sized[-1]
            item_id = item.id
            expected = feeders.born_for_size(item, local_today())
        page = client.get(f"/feeders/{growout_id}").text
        token = client.cookies[CSRF_COOKIE]
        client.post(
            f"/feeders/{growout_id}/litter",
            data={"csrf_token": token, "born_date": "", "size_id": str(item_id), "count_born": "6"},
        )
        with session_scope() as session:
            litter = session.scalar(select(Litter).where(Litter.colony_id == growout_id))
            assert litter is not None
            assert litter.count_born == 6
            assert litter.born_date == expected
            assert litter.note is not None
            assert "by size" in litter.note

    assert "or by the size they are now" in page


def test_rodents_are_sold_out_of_their_litters_oldest_first(seeded_session: Session) -> None:
    colony = _colony(seeded_session, name="Mastomys S")
    items = feeders.items_of(seeded_session, colony.species_id)
    pinky = next(item for item in items if item.age_from_days == 0)
    older = feeders.add_litter(seeded_session, colony, TODAY - timedelta(days=3), 5)
    younger = feeders.add_litter(seeded_session, colony, TODAY - timedelta(days=1), 10)

    moved = feeders.sell(
        seeded_session,
        colony,
        pinky,
        8,
        day=TODAY,
        price_total=Decimal("100"),
        buyer="Petr",
    )

    assert [(row.litter_id, row.delta) for row in moved] == [(older.id, -5), (younger.id, -3)]
    assert sum(row.price_total for row in moved if row.price_total) == Decimal("100.00")
    assert all(row.reason is StockReason.SALE and row.supplier == "Petr" for row in moved)
    with pytest.raises(feeders.SaleError) as caught:
        feeders.sell(seeded_session, colony, pinky, 8, day=TODAY)
    assert caught.value.available == 7


def test_feeder_sales_count_in_the_money(seeded_session: Session) -> None:
    from app import costs

    colony = _colony(seeded_session, FeederKind.ROACH, "R9")
    item = _size(seeded_session, colony)
    feeders.record(seeded_session, colony, item, 200, StockReason.HARVEST)
    feeders.sell(seeded_session, colony, item, 50, day=TODAY, price_total=Decimal("250"), buyer="X")
    book = costs.ledger(seeded_session, costs.season_of(TODAY))

    assert book.feed_sold == Decimal("250.00")
    assert book.revenue >= Decimal("250.00")
    with pytest.raises(feeders.SaleError):
        feeders.sell(seeded_session, colony, item, 500, day=TODAY)


def test_a_sale_on_screen(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            colony = _colony(session, name="Mastomys T")
            feeders.add_litter(session, colony, local_today(), 9)
            pinky = next(
                item
                for item in feeders.items_of(session, colony.species_id)
                if item.age_from_days == 0
            )
            colony_id, pinky_id = colony.id, pinky.id
        page = client.get(f"/feeders/{colony_id}").text
        token = client.cookies[CSRF_COOKIE]
        sold = client.post(
            f"/feeders/{colony_id}/sale",
            data={
                "csrf_token": token,
                "item_id": str(pinky_id),
                "count": "4",
                "price_total": "60",
                "buyer": "Jana",
            },
        )
        refused = client.post(
            f"/feeders/{colony_id}/sale",
            data={"csrf_token": token, "item_id": str(pinky_id), "count": "50"},
        )

    assert "Write the sale down" in page
    assert "The sale is written down" in sold.text
    assert "Jana" in sold.text
    assert "There are only 5 of this size here" in refused.text
