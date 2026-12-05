"""Correcting a feeder colony: its breeding group, its litters, its records, the colony itself.

`app.feeders` writes the stock down and counts it. This module is for what a
keeper needs once the records exist: who breeds in the bin (males, females,
adults not sexed), how the colony breeds, and putting right what was written
wrong - a litter of eleven typed as one hundred and eleven, a purchase on the
wrong day, a colony set up twice.

Two rules keep the counts honest. A record a feed wrote belongs to that feed,
so it is changed or removed where the feed is, on the animal; here it is only
shown. And a colony taken away takes everything written against it, so the
stock screen never counts animals from a bin that no longer exists.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Final

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app import colony_care, feeders
from app.digits import is_whole
from app.enums import StockReason
from app.i18n import N_, gettext
from app.models import Colony, ColonyBreeders, Litter, StockMovement

MAX_ADULTS: Final[int] = 10_000
MAX_NOTE: Final[int] = 500
MAX_NOTES: Final[int] = 4000
MAX_SUPPLIER: Final[int] = 128
# How far back the breeding figures look.
STATS_DAYS: Final[int] = 365
RECENT_DAYS: Final[int] = 90

ERROR_COUNT: Final[str] = N_("Write a whole number from 0 to 10000.")
ERROR_NOBODY: Final[str] = N_("Write at least one adult, or a note why the group is empty.")
ERROR_DAY: Final[str] = N_("Pick a day, not after today.")
ERROR_AMOUNT: Final[str] = N_("Write a whole number other than 0.")
ERROR_PRICE: Final[str] = N_("Write an amount, like 395 or 89.50.")
ERROR_BORN: Final[str] = N_("Write how many were born, at least 1.")
ERROR_FROM_LITTER: Final[str] = N_(
    "The litter does not have that many left. Lower the number or pick no litter."
)
ERROR_FEED: Final[str] = N_(
    "This was written by a feed. Change or remove the feed on the animal's card."
)
ERROR_TARGET: Final[str] = N_("Pick another colony of the same species.")
ERROR_MOVE_COUNT: Final[str] = N_("Write how many to move, from 1 to what is left of the litter.")
ERROR_LITTER_MOVE: Final[str] = N_(
    "Young moved to another cage or kept back for breeding: move them back instead."
)
ERROR_FED_FROM: Final[str] = N_(
    "Animals of this litter were fed. Remove those feeds first, or correct the litter instead."
)


class RecordError(ValueError):
    """A correction that cannot be made, carrying what to tell the keeper and where."""

    def __init__(self, message: str, key: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.key = key


def _whole(raw: object, key: str, *, upper: int = MAX_ADULTS) -> int:
    text = str(raw or "0").strip() or "0"
    if not is_whole(text) or not 0 <= int(text) <= upper:
        raise RecordError(gettext(ERROR_COUNT), key)
    return int(text)


def _day(raw: object, today: date) -> date:
    text = str(raw or "").strip()
    if not text:
        return today
    try:
        day = date.fromisoformat(text)
    except ValueError as error:
        raise RecordError(gettext(ERROR_DAY), "day") from error
    if day > today or day.year < 2000:
        raise RecordError(gettext(ERROR_DAY), "day")
    return day


def _money(raw: object) -> Decimal | None:
    text = str(raw or "").strip().replace(" ", "").replace(",", ".")
    if not text:
        return None
    try:
        value = Decimal(text)
    except InvalidOperation as error:
        raise RecordError(gettext(ERROR_PRICE), "price_total") from error
    if not value.is_finite() or value < 0 or value > Decimal("10000000"):
        raise RecordError(gettext(ERROR_PRICE), "price_total")
    return value.quantize(Decimal("0.01"))


def day_of(raw: object, today: date) -> date:
    """Read a day from a form, today when empty; refuse a future or impossible one."""
    return _day(raw, today)


def money_of(raw: object) -> Decimal | None:
    """Read an amount of money from a form, None when empty."""
    return _money(raw)


def _note(raw: object, limit: int = MAX_NOTE) -> str | None:
    text = str(raw or "").strip()
    return text[:limit] if text else None


# The breeding group


@dataclass(frozen=True)
class Group:
    """The breeding group as it stands, with how it came to be."""

    current: ColonyBreeders | None
    history: list[ColonyBreeders]

    @property
    def males(self) -> int:
        """Males in the group today."""
        return self.current.males if self.current else 0

    @property
    def females(self) -> int:
        """Females in the group today."""
        return self.current.females if self.current else 0

    @property
    def unsexed(self) -> int:
        """Adults not sexed in the group today."""
        return self.current.unsexed if self.current else 0

    @property
    def total(self) -> int:
        """Every adult in the group today."""
        return self.males + self.females + self.unsexed

    @property
    def notation(self) -> str:
        """The group the way keepers write it: males.females.unsexed."""
        return f"{self.males}.{self.females}.{self.unsexed}"


def group_of(session: Session, colony_id: int) -> Group:
    """Return the breeding group of a colony and its history, newest first."""
    rows = list(
        session.scalars(
            select(ColonyBreeders)
            .where(ColonyBreeders.colony_id == colony_id)
            .order_by(ColonyBreeders.day.desc(), ColonyBreeders.id.desc())
        )
    )
    return Group(current=rows[0] if rows else None, history=rows)


def set_group(
    session: Session,
    colony: Colony,
    data: Any,  # noqa: ANN401
    today: date,
) -> ColonyBreeders:
    """Write the breeding group from a day on.

    With a litter picked, the adults added to the group since the last entry
    are taken out of that litter, so they are not counted twice - once as
    breeders and once as hoppers in the stock.
    """
    males = _whole(data.get("males"), "males")
    females = _whole(data.get("females"), "females")
    unsexed = _whole(data.get("unsexed"), "unsexed")
    note = _note(data.get("note"))
    if males + females + unsexed == 0 and note is None:
        raise RecordError(gettext(ERROR_NOBODY), "males")
    day = _day(data.get("day"), today)
    litter: Litter | None = None
    raw_litter = data.get("litter_id")
    if is_whole(raw_litter):
        litter = session.get(Litter, int(str(raw_litter)))
        if litter is None or litter.colony_id != colony.id:
            litter = None
    before = group_of(session, colony.id)
    entry = ColonyBreeders(
        colony_id=colony.id,
        day=day,
        males=males,
        females=females,
        unsexed=unsexed,
        litter_id=litter.id if litter else None,
        note=note,
    )
    session.add(entry)
    session.flush()
    if litter is not None:
        added = (males + females + unsexed) - before.total
        if added > 0:
            left = _litter_left(session, colony, litter, today)
            if left is None or added > left.remaining:
                raise RecordError(gettext(ERROR_FROM_LITTER), "litter_id")
            if left.item is not None:
                feeders.record(
                    session,
                    colony,
                    left.item,
                    -added,
                    StockReason.TRANSFER,
                    litter=litter,
                    ts=feeders.at_midday(day),
                    note=gettext("Kept back for breeding"),
                )
    return entry


def remove_group_entry(session: Session, entry: ColonyBreeders) -> None:
    """Forget one entry of the group's history, typed by mistake."""
    session.delete(entry)
    session.flush()


