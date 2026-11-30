"""Feeder colonies: what there is to feed with, and how much of it is left.

There are two kinds of stock in a feeder room and they cannot be counted the
same way.

*A rodent colony is counted by the litter.* A litter is the thing that ages: the
pinkies born three weeks ago are hoppers now, and nobody moved them from one
box to another to make that true. So what is left of a litter is the number
born plus every movement written against it, and which size that number belongs
to is worked out from the litter's age today. A movement carries the size the
animals were at the time it was written, because a record of six fuzzies taken
out in March should still read as fuzzies in June — but it is the litter, not
the movement, that says what is in the room now.

*A roach bin and a box of bought crickets are counted by their movements.* The
stock of one size is the sum of the deltas written against it. Nothing in
either box grows into a different line on the list as far as the records are
concerned; a dubia bin is an estimate corrected by counting it, which is what
the specification asks for and what a keeper can actually do.

`docs/SPEC.md` gave both formulas for all stock, which cannot both hold: adding
a `birth` movement for a litter would count the litter twice, and leaving it out
would make "the stock is the sum of the deltas" false. The split above is the
resolution, and the specification now says so.

*A batch of crickets is not a table of its own.* A purchase is a movement with a
date and a price, and how many of that purchase are still in the box is worked
out rather than tracked: the oldest crickets are eaten first, so what is left
belongs to the newest purchases. Walking the purchases from the newest backwards
and handing each one its share of what remains gives every batch its remainder,
and the oldest batch with anything left in it is the age the warning is about.
Nothing has to be written down when a cricket is fed off, which is the only way
a count of crickets stays true.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from math import ceil
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import ColonyKind, FeederKind, StockReason
from app.i18n import collation_key, local_text, local_today
from app.models import Colony, FeederItem, FeederSpecies, Litter, StockMovement
from app.settings import get_settings

# The colony kinds that hold each kind of feeder, so a screen can offer only
# the kinds that make sense for the species being kept.
KINDS_FOR: Final[dict[FeederKind, tuple[ColonyKind, ...]]] = {
    FeederKind.RODENT: (ColonyKind.RODENT_BREEDING, ColonyKind.RODENT_GROWOUT),
    FeederKind.ROACH: (ColonyKind.ROACH,),
    FeederKind.CRICKET: (ColonyKind.CRICKET_STORAGE,),
}

# What a keeper writes down against a colony by hand. Feeding writes its own
# movement, in the same transaction as the event, and is not one of these.
BY_HAND: Final[frozenset[StockReason]] = frozenset(
    {
        StockReason.BIRTH,
        StockReason.PURCHASE,
        StockReason.HARVEST,
        StockReason.DEATH,
        StockReason.CULL,
        StockReason.CENSUS,
        StockReason.TRANSFER,
    }
)

# Losses: the same movement with a different word for it on the screen.
LOSSES: Final[tuple[StockReason, ...]] = (StockReason.DEATH, StockReason.CULL)

# The size code of a box of mixed sizes. It is a size of its own because what
# is in it cannot honestly be split; a size that runs short can draw on it
# (see `stock_of`), and sorting it moves animals into the real sizes.
MIX_SIZE: Final[str] = "mix"

# A litre of the smallest hatchlings is some twenty thousand animals; a figure
# far past that is a slipped keypress, not a smaller cricket.
MAX_PER_LITRE: Final[int] = 100_000
# A litre is shown to the hundredth: ten millilitres of adult crickets is about
# ten of them, as fine as anyone judges a box by eye.
LITRE_STEP: Final[Decimal] = Decimal("0.01")


def pieces_for(litres: Decimal, per_litre: int) -> int:
    """Return how many animals a volume is reckoned at, rounded to a whole one."""
    return int((litres * per_litre).to_integral_value(rounding=ROUND_HALF_UP))


def litres_for(count: int, per_litre: int | None) -> Decimal | None:
    """Return the volume a count is reckoned at, or None for a size not measured so."""
    if not per_litre or per_litre <= 0:
        return None
    return (Decimal(count) / per_litre).quantize(LITRE_STEP, rounding=ROUND_HALF_UP)


def at_midday(day: date) -> datetime:
    """Return an instant on this day that is the same date in any near time zone.

    A movement carries an instant but is entered as a date. Storing it at
    midnight UTC would make it the previous day for a keeper an hour east of
    Greenwich, and a batch bought today would read as bought yesterday.
    """
    return datetime.combine(day, time(hour=12), tzinfo=UTC)


@dataclass(frozen=True)
class LitterStock:
    """One litter, how old it is, and how many of it are left."""

    litter: Litter
    age_days: int
    item: FeederItem | None
    remaining: int

    @property
    def spent(self) -> bool:
        """Whether nothing is left of it."""
        return self.remaining <= 0

    @property
    def negative(self) -> bool:
        """Whether more has been taken out of it than was ever in it."""
        return self.remaining < 0


@dataclass(frozen=True)
class SizeStock:
    """One size of one feeder species, and how much of it there is."""

    item: FeederItem
    quantity: int
    # What the species' mixed box sets aside for this size when it is below
    # its threshold. Zero for the mix itself and for a species without one.
    backup: int = 0

    @property
    def below(self) -> bool:
        """Whether the size on its own is under the threshold the keeper set."""
        return self.item.min_stock > 0 and 0 <= self.quantity < self.item.min_stock

    @property
    def low(self) -> bool:
        """Whether the stock is under the threshold even with the mix counted in."""
        return self.below and self.quantity + self.backup < self.item.min_stock

    @property
    def covered(self) -> bool:
        """Whether the size is under its threshold but the mix makes up the rest."""
        return self.below and not self.low

    @property
    def mix(self) -> bool:
        """Whether this is the box of mixed sizes."""
        return is_mix(self.item)

    @property
    def negative(self) -> bool:
        """Whether the records say there is less than none, which cannot be."""
        return self.quantity < 0

    @property
    def litres(self) -> Decimal | None:
        """Roughly how much of a litre the stock fills, for a size kept by volume."""
        if self.quantity <= 0:
            return None
        return litres_for(self.quantity, self.item.per_litre)

    def share(self, scale: int) -> float:
        """How much of the bar the stock fills, from 0 to 1, on a species' scale."""
        return _fraction(self.quantity, scale)

    def mark(self, scale: int) -> float:
        """Where along the bar the warning threshold sits, from 0 to 1."""
        return _fraction(self.item.min_stock, scale)


