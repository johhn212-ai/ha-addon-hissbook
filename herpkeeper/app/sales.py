"""Selling an animal: offered, reserved, sold, and the buyer forgotten after.

An animal is offered with an asking price and a channel, reserved for a buyer
with or without a deposit, and sold for a price on a day. Each step sets the
animal's status, so the list, the labels and the feeding reminders see the
same thing the sale does: a sold animal leaves its place and is fed by
somebody else from then on.

A buyer's name and contact are kept only as long as they are needed. Once a
sale is closed they can be cleared, which cannot be undone; the price, the day
and the channel stay, because they are the keeper's own records.

The advert text is written in the language of the screen, from the records:
the species, the morph, the sex, when it hatched, what it weighs, how it has
been eating and the price. Nothing is invented; a figure that is not on record
is left out rather than guessed.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import placement
from app.branding import brand_of
from app.enums import AnimalStatus, EventType, HatchPrecision, PlacementReason, SaleChannel
from app.i18n import (
    format_date,
    format_day,
    format_money,
    get_timezone,
    gettext,
    local_text,
    ngettext,
)
from app.labels import prey_state_label, sex_label
from app.models import Animal, Event, Placement, Sale, Species

REASON_STATE: Final[str] = "state"
REASON_AMOUNT: Final[str] = "amount"
REASON_DEPOSIT: Final[str] = "deposit"
REASON_CHANNEL: Final[str] = "channel"
REASON_BUYER: Final[str] = "buyer"
REASON_DATE: Final[str] = "date"
REASON_BEFORE_MOVE: Final[str] = "before_move"

MAX_AMOUNT: Final[Decimal] = Decimal("10000000")
MAX_NOTE: Final[int] = 128
EARLIEST_SALE: Final[date] = date(2000, 1, 1)
# How many of the latest feeds the advert speaks for. A keeper selling an
# animal is asked "is it eating?", and the last five answer that.
FEEDS_TOLD: Final[int] = 5

# Where an animal can be put up for sale from. A sold or dead animal is not.
OFFERABLE: Final[frozenset[AnimalStatus]] = frozenset(
    {AnimalStatus.BREEDING, AnimalStatus.HOLDBACK, AnimalStatus.JUVENILE, AnimalStatus.FOR_SALE}
)


class SaleError(Exception):
    """A sale step that cannot be taken, carrying the reason."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def parse_amount(raw: Any, reason: str = REASON_AMOUNT) -> Decimal | None:  # noqa: ANN401
    """Read an amount as typed: spaces between thousands and a decimal comma allowed."""
    text = (
        str(raw or "")
        .strip()
        .replace("\u00a0", "")
        .replace("\u202f", "")
        .replace(" ", "")
        .replace(",", ".")
    )
    if not text:
        return None
    try:
        value = Decimal(text)
    except InvalidOperation as error:
        raise SaleError(reason) from error
    if not value.is_finite() or value < 0 or value > MAX_AMOUNT:
        raise SaleError(reason)
    if value != value.quantize(Decimal("0.01")):
        # A price in tenths of a cent is a typo, not a price.
        raise SaleError(reason)
    return value.quantize(Decimal("0.01"))


def _text(raw: Any, limit: int = MAX_NOTE) -> str | None:  # noqa: ANN401
    return str(raw or "").strip()[:limit] or None


def _channel(raw: Any) -> SaleChannel | None:  # noqa: ANN401
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        return SaleChannel(text)
    except ValueError as error:
        raise SaleError(REASON_CHANNEL) from error


def local_today() -> date:
    """Return today in the add-on's time zone."""
    return datetime.now(get_timezone()).date()


def _sale_day(raw: Any) -> date:  # noqa: ANN401
    text = str(raw or "").strip()
    if not text:
        return local_today()
    try:
        day = date.fromisoformat(text)
    except ValueError as error:
        raise SaleError(REASON_DATE) from error
    if day < EARLIEST_SALE or day > local_today():
        raise SaleError(REASON_DATE)
    return day


def _noon(day: date) -> datetime:
    """Return midday of a day in the add-on's time zone, as an instant.

    A sale is recorded to the day. Midday keeps that day the same day in any
    time zone the add-on is later moved to.
    """
    return datetime.combine(day, time(12), tzinfo=get_timezone()).astimezone(UTC)


def sale_of(session: Session, animal: Animal) -> Sale | None:
    """Return the sale record of an animal, if it was ever offered."""
    return session.scalar(select(Sale).where(Sale.animal_id == animal.id))