def _litter_left(
    session: Session, colony: Colony, litter: Litter, today: date
) -> feeders.LitterStock | None:
    return next(
        (
            found
            for found in feeders.litters_of(session, colony.id, None, today, include_spent=True)
            if found.litter.id == litter.id
        ),
        None,
    )


# How the colony breeds


@dataclass(frozen=True)
class Breeding:
    """How a rodent colony has bred over the last year."""

    litters_year: int
    born_year: int
    litters_recent: int
    born_recent: int
    last_born: date | None
    females: int

    @property
    def average(self) -> Decimal | None:
        """Young per litter over the year."""
        if not self.litters_year:
            return None
        return (Decimal(self.born_year) / self.litters_year).quantize(Decimal("0.1"))

    @property
    def per_female_month(self) -> Decimal | None:
        """Young per female per month, over the last three months."""
        if not self.females:
            return None
        months = Decimal(RECENT_DAYS) / Decimal(30)
        return (Decimal(self.born_recent) / self.females / months).quantize(Decimal("0.1"))


def breeding(session: Session, colony: Colony, group: Group, today: date) -> Breeding:
    """Return the litters and young of the last year and three months."""
    rows = list(
        session.execute(
            select(Litter.born_date, Litter.count_born).where(
                Litter.colony_id == colony.id,
                Litter.born_date > today - timedelta(days=STATS_DAYS),
            )
        )
    )
    recent = [row for row in rows if row[0] > today - timedelta(days=RECENT_DAYS)]
    last = session.scalar(select(func.max(Litter.born_date)).where(Litter.colony_id == colony.id))
    return Breeding(
        litters_year=len(rows),
        born_year=sum(int(row[1]) for row in rows),
        litters_recent=len(recent),
        born_recent=sum(int(row[1]) for row in recent),
        last_born=last,
        females=group.females,
    )


# Litters