def _fraction(value: int, scale: int) -> float:
    if scale <= 0 or value <= 0:
        return 0.0
    return round(min(1.0, value / scale), 4)


# How far past the highest threshold a species' bars reach, so the mark of a
# threshold never sits at the very end of its bar where it cannot be seen.
THRESHOLD_HEADROOM: Final[float] = 1.5


@dataclass(frozen=True)
class SpeciesStock:
    """Every size of one feeder species, in the order they are shown in."""

    species: FeederSpecies
    sizes: list[SizeStock]

    @property
    def total(self) -> int:
        """How many animals of this species are in the room, all sizes."""
        return sum(size.quantity for size in self.sizes)

    @property
    def low(self) -> bool:
        """Whether any size is below its threshold."""
        return any(size.low for size in self.sizes)

    @property
    def scale(self) -> int:
        """The count a full bar stands for, shared by every size of the species.

        One scale per species, so a glance down the bars compares the sizes:
        the largest stock, or half again the highest threshold, whichever is
        more, and never less than one.
        """
        stocks = [size.quantity for size in self.sizes]
        thresholds = [size.item.min_stock for size in self.sizes]
        headroom = ceil(max(thresholds, default=0) * THRESHOLD_HEADROOM)
        return max([*stocks, headroom, 1])

    @property
    def negative(self) -> bool:
        """Whether any size counts to less than none."""
        return any(size.negative for size in self.sizes)

    @property
    def mix(self) -> SizeStock | None:
        """The box of mixed sizes, if the species has one."""
        return next((size for size in self.sizes if size.mix), None)