def offer(session: Session, animal: Animal, form: Any) -> Sale:  # noqa: ANN401
    """Put an animal up for sale, or change what it is offered for.

    An animal marked reserved on its edit form without a sale on record is
    offered too, so the sale panel is never a dead end. A new offer starts
    clean: a buyer, a deposit or a price left from an earlier sale of the same
    animal belongs to that sale, not to this one.
    """
    sale = sale_of(session, animal)
    orphaned = animal.status is AnimalStatus.RESERVED and sale is None
    if animal.status not in OFFERABLE and not orphaned:
        raise SaleError(REASON_STATE)
    asking = parse_amount(form.get("asking_price"))
    channel = _channel(form.get("channel"))
    if sale is None:
        sale = Sale(animal_id=animal.id)
        session.add(sale)
    elif animal.status is not AnimalStatus.FOR_SALE:
        sale.price = None
        sale.sold_at = None
        sale.buyer_name = None
        sale.buyer_contact = None
        sale.deposit = None
        sale.reserved_at = None
    sale.asking_price = asking
    sale.channel = channel
    sale.channel_note = _text(form.get("channel_note"))
    animal.status = AnimalStatus.FOR_SALE
    session.flush()
    return sale


def withdraw(session: Session, animal: Animal) -> None:
    """Take an offered animal off sale; it stays in the collection as a holdback."""
    if animal.status is not AnimalStatus.FOR_SALE:
        raise SaleError(REASON_STATE)
    sale = sale_of(session, animal)
    if sale is not None:
        session.delete(sale)
    animal.status = AnimalStatus.HOLDBACK
    session.flush()


def reserve(session: Session, animal: Animal, form: Any, now: datetime | None = None) -> Sale:  # noqa: ANN401
    """Hold an offered animal for a buyer, with or without a deposit."""
    sale = sale_of(session, animal)
    if animal.status is not AnimalStatus.FOR_SALE or sale is None:
        raise SaleError(REASON_STATE)
    buyer = _text(form.get("buyer_name"))
    if buyer is None:
        raise SaleError(REASON_BUYER)
    deposit = parse_amount(form.get("deposit"), REASON_DEPOSIT)
    if deposit is not None and sale.asking_price is not None and deposit > sale.asking_price:
        raise SaleError(REASON_DEPOSIT)
    sale.buyer_name = buyer
    sale.buyer_contact = _text(form.get("buyer_contact"))
    sale.deposit = deposit
    sale.reserved_at = now or datetime.now(UTC)
    animal.status = AnimalStatus.RESERVED
    session.flush()
    return sale


def release(session: Session, animal: Animal) -> Sale:
    """Let a reservation go: the animal is offered again and the buyer forgotten."""
    sale = sale_of(session, animal)
    if animal.status is not AnimalStatus.RESERVED or sale is None:
        raise SaleError(REASON_STATE)
    sale.buyer_name = None
    sale.buyer_contact = None
    sale.deposit = None
    sale.reserved_at = None
    animal.status = AnimalStatus.FOR_SALE
    session.flush()
    return sale


def sell(session: Session, animal: Animal, form: Any) -> Sale:  # noqa: ANN401
    """Close the sale: the price, the day, and the animal leaves its place."""
    sale = sale_of(session, animal)
    if animal.status not in {AnimalStatus.FOR_SALE, AnimalStatus.RESERVED} or sale is None:
        raise SaleError(REASON_STATE)
    price = parse_amount(form.get("price"))
    if price is None:
        price = sale.asking_price
    if price is None:
        raise SaleError(REASON_AMOUNT)
    if sale.deposit is not None and sale.deposit > price:
        raise SaleError(REASON_DEPOSIT)
    day = _sale_day(form.get("sold_on"))
    moment = min(_noon(day), datetime.now(UTC))
    last = session.scalar(
        select(Placement)
        .where(Placement.animal_id == animal.id)
        .order_by(Placement.moved_at.desc(), Placement.id.desc())
        .limit(1)
    )
    if last is not None:
        if day < last.moved_at.astimezone(get_timezone()).date():
            # The history would show the animal moving after it was sold.
            raise SaleError(REASON_BEFORE_MOVE)
        if moment <= last.moved_at:
            moment = last.moved_at + timedelta(seconds=1)
    buyer = _text(form.get("buyer_name"))
    if buyer is not None:
        sale.buyer_name = buyer
    contact = _text(form.get("buyer_contact"))
    if contact is not None:
        sale.buyer_contact = contact
    sale.price = price
    sale.sold_at = moment
    animal.status = AnimalStatus.SOLD
    if animal.enclosure_id is not None:
        placement.move(session, animal, None, PlacementReason.SALE, at=sale.sold_at)
    session.flush()
    return sale