def update_litter(
    session: Session,
    litter: Litter,
    data: Any,  # noqa: ANN401
    today: date,
) -> None:
    """Correct the day, the number born or the note of a litter."""
    born = str(data.get("count_born") or "").strip()
    if not is_whole(born) or not 1 <= int(born) <= MAX_ADULTS:
        raise RecordError(gettext(ERROR_BORN), "count_born")
    litter.born_date = _day(data.get("born_date"), today)
    litter.count_born = int(born)
    litter.note = _note(data.get("note"))
    session.flush()


def remove_litter(session: Session, litter: Litter) -> None:
    """Take a litter away with the corrections written against it.

    A litter animals were fed from stays: the feeds point at it, and taking it
    away would leave them pointing at nothing.
    """
    fed = session.scalar(
        select(StockMovement.id)
        .where(StockMovement.litter_id == litter.id, StockMovement.event_id.is_not(None))
        .limit(1)
    )
    if fed is not None:
        raise RecordError(gettext(ERROR_FED_FROM), "litter")
    session.execute(delete(StockMovement).where(StockMovement.litter_id == litter.id))
    for entry in session.scalars(
        select(ColonyBreeders).where(ColonyBreeders.litter_id == litter.id)
    ):
        entry.litter_id = None
    session.delete(litter)
    session.flush()


def move_targets(session: Session, colony: Colony) -> list[Colony]:
    """Return the other colonies young of this one can move to: same species, in use."""
    return list(
        session.scalars(
            select(Colony)
            .where(
                Colony.species_id == colony.species_id,
                Colony.id != colony.id,
                Colony.active.is_(True),
            )
            .order_by(Colony.kind.desc(), Colony.name)
        )
    )


def move_litter(
    session: Session,
    colony: Colony,
    data: Any,  # noqa: ANN401
    today: date,
) -> Litter:
    """Move young of a litter into another colony - weaners into a grow-out cage.

    The young keep their day of birth, so they go on growing through the sizes
    in the new cage. In the old colony the litter keeps its history and a
    transfer out; in the new one they are a litter of their own, born the same
    day, with a note where they came from. The stock as a whole does not change.
    """
    raw_litter = data.get("litter_id")
    litter = session.get(Litter, int(str(raw_litter))) if is_whole(raw_litter) else None
    if litter is None or litter.colony_id != colony.id:
        raise RecordError(gettext(ERROR_MOVE_COUNT), "litter_id")
    raw_target = data.get("target_id")
    target = session.get(Colony, int(str(raw_target))) if is_whole(raw_target) else None
    if target is None or target.id == colony.id or target.species_id != colony.species_id:
        raise RecordError(gettext(ERROR_TARGET), "target_id")
    left = _litter_left(session, colony, litter, today)
    count_raw = str(data.get("count") or "").strip()
    if left is None or not is_whole(count_raw) or not 1 <= int(count_raw) <= left.remaining:
        raise RecordError(gettext(ERROR_MOVE_COUNT), "count")
    count = int(count_raw)
    day = _day(data.get("day"), today)
    moved = Litter(
        colony_id=target.id,
        born_date=litter.born_date,
        count_born=count,
        note=gettext("from %(colony)s") % {"colony": colony.name},
    )
    session.add(moved)
    session.flush()
    if left.item is not None:
        feeders.record(
            session,
            colony,
            left.item,
            -count,
            StockReason.TRANSFER,
            litter=litter,
            ts=feeders.at_midday(day),
            note=gettext("to %(colony)s") % {"colony": target.name},
        )
    else:
        # A litter older than every size has no size to write the transfer
        # against; its count is lowered instead, which keeps the sum the same.
        litter.count_born = max(litter.count_born - count, 0)
        session.flush()
    return moved


# Records


def _pair(session: Session, movement: StockMovement) -> StockMovement | None:
    """Return the other half of a sorting out of the mix, written at the same moment."""
    if movement.reason is not StockReason.TRANSFER or movement.litter_id is not None:
        return None
    return session.scalar(
        select(StockMovement).where(
            StockMovement.id != movement.id,
            StockMovement.colony_id == movement.colony_id,
            StockMovement.reason == StockReason.TRANSFER,
            StockMovement.ts == movement.ts,
            StockMovement.delta == -movement.delta,
            StockMovement.event_id.is_(None),
        )
    )


def editable(movement: StockMovement) -> bool:
    """Whether a record can be changed here: not a feed's, not half of a sorting."""
    return movement.event_id is None and movement.reason is not StockReason.TRANSFER


