"""The shop: selling feeders from one place, at the keeper's own prices.

A sale is an order: one buyer, one day, any number of sizes. Each size is
taken out of the stock wherever it is - the oldest litter that is that size
today, or the bins that hold it - and every movement it writes carries the
same reference, so the order is listed and taken back as one. The price list
is a price a piece for a size; an order line starts at it and may be changed.

Animals are sold from their own cards (their papers, the reservation, the
advert); the shop lists those on offer and those sold beside the feeders.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Final

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import feeders
from app.enums import AnimalStatus, StockReason
from app.i18n import N_, gettext, local_day, local_text, local_today
from app.models import (
    Animal,
    Colony,
    FeederItem,
    FeederPrice,
    FeederSpecies,
    Sale,
    Species,
    StockMovement,
)

MAX_PRICE: Final[Decimal] = Decimal("1000000")
MAX_COUNT: Final[int] = 100000
MAX_BUYER: Final[int] = 128
MAX_NOTE: Final[int] = 500
HISTORY: Final[int] = 60

ERROR_PRICE: Final[str] = N_("A price is a number from 0, with up to two decimal places.")
ERROR_COUNT: Final[str] = N_("Write how many as a whole number from 0.")
ERROR_EMPTY: Final[str] = N_("Write how many of at least one size are sold.")
ERROR_STOCK: Final[str] = N_(
    "There are only %(count)s of %(size)s by the records. Correct the count first."
)


class ShopError(ValueError):
    """An order the form describes cannot be written."""

    def __init__(self, message: str, field: str) -> None:
        super().__init__(message)
        self.message = message
        self.field = field


@dataclass(frozen=True)
class Row:
    """One size as the order form offers it."""

    item: FeederItem
    available: int
    price: Decimal | None


@dataclass(frozen=True)
class Block:
    """One feeder species the keeper keeps, with every size it has."""

    species: FeederSpecies
    rows: list[Row]

    @property
    def available(self) -> int:
        """How many of the species can be sold, all sizes."""
        return sum(row.available for row in self.rows)


@dataclass(frozen=True)
class Line:
    """One size of an order: how many and what they brought in."""

    item: FeederItem | None
    count: int
    amount: Decimal | None


@dataclass
class Order:
    """One sale as the history shows it."""

    ref: str
    day: date
    buyer: str | None
    note: str | None
    lines: list[Line] = field(default_factory=list)

    @property
    def total(self) -> Decimal | None:
        """What the order brought in, when any line has a price."""
        priced = [line.amount for line in self.lines if line.amount is not None]
        return sum(priced, Decimal("0.00")) if priced else None

    @property
    def count(self) -> int:
        """How many animals went, all sizes."""
        return sum(line.count for line in self.lines)


@dataclass(frozen=True)
class Wanted:
    """One line of an order as the form gave it, checked."""

    item: FeederItem
    count: int
    unit_price: Decimal | None


def price_of(raw: object) -> Decimal | None:
    """Read a price from a form: empty is none, decimal comma allowed."""
    text = str(raw or "").strip().replace(" ", "").replace(",", ".")
    if not text:
        return None
    try:
        value = Decimal(text)
    except InvalidOperation as error:
        raise ShopError(gettext(ERROR_PRICE), "price") from error
    if not value.is_finite() or value < 0 or value >= MAX_PRICE or value != round(value, 2):
        raise ShopError(gettext(ERROR_PRICE), "price")
    return value.quantize(Decimal("0.01"))


def count_of(raw: object) -> int:
    """Read how many from a form: empty is none."""
    text = str(raw or "").strip()
    if not text:
        return 0
    if not text.isdigit() or int(text) > MAX_COUNT:
        raise ShopError(gettext(ERROR_COUNT), "count")
    return int(text)


def prices(session: Session) -> dict[int, Decimal]:
    """Return the price list: a price a piece by size."""
    return {row.feeder_item_id: row.price for row in session.scalars(select(FeederPrice))}


def set_price(session: Session, item: FeederItem, price: Decimal | None) -> None:
    """Set or clear the price of one size."""
    row = session.scalar(select(FeederPrice).where(FeederPrice.feeder_item_id == item.id))
    if price is None:
        if row is not None:
            session.delete(row)
    elif row is None:
        session.add(FeederPrice(feeder_item_id=item.id, price=price))
    else:
        row.price = price
    session.flush()


def _active_by_species(session: Session) -> dict[int, list[Colony]]:
    kept: dict[int, list[Colony]] = defaultdict(list)
    for colony in session.scalars(
        select(Colony).where(Colony.active.is_(True)).order_by(Colony.name)
    ):
        kept[colony.species_id].append(colony)
    return kept


def offer(session: Session, today: date | None = None) -> list[Block]:
    """Return what can be sold: every size of every species a colony keeps."""
    day = today or local_today()
    listed = prices(session)
    blocks: list[Block] = []
    for species_id, colonies in _active_by_species(session).items():
        species = session.get(FeederSpecies, species_id)
        if species is None:
            continue
        rows = [
            Row(
                item=item,
                available=sum(
                    held for _, _, held in feeders.available_from(session, colonies, item, day)
                ),
                price=listed.get(item.id),
            )
            for item in feeders.items_of(session, species_id)
        ]
        blocks.append(Block(species=species, rows=rows))
    return sorted(blocks, key=lambda block: block.species.code)


def sell(
    session: Session,
    wanted: list[Wanted],
    *,
    day: date,
    buyer: str | None = None,
    note: str | None = None,
    user: str | None = None,
) -> str:
    """Write one order and return its reference; nothing is written if a size falls short."""
    lines = [line for line in wanted if line.count > 0]
    if not lines:
        raise ShopError(gettext(ERROR_EMPTY), "count")
    kept = _active_by_species(session)
    for line in lines:
        held = sum(
            amount
            for _, _, amount in feeders.available_from(
                session, kept.get(line.item.species_id, []), line.item, day
            )
        )
        if held < line.count:
            raise ShopError(
                gettext(ERROR_STOCK) % {"count": held, "size": local_text(line.item.name_i18n)},
                f"count.{line.item.id}",
            )
    ref = str(uuid.uuid4())
    for line in lines:
        total = None if line.unit_price is None else line.unit_price * line.count
        feeders.sell_from(
            session,
            kept.get(line.item.species_id, []),
            line.item,
            line.count,
            day=day,
            price_total=total,
            buyer=(buyer or "")[:MAX_BUYER] or None,
            note=(note or "")[:MAX_NOTE] or None,
            user=user,
            sale_ref=ref,
        )
    return ref


def history(session: Session, limit: int = HISTORY) -> list[Order]:
    """Return the feeder sales, newest first, each order once."""
    movements = list(
        session.scalars(
            select(StockMovement)
            .where(StockMovement.reason == StockReason.SALE)
            .order_by(StockMovement.ts.desc(), StockMovement.id.desc())
        )
    )
    items = {item.id: item for item in session.scalars(select(FeederItem))}
    orders: dict[str, Order] = {}
    for movement in movements:
        ref = movement.sale_ref or f"m{movement.id}"
        order = orders.get(ref)
        if order is None:
            if len(orders) >= limit:
                continue
            order = Order(
                ref=ref,
                day=local_day(movement.ts),
                buyer=movement.supplier,
                note=movement.note,
            )
            orders[ref] = order
        item = items.get(movement.feeder_item_id)
        merged = next((line for line in order.lines if line.item is item), None)
        amount = movement.price_total
        if merged is None:
            order.lines.append(Line(item=item, count=-movement.delta, amount=amount))
        else:
            order.lines[order.lines.index(merged)] = Line(
                item=item,
                count=merged.count - movement.delta,
                amount=(
                    None
                    if merged.amount is None and amount is None
                    else (merged.amount or Decimal(0)) + (amount or Decimal(0))
                ),
            )
    return list(orders.values())


def remove(session: Session, ref: str) -> int:
    """Take a sale back: its movements go, and the animals count as in stock again."""
    if ref.startswith("m") and ref[1:].isdigit():
        condition = StockMovement.id == int(ref[1:])
    else:
        condition = StockMovement.sale_ref == ref
    result = session.execute(
        delete(StockMovement).where(condition, StockMovement.reason == StockReason.SALE)
    )
    session.flush()
    return int(getattr(result, "rowcount", 0) or 0)


@dataclass(frozen=True)
class AnimalRow:
    """One animal as the shop lists it: what it is, and where its sale stands."""

    animal: Animal
    species: Species | None
    morph: str
    sale: Sale | None


def _rows(session: Session, animals: list[Animal]) -> list[AnimalRow]:
    from app.animals import carried_genes
    from app.morphs import compose_morph_name, load_naming

    if not animals:
        return []
    carried = carried_genes(session, [animal.id for animal in animals])
    naming = load_naming(session)
    species = {item.id: item for item in session.scalars(select(Species))}
    sales = {
        sale.animal_id: sale
        for sale in session.scalars(
            select(Sale).where(Sale.animal_id.in_([animal.id for animal in animals]))
        )
    }
    return [
        AnimalRow(
            animal=animal,
            species=species.get(animal.species_id),
            morph=compose_morph_name(carried.get(animal.id, []), naming),
            sale=sales.get(animal.id),
        )
        for animal in animals
    ]


def for_sale(session: Session) -> list[AnimalRow]:
    """Return the animals on offer and reserved, reserved first."""
    found = list(
        session.scalars(
            select(Animal)
            .where(
                Animal.deleted_at.is_(None),
                Animal.status.in_({AnimalStatus.FOR_SALE, AnimalStatus.RESERVED}),
            )
            .order_by(Animal.status.desc(), Animal.uid)
        )
    )
    return _rows(session, found)


def offerable(session: Session) -> list[AnimalRow]:
    """Return the animals that can be put up for sale: young first, then the rest."""
    order = {AnimalStatus.JUVENILE: 0, AnimalStatus.HOLDBACK: 1, AnimalStatus.BREEDING: 2}
    found = sorted(
        session.scalars(
            select(Animal).where(Animal.deleted_at.is_(None), Animal.status.in_(set(order)))
        ),
        key=lambda animal: (order[animal.status], animal.species_id, animal.uid),
    )
    return _rows(session, found)


def animals_on_offer(session: Session) -> list[tuple[Animal, Sale | None]]:
    """Return the animals for sale or reserved, with their sale."""
    found = list(
        session.scalars(
            select(Animal)
            .where(
                Animal.deleted_at.is_(None),
                Animal.status.in_({AnimalStatus.FOR_SALE, AnimalStatus.RESERVED}),
            )
            .order_by(Animal.uid)
        )
    )
    sales = {
        sale.animal_id: sale
        for sale in session.scalars(
            select(Sale).where(Sale.animal_id.in_([animal.id for animal in found]))
        )
    }
    return [(animal, sales.get(animal.id)) for animal in found]


def animals_sold(session: Session, limit: int = HISTORY) -> list[tuple[Animal, Sale]]:
    """Return the animals sold, newest first."""
    rows = session.execute(
        select(Animal, Sale)
        .join(Sale, Sale.animal_id == Animal.id)
        .where(Sale.sold_at.is_not(None))
        .order_by(Sale.sold_at.desc())
        .limit(limit)
    ).all()
    return [(animal, sale) for animal, sale in rows]


__all__ = [
    "AnimalRow",
    "Block",
    "Line",
    "Order",
    "Row",
    "ShopError",
    "Wanted",
    "animals_on_offer",
    "animals_sold",
    "count_of",
    "for_sale",
    "history",
    "offer",
    "offerable",
    "price_of",
    "prices",
    "remove",
    "sell",
    "set_price",
]