def anonymise(session: Session, animal: Animal) -> Sale:
    """Forget who bought a sold animal. The price and the day stay."""
    sale = sale_of(session, animal)
    if animal.status is not AnimalStatus.SOLD or sale is None:
        raise SaleError(REASON_STATE)
    sale.buyer_name = None
    sale.buyer_contact = None
    session.flush()
    return sale


@dataclass(frozen=True)
class FeedingRecord:
    """How an animal has been eating, from its latest feeds."""

    offered: int
    taken: int
    last_taken: datetime | None
    prey_state: str | None


def _taken(payload: dict[str, Any]) -> bool:
    value = payload.get("accepted", True)
    if isinstance(value, str):
        return value.strip().lower() not in {"false", "0", "no", ""}
    return bool(value)


def feeding_record(session: Session, animal: Animal) -> FeedingRecord:
    """Return how the latest feeds went."""
    feeds = list(
        session.scalars(
            select(Event)
            .where(Event.animal_id == animal.id, Event.type == EventType.FEED)
            .order_by(Event.ts.desc(), Event.id.desc())
            .limit(FEEDS_TOLD)
        )
    )
    taken = [event for event in feeds if _taken(event.payload or {})]
    state = next(
        (
            str(event.payload["prey_state"])
            for event in taken
            if (event.payload or {}).get("prey_state")
        ),
        None,
    )
    return FeedingRecord(
        offered=len(feeds),
        taken=len(taken),
        last_taken=taken[0].ts if taken else None,
        prey_state=state,
    )


def _hatched(animal: Animal) -> str | None:
    if animal.hatch_date is None or animal.hatch_precision is HatchPrecision.UNKNOWN:
        return None
    if animal.hatch_precision is HatchPrecision.YEAR:
        return str(animal.hatch_date.year)
    if animal.hatch_precision is HatchPrecision.MONTH:
        return format_date(animal.hatch_date, "LLLL y")
    return format_date(animal.hatch_date, "long")


def advert(
    session: Session,
    animal: Animal,
    species: Species,
    morph: str,
    sale: Sale | None,
) -> str:
    """Write the advert for an animal in the language of the screen."""
    lines = [f"{local_text(species.name_i18n)} ({species.latin}) \u2013 {morph}"]
    facts = [sex_label(animal.sex)]
    hatched = _hatched(animal)
    if hatched:
        facts.append(gettext("hatched %(when)s") % {"when": hatched})
    lines.append(", ".join(facts))

    weight = placement.latest_weight_g(session, animal.id)
    if weight is not None:
        lines.append(gettext("Weight: %(grams)s g") % {"grams": weight})

    record = feeding_record(session, animal)
    if record.offered:
        eating = ngettext(
            "Eats: %(taken)s of the last %(offered)s feed taken",
            "Eats: %(taken)s of the last %(offered)s feeds taken",
            record.offered,
        ) % {"taken": record.taken, "offered": record.offered}
        if record.prey_state:
            eating += f", {prey_state_label(record.prey_state)}"
        if record.last_taken is not None:
            eating += ", " + gettext("last on %(day)s") % {"day": format_day(record.last_taken)}
        lines.append(eating)

    parents = [
        session.get(Animal, parent_id) if parent_id is not None else None
        for parent_id in (animal.sire_id, animal.dam_id)
    ]
    if any(parent is not None for parent in parents):
        named = [parent.uid if parent is not None else "?" for parent in parents]
        lines.append(gettext("Parents: %(sire)s × %(dam)s") % {"sire": named[0], "dam": named[1]})  # noqa: RUF001

    if sale is not None and sale.asking_price is not None:
        lines.append(gettext("Price: %(price)s") % {"price": format_money(sale.asking_price)})
    lines.append(gettext("Code: %(uid)s") % {"uid": animal.uid})
    # Signed with the breeding's name and how to reach it, when they are set.
    brand = brand_of(session)
    if brand.signature:
        lines.extend(("", brand.signature))
    return "\n".join(lines)


__all__ = [
    "OFFERABLE",
    "REASON_AMOUNT",
    "REASON_BEFORE_MOVE",
    "REASON_BUYER",
    "REASON_CHANNEL",
    "REASON_DATE",
    "REASON_DEPOSIT",
    "REASON_STATE",
    "FeedingRecord",
    "SaleError",
    "advert",
    "anonymise",
    "feeding_record",
    "local_today",
    "offer",
    "parse_amount",
    "release",
    "reserve",
    "sale_of",
    "sell",
    "withdraw",
]