@dataclass(frozen=True)
class Batch:
    """One purchase, how old it is, and how much of it is still in the box."""

    movement: StockMovement
    item: FeederItem
    age_days: int
    remaining: int

    @property
    def spent(self) -> bool:
        """Whether the batch has been used up."""
        return self.remaining <= 0

    @property
    def stale(self) -> bool:
        """Whether what is left of it has been in the box too long."""
        return not self.spent and self.age_days > get_settings().cricket_max_age_days

    @property
    def litres(self) -> Decimal | None:
        """Roughly how much of a litre is left of it, for a size kept by volume."""
        if self.spent:
            return None
        return litres_for(self.remaining, self.item.per_litre)

    @property
    def bought_litres(self) -> Decimal | None:
        """The volume bought, as written down, or None for a batch bought by count."""
        if self.movement.volume_ml is None:
            return None
        return (Decimal(self.movement.volume_ml) / 1000).quantize(LITRE_STEP)


def is_mix(item: FeederItem) -> bool:
    """Whether a size is the box of mixed sizes."""
    return item.size_code == MIX_SIZE


def _backups(
    feeder: FeederSpecies, sizes: list[FeederItem], quantities: dict[int, int]
) -> dict[int, int]:
    """Share the mixed box out among the sizes that are under their threshold.

    Each animal in the mix is counted once: the smallest short size takes what it
    lacks first, then the next, until the mix is spent. Which size the mix would
    really have fed is not known; smallest first is the order a keeper sorts a
    box in, the small ones being the ones that grow out of their size soonest.
    A rodent has no mix - a litter is one age.
    """
    if feeder.kind is FeederKind.RODENT:
        return {}
    mix = next((item for item in sizes if is_mix(item)), None)
    if mix is None:
        return {}
    left = max(quantities.get(mix.id, 0), 0)
    shares: dict[int, int] = {}
    for item in sizes:
        if left <= 0:
            break
        if is_mix(item) or item.min_stock <= 0:
            continue
        have = quantities.get(item.id, 0)
        if have < 0 or have >= item.min_stock:
            continue
        share = min(item.min_stock - have, left)
        shares[item.id] = share
        left -= share
    return shares


def species(session: Session) -> list[FeederSpecies]:
    """Return every feeder species, by name in the language being read.

    Some thirty are shipped, and a list of that length is read by name: by
    code, "Cricket" sat between the dubia and the mouse for no reason a
    keeper could see.
    """
    return sorted(
        session.scalars(select(FeederSpecies)),
        key=lambda row: (collation_key(local_text(row.name_i18n)), row.code),
    )


def items_of(session: Session, species_id: int) -> list[FeederItem]:
    """Return the sizes of one feeder species, smallest first."""
    return list(
        session.scalars(
            select(FeederItem)
            .where(FeederItem.species_id == species_id)
            .order_by(FeederItem.sort_order, FeederItem.id)
        )
    )


def size_for_age(items: list[FeederItem], age_days: int) -> FeederItem | None:
    """Return the size a rodent of this age belongs to, if the sizes say so.

    The last size carries no upper age: an animal that reaches it stays there.
    A species whose sizes have no ages at all — a roach, a cricket — has no
    answer to this question, and says so.
    """
    for item in items:
        if item.age_from_days is None:
            continue
        if age_days < item.age_from_days:
            continue
        if item.age_to_days is None or age_days <= item.age_to_days:
            return item
    return None


