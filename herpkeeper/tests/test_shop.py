"""The shop: one order across cages, the price list, taking a sale back."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import colony_care as care
from app import costs, feeders, shop, tags
from app.db import session_scope
from app.enums import ColonyKind, ExpenseCategory, StockReason
from app.i18n import local_today
from app.ingress import CSRF_COOKIE
from app.models import Colony, FeederSpecies, StockMovement
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


def _mice(session: Session, name: str) -> Colony:
    feeder = session.scalar(
        select(FeederSpecies).where(FeederSpecies.code == "mastomys_natalensis")
    )
    assert feeder is not None
    colony = Colony(kind=ColonyKind.RODENT_BREEDING, species_id=feeder.id, name=name)
    session.add(colony)
    session.flush()
    return colony


def _pinky(session: Session, colony: Colony):  # noqa: ANN202
    return next(
        item for item in feeders.items_of(session, colony.species_id) if item.age_from_days == 0
    )


def test_one_order_takes_from_every_cage_and_is_taken_back_as_one(
    seeded_session: Session,
) -> None:
    today = local_today()
    blue = _mice(seeded_session, "Blue")
    orange = _mice(seeded_session, "Orange")
    feeders.add_litter(seeded_session, blue, today - timedelta(days=2), 4)
    feeders.add_litter(seeded_session, orange, today - timedelta(days=1), 6)
    pinky = _pinky(seeded_session, blue)
    shop.set_price(seeded_session, pinky, Decimal("12.50"))

    block = next(b for b in shop.offer(seeded_session, today) if b.species.id == blue.species_id)
    row = next(r for r in block.rows if r.item.id == pinky.id)
    assert (row.available, row.price) == (10, Decimal("12.50"))

    ref = shop.sell(
        seeded_session,
        [shop.Wanted(item=pinky, count=7, unit_price=Decimal("12.50"))],
        day=today,
        buyer="Jana",
    )
    moved = list(seeded_session.scalars(select(StockMovement).where(StockMovement.sale_ref == ref)))
    assert sorted(-m.delta for m in moved) == [3, 4]
    assert sum(m.price_total for m in moved if m.price_total) == Decimal("87.50")
    order = shop.history(seeded_session)[0]
    assert (order.count, order.total, order.buyer) == (7, Decimal("87.50"), "Jana")
    assert costs.ledger(seeded_session, costs.season_of(today)).feed_sold >= Decimal("87.50")

    with pytest.raises(shop.ShopError):
        shop.sell(seeded_session, [shop.Wanted(item=pinky, count=4, unit_price=None)], day=today)
    with pytest.raises(shop.ShopError):
        shop.sell(seeded_session, [], day=today)

    assert shop.remove(seeded_session, ref) == 2
    assert (
        seeded_session.scalar(
            select(func.count())
            .select_from(StockMovement)
            .where(StockMovement.reason == StockReason.SALE)
        )
        == 0
    )


def test_prices_are_read_carefully() -> None:
    assert shop.price_of("12,5") == Decimal("12.50")
    assert shop.price_of("") is None
    for wrong in ("-1", "abc", "1.234"):
        with pytest.raises(shop.ShopError):
            shop.price_of(wrong)
    assert shop.count_of("") == 0
    with pytest.raises(shop.ShopError):
        shop.count_of("2.5")


def test_what_a_colony_costs_and_brings_in(seeded_session: Session) -> None:
    today = local_today()
    colony = _mice(seeded_session, "Costly")
    feeders.add_litter(seeded_session, colony, today - timedelta(days=1), 5)
    care.add_cost(seeded_session, colony, what="granules", amount=Decimal("150"), day=today)
    shop.sell(
        seeded_session,
        [shop.Wanted(item=_pinky(seeded_session, colony), count=5, unit_price=Decimal("10"))],
        day=today,
    )
    money = care.economy(seeded_session, colony, today)

    assert (money.spent, money.sold, money.balance) == (
        Decimal("150.00"),
        Decimal("50.00"),
        Decimal("-100.00"),
    )
    assert money.costs[0].category is ExpenseCategory.FEEDERS
    with pytest.raises(care.ChoreError):
        care.add_cost(seeded_session, colony, what="", amount=Decimal(1), day=today)


def test_a_colony_has_a_tag_of_its_own(seeded_session: Session) -> None:
    colony = _mice(seeded_session, "Tagged")
    tag_id = tags.tag_id_for(colony)
    found = tags.resolve(seeded_session, tags.tag_url(tag_id))

    assert tag_id.startswith("hk-c-")
    assert found is not None and found.colony is colony and found.name == "Tagged"


def test_the_shop_on_screen(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            colony = _mice(session, "Screen")
            feeders.add_litter(session, colony, local_today(), 9)
            pinky_id = _pinky(session, colony).id
            colony_id = colony.id
            tag_id = tags.tag_id_for(colony)
        page = client.get("/shop").text
        token = client.cookies[CSRF_COOKIE]
        priced = client.post("/shop/prices", data={"csrf_token": token, f"price_{pinky_id}": "15"})
        sold = client.post(
            "/shop/sell",
            data={
                "csrf_token": token,
                f"count_{pinky_id}": "4",
                f"price_{pinky_id}": "15",
                "buyer": "Petr",
            },
        )
        refused = client.post("/shop/sell", data={"csrf_token": token, f"count_{pinky_id}": "50"})
        card = client.get(f"/feeders/{colony_id}").text
        cost = client.post(
            f"/feeders/{colony_id}/costs",
            data={"csrf_token": token, "what": "gel", "amount": "80"},
        )
        scanned = client.get(f"/tag/{tag_id}", follow_redirects=False)

    assert "Price list" in page and "Write the sale down" in page
    assert "The price list is saved." in priced.text
    assert "Petr" in sold.text and "60" in sold.text
    assert "There are only 5 of" in refused.text
    assert "Go to the shop" in card and "Costs and sales" in card
    assert "gel" in cost.text
    assert scanned.headers["location"].endswith(f"/feeders/{colony_id}?tag=1#care")


def test_animals_are_offered_reserved_and_sold_from_the_shop(build_client: ClientFactory) -> None:
    from app.enums import AnimalStatus, Sex
    from app.models import Animal, Sale, Species

    with build_client(ENGLISH) as client:
        with session_scope() as session:
            species = session.scalar(select(Species).where(Species.code == "python_regius"))
            assert species is not None
            ids = []
            for uid in ("PR-0901", "PR-0902"):
                animal = Animal(
                    uid=uid, species_id=species.id, sex=Sex.FEMALE, status=AnimalStatus.JUVENILE
                )
                session.add(animal)
                session.flush()
                ids.append(animal.id)
        first, second = ids
        page = client.get("/shop?tab=animals").text
        token = client.cookies[CSRF_COOKIE]
        offered = client.post(
            "/shop/animals/offer",
            data={
                "csrf_token": token,
                "animal_id": [str(first), str(second)],
                f"asking_{first}": "2500",
                f"asking_{second}": "3000",
            },
        )
        client.post(
            f"/shop/animals/{first}/reserve",
            data={"csrf_token": token, "buyer_name": "Eva", "deposit": "500"},
        )
        too_much = client.post(
            f"/shop/animals/{second}/reserve",
            data={"csrf_token": token, "buyer_name": "Ota", "deposit": "9000"},
        )
        sold = client.post(f"/shop/animals/{first}/sell", data={"csrf_token": token})

    assert "Put up for sale" in page and "PR-0901" in page
    assert "PR-0902" in offered.text and "3,000" in offered.text
    assert "not more than the price" in too_much.text
    assert "Animals sold" in sold.text and "PR-0901" in sold.text
    with session_scope() as session:
        animal = session.get(Animal, first)
        assert animal is not None and animal.status is AnimalStatus.SOLD
        sale = session.scalar(select(Sale).where(Sale.animal_id == first))
        assert sale is not None and sale.price == Decimal("2500.00")