def update_movement(
    session: Session,
    movement: StockMovement,
    data: Any,  # noqa: ANN401
    today: date,
) -> None:
    """Correct how many, the day, the price, the supplier or the note of a record.

    The sign stays what the record is: a purchase adds, a loss takes away, a
    count can go either way and keeps the sign typed.
    """
    if movement.event_id is not None:
        raise RecordError(gettext(ERROR_FEED), "movement")
    if movement.reason is StockReason.TRANSFER:
        raise RecordError(gettext(ERROR_FEED), "movement")
    text = str(data.get("amount") or "").strip().replace(" ", "")
    signed = text.startswith(("-", "+"))
    digits = text.lstrip("+-")
    if not is_whole(digits) or int(digits) == 0 or int(digits) > 1_000_000:
        raise RecordError(gettext(ERROR_AMOUNT), "amount")
    amount = int(digits)
    if movement.reason is StockReason.CENSUS and signed:
        movement.delta = -amount if text.startswith("-") else amount
    elif movement.reason is StockReason.CENSUS:
        movement.delta = amount if movement.delta > 0 else -amount
    elif movement.reason in {StockReason.PURCHASE, StockReason.HARVEST, StockReason.BIRTH}:
        movement.delta = amount
    else:
        movement.delta = -amount
    movement.ts = feeders.at_midday(_day(data.get("day"), today))
    if "price_total" in data:
        movement.price_total = _money(data.get("price_total"))
        if movement.price_total is not None:
            movement.unit_price = None
    if "supplier" in data:
        movement.supplier = _note(data.get("supplier"), MAX_SUPPLIER)
    movement.note = _note(data.get("note"))
    # A count given by the litre no longer matches a corrected count.
    movement.volume_ml = None
    session.flush()


def remove_movement(session: Session, movement: StockMovement) -> int:
    """Take a record away, with the other half of a sorting. Return how many went."""
    if movement.event_id is not None:
        raise RecordError(gettext(ERROR_FEED), "movement")
    if movement.reason is StockReason.TRANSFER and movement.litter_id is not None:
        raise RecordError(gettext(ERROR_LITTER_MOVE), "movement")
    other = _pair(session, movement)
    session.delete(movement)
    if other is not None:
        session.delete(other)
    session.flush()
    return 2 if other is not None else 1


# The colony


@dataclass(frozen=True)
class Footprint:
    """What taking a colony away would take with it."""

    litters: int
    records: int
    feeds: int
    group: int

    @property
    def empty(self) -> bool:
        """Whether nothing has been written against the colony."""
        return not (self.litters or self.records or self.group)


def footprint(session: Session, colony: Colony) -> Footprint:
    """Count what is written against a colony."""
    litters = int(
        session.scalar(select(func.count(Litter.id)).where(Litter.colony_id == colony.id)) or 0
    )
    records = int(
        session.scalar(
            select(func.count(StockMovement.id)).where(StockMovement.colony_id == colony.id)
        )
        or 0
    )
    feeds = int(
        session.scalar(
            select(func.count(StockMovement.id)).where(
                StockMovement.colony_id == colony.id, StockMovement.event_id.is_not(None)
            )
        )
        or 0
    )
    group = int(
        session.scalar(
            select(func.count(ColonyBreeders.id)).where(ColonyBreeders.colony_id == colony.id)
        )
        or 0
    )
    return Footprint(litters=litters, records=records, feeds=feeds, group=group)


def remove_colony(session: Session, colony: Colony) -> Footprint:
    """Take a colony away with everything written against it.

    The feeds stay on the animals' cards: only what they took out of the stock
    goes, because the stock they took it from is gone.
    """
    found = footprint(session, colony)
    litter_ids = list(session.scalars(select(Litter.id).where(Litter.colony_id == colony.id)))
    session.execute(delete(StockMovement).where(StockMovement.colony_id == colony.id))
    if litter_ids:
        session.execute(delete(StockMovement).where(StockMovement.litter_id.in_(litter_ids)))
    session.execute(delete(ColonyBreeders).where(ColonyBreeders.colony_id == colony.id))
    session.execute(delete(Litter).where(Litter.colony_id == colony.id))
    colony_care.remove_all(session, colony.id)
    colony_care.forget_colony_costs(session, colony.id)
    session.delete(colony)
    session.flush()
    return found


def save_notes(colony: Colony, raw: object) -> None:
    """Keep what the keeper wants to remember about the colony."""
    colony.notes = _note(raw, MAX_NOTES)


__all__ = [
    "Breeding",
    "Footprint",
    "Group",
    "RecordError",
    "breeding",
    "editable",
    "footprint",
    "group_of",
    "move_litter",
    "move_targets",
    "remove_colony",
    "remove_group_entry",
    "remove_litter",
    "remove_movement",
    "save_notes",
    "set_group",
    "update_litter",
    "update_movement",
]