def born_for_size(item: FeederItem | None, today: date) -> date | None:
    """Return the day young of this size were born about: the middle of its ages.

    A size with no ages (a size bought by weight) gives no day, and the open
    top of the last size is read as a fortnight past its start.
    """
    if item is None or item.age_from_days is None:
        return None
    upper = item.age_to_days if item.age_to_days is not None else item.age_from_days + 14
    return today - timedelta(days=(item.age_from_days + upper) // 2)


def colonies(session: Session, *, active_only: bool = False) -> list[Colony]:
    """Return the colonies, by name."""
    statement = select(Colony).order_by(Colony.name)
    if active_only:
        statement = statement.where(Colony.active.is_(True))
    return list(session.scalars(statement))


def has_history(session: Session, colony_id: int) -> bool:
    """Whether anything has ever been written against this colony.

    A colony nobody has written to is a name typed wrong, and taking it away
    loses nothing. The moment a litter or a movement points at it, the numbers
    on the stock screen were counted from those rows, so the colony is closed
    rather than removed — the same distinction the collection already makes
    between archiving an animal and deleting one.
    """
    litter = session.scalar(select(Litter.id).where(Litter.colony_id == colony_id).limit(1))
    if litter is not None:
        return True
    movement = session.scalar(
        select(StockMovement.id).where(StockMovement.colony_id == colony_id).limit(1)
    )
    return movement is not None


def delete_colony(session: Session, colony: Colony) -> bool:
    """Take a colony away, but only while nothing has been written against it.

    Returns whether it went. A colony with records is left exactly as it was,
    so a caller that ignores the answer cannot lose anything by it.
    """
    if has_history(session, colony.id):
        return False
    session.delete(colony)
    session.flush()
    return True


def movements_of(session: Session, colony_id: int, limit: int | None = None) -> list[StockMovement]:
    """Return what has been written against one colony, most recent first."""
    statement = (
        select(StockMovement)
        .where(StockMovement.colony_id == colony_id)
        .order_by(StockMovement.ts.desc(), StockMovement.id.desc())
    )
    if limit is not None:
        statement = statement.limit(limit)
    return list(session.scalars(statement))


def _litter_movements(session: Session, litter_ids: list[int]) -> dict[int, int]:
    """Return the sum of the deltas written against each litter."""
    sums: dict[int, int] = dict.fromkeys(litter_ids, 0)
    if not litter_ids:
        return sums
    for movement in session.scalars(
        select(StockMovement).where(StockMovement.litter_id.in_(litter_ids))
    ):
        if movement.litter_id is not None:
            sums[movement.litter_id] = sums.get(movement.litter_id, 0) + movement.delta
    return sums


def litters_of(
    session: Session,
    colony_id: int,
    items: list[FeederItem] | None = None,
    today: date | None = None,
    *,
    include_spent: bool = False,
) -> list[LitterStock]:
    """Return the litters of one colony, youngest first, with what is left."""
    day = today or local_today()
    colony = session.get(Colony, colony_id)
    if colony is None:
        return []
    sizes = items if items is not None else items_of(session, colony.species_id)
    rows = list(
        session.scalars(
            select(Litter)
            .where(Litter.colony_id == colony_id)
            .order_by(Litter.born_date.desc(), Litter.id.desc())
        )
    )
    moved = _litter_movements(session, [row.id for row in rows])

    found: list[LitterStock] = []
    for row in rows:
        age_days = (day - row.born_date).days
        remaining = row.count_born + moved.get(row.id, 0)
        entry = LitterStock(
            litter=row,
            age_days=age_days,
            item=size_for_age(sizes, age_days),
            remaining=remaining,
        )
        if include_spent or not entry.spent or entry.negative:
            found.append(entry)
    return found


def _rodent_quantities(
    session: Session, species_id: int, items: list[FeederItem], today: date
) -> dict[int, int]:
    """Return how many rodents of each size the litters add up to."""
    quantities: dict[int, int] = {item.id: 0 for item in items}
    for colony in session.scalars(select(Colony).where(Colony.species_id == species_id)):
        for entry in litters_of(session, colony.id, items, today):
            if entry.item is None:
                continue
            quantities[entry.item.id] = quantities.get(entry.item.id, 0) + entry.remaining
    return quantities


def _movement_quantities(session: Session, items: list[FeederItem]) -> dict[int, int]:
    """Return the sum of the deltas written against each size."""
    quantities: dict[int, int] = {item.id: 0 for item in items}
    if not quantities:
        return quantities
    for movement in session.scalars(
        select(StockMovement).where(StockMovement.feeder_item_id.in_(list(quantities)))
    ):
        quantities[movement.feeder_item_id] += movement.delta
    return quantities


def colony_quantities(session: Session, colony_id: int) -> dict[int, int]:
    """Return the sum of the deltas written against each size in one colony.

    The stock screen counts a roach or cricket size across every bin, which is
    what there is to feed with. A feed has to be taken out of one bin, and this
    is what each bin holds.
    """
    quantities: dict[int, int] = {}
    for movement in session.scalars(
        select(StockMovement).where(StockMovement.colony_id == colony_id)
    ):
        quantities[movement.feeder_item_id] = (
            quantities.get(movement.feeder_item_id, 0) + movement.delta
        )
    return quantities


def stock_of(
    session: Session,
    feeder: FeederSpecies,
    items: list[FeederItem] | None = None,
    today: date | None = None,
) -> SpeciesStock:
    """Return every size of one feeder species and how much of it there is."""
    sizes = items if items is not None else items_of(session, feeder.id)
    day = today or local_today()
    if feeder.kind is FeederKind.RODENT:
        quantities = _rodent_quantities(session, feeder.id, sizes, day)
    else:
        quantities = _movement_quantities(session, sizes)
    backups = _backups(feeder, sizes, quantities)
    return SpeciesStock(
        species=feeder,
        sizes=[
            SizeStock(
                item=item,
                quantity=quantities.get(item.id, 0),
                backup=backups.get(item.id, 0),
            )
            for item in sizes
        ],
    )


def stock(session: Session, today: date | None = None) -> list[SpeciesStock]:
    """Return the whole feeder stock, one block per species."""
    day = today or local_today()
    return [stock_of(session, feeder, None, day) for feeder in species(session)]


def batches_of(
    session: Session,
    species_id: int,
    items: list[FeederItem] | None = None,
    today: date | None = None,
    *,
    include_spent: bool = False,
) -> list[Batch]:
    """Return the purchases of one feeder species, newest first, with remainders.

    The oldest stock is used first, so what is left in the box belongs to the
    newest purchases. Each purchase is handed its share of what remains, from
    the newest backwards; the ones the remainder does not reach are spent.
    """
    day = today or local_today()
    sizes = items if items is not None else items_of(session, species_id)
    by_id = {item.id: item for item in sizes}
    if not by_id:
        return []

    remaining_by_item = {
        item_id: max(quantity, 0)
        for item_id, quantity in _movement_quantities(session, sizes).items()
    }
    purchases = list(
        session.scalars(
            select(StockMovement)
            .where(
                StockMovement.feeder_item_id.in_(list(by_id)),
                StockMovement.reason == StockReason.PURCHASE,
            )
            .order_by(StockMovement.ts.desc(), StockMovement.id.desc())
        )
    )

    found: list[Batch] = []
    for movement in purchases:
        left = remaining_by_item.get(movement.feeder_item_id, 0)
        mine = min(left, movement.delta)
        remaining_by_item[movement.feeder_item_id] = left - mine
        batch = Batch(
            movement=movement,
            item=by_id[movement.feeder_item_id],
            age_days=(day - movement.ts.date()).days,
            remaining=mine,
        )
        if include_spent or not batch.spent:
            found.append(batch)
    return found


def oldest_live_batch(
    session: Session,
    species_id: int,
    items: list[FeederItem] | None = None,
    today: date | None = None,
) -> Batch | None:
    """Return the oldest purchase that still has crickets in it."""
    live = batches_of(session, species_id, items, today)
    return live[-1] if live else None


def record(
    session: Session,
    colony: Colony,
    item: FeederItem,
    delta: int,
    reason: StockReason,
    *,
    litter: Litter | None = None,
    ts: datetime | None = None,
    unit_price: Decimal | None = None,
    price_total: Decimal | None = None,
    volume_ml: int | None = None,
    supplier: str | None = None,
    user: str | None = None,
    note: str | None = None,
    event_id: int | None = None,
) -> StockMovement:
    """Write one change to the stock down."""
    movement = StockMovement(
        colony_id=colony.id,
        feeder_item_id=item.id,
        litter_id=litter.id if litter is not None else None,
        delta=delta,
        reason=reason,
        ts=ts or datetime.now(UTC),
        unit_price=unit_price,
        price_total=price_total,
        volume_ml=volume_ml,
        supplier=(supplier or None),
        user=(user or None),
        note=(note or None),
        event_id=event_id,
    )
    session.add(movement)
    session.flush()
    return movement


class SaleError(ValueError):
    """A sale the stock cannot cover: fewer of the size than were sold."""

    def __init__(self, available: int) -> None:
        super().__init__(f"only {available} available")
        self.available = available


def sell(
    session: Session,
    colony: Colony,
    item: FeederItem,
    count: int,
    *,
    day: date,
    price_total: Decimal | None = None,
    buyer: str | None = None,
    note: str | None = None,
    user: str | None = None,
    sale_ref: str | None = None,
) -> list[StockMovement]:
    """Write a sale of feeders out of one colony; see `sell_from`."""
    return sell_from(
        session,
        [colony],
        item,
        count,
        day=day,
        price_total=price_total,
        buyer=buyer,
        note=note,
        user=user,
        sale_ref=sale_ref,
    )


def available_from(
    session: Session, colonies: list[Colony], item: FeederItem, day: date
) -> list[tuple[Colony, Litter | None, int]]:
    """Return where a size can be sold from, in the order it is taken.

    Rodents are counted by their litters, so a sale of hoppers is taken out of
    the litters that are hoppers on the day, the oldest first wherever they
    are; everything else comes out of the size's count in each bin, the
    fullest bin first.
    """
    feeder = session.get(FeederSpecies, item.species_id)
    found: list[tuple[Colony, Litter | None, int]] = []
    if feeder is not None and feeder.kind is FeederKind.RODENT:
        entries = [
            (colony, entry)
            for colony in colonies
            for entry in litters_of(session, colony.id, None, day)
            if entry.item is not None and entry.item.id == item.id and entry.remaining > 0
        ]
        entries.sort(key=lambda pair: (pair[1].litter.born_date, pair[1].litter.id))
        return [(colony, entry.litter, entry.remaining) for colony, entry in entries]
    for colony in colonies:
        held = colony_quantities(session, colony.id).get(item.id, 0)
        if held > 0:
            found.append((colony, None, held))
    found.sort(key=lambda part: -part[2])
    return found


def sell_from(
    session: Session,
    colonies: list[Colony],
    item: FeederItem,
    count: int,
    *,
    day: date,
    price_total: Decimal | None = None,
    buyer: str | None = None,
    note: str | None = None,
    user: str | None = None,
    sale_ref: str | None = None,
) -> list[StockMovement]:
    """Write a sale of feeders out of the colonies given, with what it brought in.

    The sale is split over the litters or bins that hold the size (see
    `available_from`), and the price is shared out by the count so that the
    parts add up to what was paid. Nothing is written when the stock cannot
    cover the sale: SaleError says how many there are.
    """
    sources = available_from(session, colonies, item, day)
    available = sum(held for _, _, held in sources)
    if available < count:
        raise SaleError(available)
    moment = at_midday(day)
    parts: list[tuple[Colony, Litter | None, int]] = []
    left = count
    for colony, litter, held in sources:
        if left == 0:
            break
        take = min(left, held)
        parts.append((colony, litter, take))
        left -= take
    written: list[StockMovement] = []
    shared = Decimal("0.00")
    for index, (colony, litter, take) in enumerate(parts):
        price: Decimal | None = None
        if price_total is not None:
            if index == len(parts) - 1:
                price = price_total - shared
            else:
                price = (price_total * take / count).quantize(Decimal("0.01"))
                shared += price
        movement = record(
            session,
            colony,
            item,
            -take,
            StockReason.SALE,
            litter=litter,
            ts=moment,
            price_total=price,
            supplier=buyer,
            user=user,
            note=note,
        )
        movement.sale_ref = sale_ref
        written.append(movement)
    session.flush()
    return written


def add_litter(
    session: Session,
    colony: Colony,
    born_date: date,
    count_born: int,
    note: str | None = None,
) -> Litter:
    """Write down a litter.

    No movement is written for the birth. What is left of a litter is the number
    born plus the movements against it, so a `birth` movement would count every
    animal twice.
    """
    litter = Litter(
        colony_id=colony.id,
        born_date=born_date,
        count_born=count_born,
        note=(note or None),
    )
    session.add(litter)
    session.flush()
    return litter


def sort_mix(
    session: Session,
    colony: Colony,
    mix: FeederItem,
    target: FeederItem,
    count: int,
    *,
    ts: datetime | None = None,
    volume_ml: int | None = None,
    user: str | None = None,
    note: str | None = None,
) -> tuple[StockMovement, StockMovement]:
    """Move animals sorted out of the mixed box into a size of their own.

    Two movements, out of the mix and into the size, so the species' total does
    not change and the history says where each came from. What was sorted is
    no longer in a purchase of its size, so it carries no batch age; it belongs
    to the mix's purchases until it is sorted, and to nothing dated after.
    """
    moment = ts or datetime.now(UTC)
    taken = record(
        session,
        colony,
        mix,
        -count,
        StockReason.TRANSFER,
        ts=moment,
        user=user,
        note=note,
    )
    added = record(
        session,
        colony,
        target,
        count,
        StockReason.TRANSFER,
        ts=moment,
        volume_ml=volume_ml,
        user=user,
        note=note,
    )
    return taken, added


def count_size(
    session: Session,
    colony: Colony,
    item: FeederItem,
    counted: int,
    *,
    today: date | None = None,
    user: str | None = None,
    note: str | None = None,
) -> StockMovement | None:
    """Write the difference between a count and what the records say.

    A count that agrees with the records writes nothing: a movement of zero is a
    line of history that says nothing happened.
    """
    day = today or local_today()
    feeder = session.get(FeederSpecies, colony.species_id)
    if feeder is None:
        return None
    sizes = stock_of(session, feeder, None, day).sizes
    current = next((size.quantity for size in sizes if size.item.id == item.id), 0)
    difference = counted - current
    if difference == 0:
        return None
    return record(
        session,
        colony,
        item,
        difference,
        StockReason.CENSUS,
        ts=at_midday(day),
        user=user,
        note=note,
    )


def count_litter(
    session: Session,
    colony: Colony,
    litter: Litter,
    item: FeederItem,
    counted: int,
    *,
    today: date | None = None,
    user: str | None = None,
    note: str | None = None,
) -> StockMovement | None:
    """Write the difference between a count of one litter and its records."""
    day = today or local_today()
    entry = next(
        (
            found
            for found in litters_of(session, colony.id, None, day, include_spent=True)
            if found.litter.id == litter.id
        ),
        None,
    )
    if entry is None:
        return None
    difference = counted - entry.remaining
    if difference == 0:
        return None
    return record(
        session,
        colony,
        item,
        difference,
        StockReason.CENSUS,
        litter=litter,
        ts=at_midday(day),
        user=user,
        note=note,
    )


__all__ = [
    "BY_HAND",
    "KINDS_FOR",
    "LITRE_STEP",
    "LOSSES",
    "MAX_PER_LITRE",
    "MIX_SIZE",
    "THRESHOLD_HEADROOM",
    "Batch",
    "LitterStock",
    "SaleError",
    "SizeStock",
    "SpeciesStock",
    "add_litter",
    "at_midday",
    "available_from",
    "batches_of",
    "born_for_size",
    "colonies",
    "colony_quantities",
    "count_litter",
    "count_size",
    "delete_colony",
    "has_history",
    "is_mix",
    "items_of",
    "litres_for",
    "litters_of",
    "movements_of",
    "oldest_live_batch",
    "pieces_for",
    "record",
    "sell",
    "sell_from",
    "size_for_age",
    "sort_mix",
    "species",
    "stock",
    "stock_of",
]
