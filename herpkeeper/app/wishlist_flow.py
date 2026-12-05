"""What happens to a plan over its life: the log, the offers, closing, money and the board.

`app.wishlist` holds what a plan is - its form, its genes, the capacity and the
genetics check. This module holds what is done with one:

* a dated log under every plan, typed by the keeper (a note, a contact, an
  offer heard, a decision) or written by the add-on when the plan moves, so
  nothing about a plan is lost when the plan itself is edited;
* offers - the animals or things offered for a plan, each with a verdict.
  Choosing one carries its price into the plan; a passed-over offer stays
  under the plan with the reason, instead of being a plan of its own;
* moving a plan: idea to planned, postponed a season, closed as come true or
  dropped with a reason, opened again;
* coming true with consequences: the animal, the price paid as an expense in
  the ledger, and the new animal's quarantine, in one step the keeper confirms;
* the season's money: what the open plans of a season are going to cost
  against the budget the keeper set for it;
* the board: the plans in tabs and groups, each as a card with what the list
  needs to show without opening it.

Nothing here commits; the routers do.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Final

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app import media, quarantine
from app import wishlist as plans
from app.digits import is_whole
from app.enums import (
    ExpenseCategory,
    Sex,
    WishKind,
    WishNoteKind,
    WishOfferStatus,
    WishPriority,
    WishStatus,
)
from app.i18n import N_, format_decimal, gettext
from app.labels import wish_status_label
from app.models import (
    Animal,
    Expense,
    Species,
    WishlistItem,
    WishlistNote,
    WishlistOffer,
    WishlistPhoto,
    WishlistSeason,
)

MAX_NOTE: Final[int] = 4000
MAX_REASON: Final[int] = 1000
MAX_SELLER: Final[int] = 120
MAX_URL: Final[int] = 500
MAX_TITLE: Final[int] = 200
# A decision due within this many days shows as soon and is in the reminders.
SOON_DAYS: Final[int] = 3
MAX_QUARANTINE_DAYS: Final[int] = 365
SEASON: Final[re.Pattern[str]] = re.compile(r"^(\d{4})/\d{2}$")
URL: Final[re.Pattern[str]] = re.compile(r"^https?://\S+$", re.IGNORECASE)

TYPED_NOTES: Final[tuple[WishNoteKind, ...]] = (
    WishNoteKind.NOTE,
    WishNoteKind.CONTACT,
    WishNoteKind.OFFER,
    WishNoteKind.DECISION,
)
OPEN: Final[frozenset[WishStatus]] = plans.OPEN
CLOSED: Final[frozenset[WishStatus]] = frozenset({WishStatus.DONE, WishStatus.DROPPED})
PRIORITY_ORDER: Final[dict[WishPriority | None, int]] = {
    WishPriority.MUST: 0,
    WishPriority.WANT: 1,
    None: 1,
    WishPriority.SOMEDAY: 2,
}
# What comes true with an animal, and what comes true with only a purchase.
MAKES_AN_ANIMAL: Final[frozenset[WishKind]] = frozenset({WishKind.PURCHASE, WishKind.HOLDBACK})
COSTS_MONEY: Final[dict[WishKind, ExpenseCategory]] = {
    WishKind.PURCHASE: ExpenseCategory.ANIMALS,
    WishKind.EQUIPMENT: ExpenseCategory.EQUIPMENT,
}

# The tabs of the board and the kinds in each; the archive takes every closed
# plan whatever its kind, and the offers passed over before offers existed.
TAB_ANIMALS: Final[str] = "animals"
TAB_PAIRS: Final[str] = "pairs"
TAB_EQUIPMENT: Final[str] = "equipment"
TAB_ARCHIVE: Final[str] = "archive"
TAB_OFFERS: Final[str] = "offers"
TABS: Final[tuple[str, ...]] = (TAB_ANIMALS, TAB_PAIRS, TAB_EQUIPMENT, TAB_OFFERS, TAB_ARCHIVE)
TAB_KINDS: Final[dict[str, frozenset[WishKind]]] = {
    TAB_ANIMALS: frozenset({WishKind.PURCHASE, WishKind.HOLDBACK}),
    TAB_PAIRS: frozenset({WishKind.PAIRING_IDEA}),
    TAB_EQUIPMENT: frozenset({WishKind.EQUIPMENT}),
}

ERROR_NOTE: Final[str] = N_("Write something, up to 4000 characters.")
ERROR_REASON: Final[str] = N_("Say in a sentence why, up to 1000 characters.")
ERROR_OFFER_TITLE: Final[str] = N_("Say what is offered, up to 200 characters.")
ERROR_URL: Final[str] = N_("A link starts with http:// or https://.")
ERROR_MONEY: Final[str] = N_("Write an amount, like 15000 or 650.50.")
ERROR_CURRENCY: Final[str] = N_("Pick a currency from the list.")
ERROR_DAYS: Final[str] = N_("Days of quarantine are a whole number from 1 to 365.")
ERROR_CLOSED: Final[str] = N_("The plan is closed. Open it again first.")
ERROR_OPEN: Final[str] = N_("Only a closed plan can be removed. Close it first.")
ERROR_OUTCOME: Final[str] = N_("Pick how the plan ended.")
ERROR_TARGET: Final[str] = N_("Pick an open plan the offer belongs to.")
ERROR_SPECIES: Final[str] = N_("The plan needs a species before an animal can be made of it.")
ERROR_SEASON: Final[str] = N_("A season is written like 2027/28.")
ERROR_HAS_PLAN: Final[str] = N_("The offer is already under a plan.")


class FlowError(ValueError):
    """A step on a plan that cannot be taken, carrying what to tell the keeper."""

    def __init__(self, message: str, key: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.key = key


def _text(raw: object, limit: int) -> str | None:
    text = str(raw or "").strip()
    return text[:limit] if text else None


def parse_money(raw: object) -> Decimal | None:
    """Read an amount, or None for nothing; refuse what is not one."""
    text = str(raw or "").strip().replace(" ", "").replace("\u00a0", "").replace(",", ".")
    if not text:
        return None
    try:
        value = Decimal(text)
    except InvalidOperation as error:
        raise FlowError(gettext(ERROR_MONEY), "money") from error
    if value < 0 or value > Decimal("100000000"):
        raise FlowError(gettext(ERROR_MONEY), "money")
    return value.quantize(Decimal("0.01"))


def _currency(raw: object) -> str | None:
    text = str(raw or "").strip().upper()
    if not text:
        return None
    if text not in plans.currencies():
        raise FlowError(gettext(ERROR_CURRENCY), "currency")
    return text


def next_season(season: str | None, today: date) -> str:
    """Return the season after the one given, or after the coming one when none is."""
    if season is not None and (match := SEASON.match(season)):
        start = int(match.group(1)) + 1
    else:
        start = today.year + 1 if today.month >= plans_season_start() else today.year
    return f"{start}/{(start + 1) % 100:02d}"


def plans_season_start() -> int:
    """Return the month a breeding season starts in."""
    return 7


# The log


def notes_of(session: Session, item_id: int) -> list[WishlistNote]:
    """Return the log of one plan, newest first."""
    return list(
        session.scalars(
            select(WishlistNote)
            .where(WishlistNote.item_id == item_id)
            .order_by(WishlistNote.created_at.desc(), WishlistNote.id.desc())
        )
    )


def note_kind(raw: object) -> WishNoteKind:
    """Return the kind of a typed note; anything else is a plain note."""
    try:
        kind = WishNoteKind(str(raw or ""))
    except ValueError:
        return WishNoteKind.NOTE
    return kind if kind in TYPED_NOTES else WishNoteKind.NOTE


def add_note(session: Session, item: WishlistItem, kind: object, body: object) -> WishlistNote:
    """Write a line the keeper typed into a plan's log."""
    text = str(body or "").strip()
    if not text or len(text) > MAX_NOTE:
        raise FlowError(gettext(ERROR_NOTE), "body")
    note = WishlistNote(item_id=item.id, kind=note_kind(kind), body=text)
    session.add(note)
    session.flush()
    return note


def log(session: Session, item: WishlistItem, body: str) -> WishlistNote:
    """Write a line the add-on itself records: the plan moved."""
    note = WishlistNote(item_id=item.id, kind=WishNoteKind.STATUS, body=body[:MAX_NOTE])
    session.add(note)
    session.flush()
    return note


def remove_note(session: Session, note: WishlistNote) -> None:
    """Forget a typed line. The add-on's own lines stay: they are the plan's history."""
    if note.kind is WishNoteKind.STATUS:
        raise FlowError("the add-on's own lines are kept", "note")
    session.delete(note)
    session.flush()


def log_changes(session: Session, item: WishlistItem, before: dict[str, Any]) -> None:
    """Write what an edit changed that the history should keep: status, season, price."""
    if before.get("status") is not None and before["status"] != item.status:
        log(
            session,
            item,
            gettext("Status: %(old)s → %(new)s")
            % {"old": wish_status_label(before["status"]), "new": wish_status_label(item.status)},
        )
    if before.get("season_target") != item.season_target and before.get("existed"):
        log(
            session,
            item,
            gettext("Season: %(old)s → %(new)s")
            % {"old": before.get("season_target") or "—", "new": item.season_target or "—"},
        )
    old_price = (before.get("price"), before.get("currency"))
    if old_price != (item.price, item.currency) and before.get("existed"):
        log(
            session,
            item,
            gettext("Price: %(old)s → %(new)s")
            % {"old": _money_text(*old_price), "new": _money_text(item.price, item.currency)},
        )


def snapshot(item: WishlistItem | None) -> dict[str, Any]:
    """Return what `log_changes` compares against, taken before an edit."""
    if item is None:
        return {"existed": False}
    return {
        "existed": True,
        "status": item.status,
        "season_target": item.season_target,
        "price": item.price,
        "currency": item.currency,
    }


def _money_text(amount: Decimal | None, currency: str | None) -> str:
    if amount is None:
        return "—"
    return f"{format_decimal(amount)} {currency or plans.home_currency()}"


# Moving a plan


def _require_open(item: WishlistItem) -> None:
    if item.status in CLOSED:
        raise FlowError(gettext(ERROR_CLOSED), "status")


def set_status(session: Session, item: WishlistItem, raw: object) -> None:
    """Move an open plan between idea and planned."""
    _require_open(item)
    try:
        status = WishStatus(str(raw or ""))
    except ValueError as error:
        raise FlowError(gettext(ERROR_OUTCOME), "status") from error
    if status not in OPEN or status == item.status:
        return
    before = snapshot(item)
    item.status = status
    session.flush()
    log_changes(session, item, before)


def postpone(session: Session, item: WishlistItem, today: date) -> str:
    """Move an open plan to the season after its own, and return the new season."""
    _require_open(item)
    old = item.season_target
    item.season_target = next_season(old, today)
    session.flush()
    log(
        session,
        item,
        gettext("Postponed: %(old)s → %(new)s") % {"old": old or "—", "new": item.season_target},
    )
    return item.season_target


def outcome(raw: object) -> WishStatus:
    """Return how a plan is closed: came true or dropped."""
    try:
        status = WishStatus(str(raw or ""))
    except ValueError as error:
        raise FlowError(gettext(ERROR_OUTCOME), "outcome") from error
    if status not in CLOSED:
        raise FlowError(gettext(ERROR_OUTCOME), "outcome")
    return status


def close(
    session: Session, item: WishlistItem, result: WishStatus, reason: object, today: date
) -> None:
    """Close a plan as come true or dropped, with the reason the keeper gave.

    A plan that should make an animal is not closed as come true here: that
    goes through `fulfil`, which makes it. Dropping always asks for a reason,
    because a dropped plan with no reason is the one nobody remembers a year on.
    """
    _require_open(item)
    if result not in CLOSED:
        raise FlowError(gettext(ERROR_OUTCOME), "outcome")
    text = _text(reason, MAX_REASON + 1)
    if text is not None and len(text) > MAX_REASON:
        raise FlowError(gettext(ERROR_REASON), "reason")
    if result is WishStatus.DROPPED and text is None:
        raise FlowError(gettext(ERROR_REASON), "reason")
    item.status = result
    item.closed_on = today
    item.close_reason = text
    session.flush()
    line = gettext("Closed: %(outcome)s") % {"outcome": wish_status_label(result)}
    log(session, item, f"{line} — {text}" if text else line)


def reopen(session: Session, item: WishlistItem) -> None:
    """Open a closed plan again, as planned. What came of it stays linked."""
    if item.status not in CLOSED:
        return
    item.status = WishStatus.PLANNED
    item.closed_on = None
    session.flush()
    log(session, item, gettext("Opened again"))


def remove(session: Session, item: WishlistItem) -> None:
    """Forget a closed plan, with its log and offers."""
    if item.status not in CLOSED and item.kind is not WishKind.REJECTED_CANDIDATE:
        raise FlowError(gettext(ERROR_OPEN), "status")
    session.execute(delete(WishlistNote).where(WishlistNote.item_id == item.id))
    # Its offers stay in the offers, no longer tied to anything.
    for offer in session.scalars(select(WishlistOffer).where(WishlistOffer.item_id == item.id)):
        offer.item_id = None
        if offer.status is WishOfferStatus.CHOSEN:
            offer.status = WishOfferStatus.OPEN
    for photo in photos_of(session, item_id=item.id):
        remove_photo(session, photo)
    session.flush()
    plans.remove(session, item)


# Coming true


@dataclass(frozen=True)
class Fulfilment:
    """What the keeper confirmed when a plan came true."""

    paid_czk: Decimal | None = None
    quarantine_days: int | None = None


def parse_fulfilment(data: Any, item: WishlistItem) -> Fulfilment:  # noqa: ANN401
    """Read the confirmation of a plan coming true."""
    paid = parse_money(data.get("paid_czk"))
    days: int | None = None
    if item.kind is WishKind.PURCHASE and data.get("quarantine"):
        raw = str(data.get("quarantine_days") or "").strip()
        if not is_whole(raw) or not 1 <= int(raw) <= MAX_QUARANTINE_DAYS:
            raise FlowError(gettext(ERROR_DAYS), "quarantine_days")
        days = int(raw)
    return Fulfilment(paid_czk=paid, quarantine_days=days)


def default_paid(session: Session, item: WishlistItem) -> Decimal | None:
    """Return what to offer as paid: the offer's or the plan's price, in the home currency."""
    offer = session.get(WishlistOffer, item.chosen_offer_id) if item.chosen_offer_id else None
    for amount, currency in (
        (offer.price, offer.currency) if offer else (None, None),
        (item.price, item.currency),
    ):
        if amount is not None and plans.in_home(currency):
            return amount
    return None


def fulfil(
    session: Session, item: WishlistItem, confirmed: Fulfilment, today: date
) -> Animal | None:
    """Make the plan come true with all it brings: animal, expense, quarantine.

    A purchase or a holdback becomes an animal (`app.wishlist.fulfil`); a
    purchase and equipment with a price paid write an expense under the plan's
    title, once; a purchase may start the new animal's quarantine today.
    """
    _require_open(item)
    animal: Animal | None = None
    if item.kind in MAKES_AN_ANIMAL:
        if item.species_id is None:
            raise FlowError(gettext(ERROR_SPECIES), "species_id")
        animal = plans.fulfil(session, item)
        offer = session.get(WishlistOffer, item.chosen_offer_id) if item.chosen_offer_id else None
        if offer is not None and offer.sex is not None and animal.sex is Sex.UNKNOWN:
            animal.sex = offer.sex
        if offer is not None and offer.seller and item.kind is WishKind.PURCHASE:
            animal.breeder = animal.breeder or offer.seller[:MAX_SELLER]
        if confirmed.paid_czk is not None and item.kind is WishKind.PURCHASE:
            animal.purchase_price = confirmed.paid_czk
        if item.kind is WishKind.PURCHASE and animal.acquired_date is None:
            animal.acquired_date = today
    category = COSTS_MONEY.get(item.kind)
    if category is not None and confirmed.paid_czk is not None and item.expense_id is None:
        expense = Expense(
            date=today,
            category=category,
            amount=confirmed.paid_czk,
            note=(gettext("Plan: %(title)s") % {"title": item.title})[:500],
        )
        session.add(expense)
        session.flush()
        item.expense_id = expense.id
    if animal is not None and confirmed.quarantine_days is not None:
        quarantine.start(
            session,
            animal,
            started_on=None,
            planned_days=str(confirmed.quarantine_days),
            reason=gettext("New arrival from the plan %(title)s") % {"title": item.title},
            today=today,
        )
    item.status = WishStatus.DONE
    item.closed_on = today
    session.flush()
    parts = [gettext("Came true")]
    if animal is not None:
        parts.append(gettext("animal %(uid)s") % {"uid": animal.uid})
    if item.expense_id is not None and confirmed.paid_czk is not None:
        parts.append(
            gettext("expense %(amount)s %(currency)s")
            % {"amount": _plain(confirmed.paid_czk), "currency": plans.home_currency()}
        )
    if confirmed.quarantine_days is not None:
        parts.append(gettext("quarantine %(days)s days") % {"days": confirmed.quarantine_days})
    log(session, item, " · ".join(parts))
    return animal


def _plain(amount: Decimal) -> str:
    return format_decimal(amount)


# Offers


@dataclass
class OfferForm:
    """An offer as typed, with what is wrong with it."""

    title: str = ""
    species_id: int | None = None
    seller: str | None = None
    sex: Sex | None = None
    price: Decimal | None = None
    currency: str | None = None
    url: str | None = None
    notes: str | None = None
    errors: dict[str, str] = field(default_factory=dict)


def parse_offer(data: Any) -> OfferForm:  # noqa: ANN401
    """Read an offer from a submitted form."""
    form = OfferForm()
    form.title = str(data.get("title") or "").strip()
    if not form.title or len(form.title) > MAX_TITLE:
        form.errors["title"] = gettext(ERROR_OFFER_TITLE)
    raw_species = data.get("species_id")
    form.species_id = int(str(raw_species)) if is_whole(raw_species) else None
    form.seller = _text(data.get("seller"), MAX_SELLER)
    try:
        form.sex = Sex(str(data.get("sex"))) if data.get("sex") else None
    except ValueError:
        form.sex = None
    try:
        form.price = parse_money(data.get("price"))
    except FlowError as error:
        form.errors["price"] = error.message
    try:
        form.currency = _currency(data.get("currency")) if form.price is not None else None
    except FlowError as error:
        form.errors["currency"] = error.message
    if form.price is not None and form.currency is None:
        form.currency = plans.home_currency()
    url = _text(data.get("url"), MAX_URL + 1)
    if url is not None and (len(url) > MAX_URL or not URL.match(url)):
        form.errors["url"] = gettext(ERROR_URL)
    form.url = url
    form.notes = _text(data.get("notes"), MAX_NOTE)
    return form


def offer_form_of(offer: WishlistOffer) -> OfferForm:
    """Return the form filled from a stored offer."""
    return OfferForm(
        title=offer.title,
        species_id=offer.species_id,
        seller=offer.seller,
        sex=offer.sex,
        price=offer.price,
        currency=offer.currency,
        url=offer.url,
        notes=offer.notes,
    )


OFFER_ORDER: Final[dict[WishOfferStatus, int]] = {
    WishOfferStatus.CHOSEN: 0,
    WishOfferStatus.OPEN: 1,
    WishOfferStatus.REJECTED: 2,
}


def offers_of(session: Session, item_id: int) -> list[WishlistOffer]:
    """Return the offers tied to one plan: chosen first, then open, then turned down."""
    rows = list(session.scalars(select(WishlistOffer).where(WishlistOffer.item_id == item_id)))
    rows.sort(key=lambda row: (OFFER_ORDER[row.status], row.price is None, row.price or 0, row.id))
    return rows


def _species_of(session: Session, species_id: int | None) -> int | None:
    return species_id if species_id is not None and session.get(Species, species_id) else None


def _require_valid(form: OfferForm) -> None:
    if form.errors:
        raise FlowError(next(iter(form.errors.values())), next(iter(form.errors)))


def add_offer(session: Session, item: WishlistItem | None, form: OfferForm) -> WishlistOffer:
    """Keep an offer, on its own or under a plan; under a plan it takes the plan's species."""
    if item is not None:
        _require_open(item)
    _require_valid(form)
    species_id = _species_of(session, form.species_id)
    if species_id is None and item is not None:
        species_id = item.species_id
    offer = WishlistOffer(
        item_id=item.id if item is not None else None,
        species_id=species_id,
        title=form.title,
        seller=form.seller,
        sex=form.sex,
        price=form.price,
        currency=form.currency,
        url=form.url,
        notes=form.notes,
        status=WishOfferStatus.OPEN,
    )
    session.add(offer)
    session.flush()
    if item is not None:
        log(session, item, gettext("Offer added: %(offer)s") % {"offer": _offer_line(offer)})
    return offer


def update_offer(session: Session, offer: WishlistOffer, form: OfferForm) -> None:
    """Store a changed offer. A chosen offer's new price becomes its plan's."""
    _require_valid(form)
    offer.title = form.title
    offer.species_id = _species_of(session, form.species_id)
    offer.seller = form.seller
    offer.sex = form.sex
    offer.price = form.price
    offer.currency = form.currency
    offer.url = form.url
    offer.notes = form.notes
    item = _plan_of(session, offer)
    if item is not None and item.chosen_offer_id == offer.id and offer.price is not None:
        before = snapshot(item)
        item.price = offer.price
        item.currency = offer.currency or plans.home_currency()
        session.flush()
        log_changes(session, item, before)
    session.flush()


def _plan_of(session: Session, offer: WishlistOffer) -> WishlistItem | None:
    return session.get(WishlistItem, offer.item_id) if offer.item_id else None


def _offer_line(offer: WishlistOffer) -> str:
    parts = [offer.title]
    if offer.seller:
        parts.append(offer.seller)
    if offer.price is not None:
        parts.append(_money_text(offer.price, offer.currency))
    return " · ".join(parts)


def _log_offer(session: Session, offer: WishlistOffer, message: str, **values: str) -> None:
    item = _plan_of(session, offer)
    if item is not None:
        log(session, item, gettext(message) % {"offer": _offer_line(offer), **values})


def link_offer(session: Session, item: WishlistItem, offer: WishlistOffer) -> None:
    """Tie an offer to a plan it answers. An offer under another plan moves."""
    _require_open(item)
    if offer.item_id == item.id:
        return
    old = _plan_of(session, offer)
    if old is not None:
        unlink_offer(session, offer)
    offer.item_id = item.id
    if offer.species_id is None:
        offer.species_id = item.species_id
    if offer.status is WishOfferStatus.CHOSEN:
        offer.status = WishOfferStatus.OPEN
    session.flush()
    _log_offer(session, offer, N_("Offer tied to the plan: %(offer)s"))


def unlink_offer(session: Session, offer: WishlistOffer) -> None:
    """Take an offer off its plan; it stays in the offers, as it was."""
    item = _plan_of(session, offer)
    if item is None:
        return
    _log_offer(session, offer, N_("Offer taken off the plan: %(offer)s"))
    if item.chosen_offer_id == offer.id:
        item.chosen_offer_id = None
    if offer.status is WishOfferStatus.CHOSEN:
        offer.status = WishOfferStatus.OPEN
    offer.item_id = None
    session.flush()


def choose_offer(session: Session, item: WishlistItem, offer: WishlistOffer) -> None:
    """Pick the offer the plan goes ahead with; its price becomes the plan's.

    One offer is chosen at a time; the one chosen before goes back to open.
    An idea with a chosen offer is planned. An offer not yet under the plan
    is tied to it first.
    """
    _require_open(item)
    if offer.item_id != item.id:
        link_offer(session, item, offer)
    for other in session.scalars(
        select(WishlistOffer).where(
            WishlistOffer.item_id == item.id, WishlistOffer.status == WishOfferStatus.CHOSEN
        )
    ):
        other.status = WishOfferStatus.OPEN
    offer.status = WishOfferStatus.CHOSEN
    offer.reason = None
    item.chosen_offer_id = offer.id
    if offer.price is not None:
        item.price = offer.price
        item.currency = offer.currency or plans.home_currency()
    if offer.sex is not None and item.sex in (None, Sex.UNKNOWN):
        item.sex = offer.sex
    before = snapshot(item)
    if item.status is WishStatus.IDEA:
        item.status = WishStatus.PLANNED
    session.flush()
    log(session, item, gettext("Offer chosen: %(offer)s") % {"offer": _offer_line(offer)})
    log_changes(session, item, {**before, "existed": False})


def reject_offer(session: Session, offer: WishlistOffer, reason: object) -> None:
    """Turn an offer down, with the reason."""
    text = _text(reason, MAX_REASON + 1)
    if text is None or len(text) > MAX_REASON:
        raise FlowError(gettext(ERROR_REASON), "reason")
    offer.status = WishOfferStatus.REJECTED
    offer.reason = text
    item = _plan_of(session, offer)
    if item is not None and item.chosen_offer_id == offer.id:
        item.chosen_offer_id = None
    session.flush()
    _log_offer(session, offer, N_("Offer passed over: %(offer)s — %(reason)s"), reason=text)


def reopen_offer(session: Session, offer: WishlistOffer) -> None:
    """Take an offer back into consideration."""
    if offer.status is WishOfferStatus.OPEN:
        return
    item = _plan_of(session, offer)
    if item is not None and item.chosen_offer_id == offer.id:
        item.chosen_offer_id = None
    offer.status = WishOfferStatus.OPEN
    offer.reason = None
    session.flush()
    _log_offer(session, offer, N_("Offer reconsidered: %(offer)s"))


def remove_offer(
    session: Session,
    offer: WishlistOffer,
    settings: Any = None,  # noqa: ANN401
) -> None:
    """Forget an offer typed by mistake, with its pictures."""
    item = _plan_of(session, offer)
    if item is not None and item.chosen_offer_id == offer.id:
        item.chosen_offer_id = None
    _log_offer(session, offer, N_("Offer removed: %(offer)s"))
    for photo in photos_of(session, offer_id=offer.id):
        remove_photo(session, photo, settings)
    session.delete(offer)
    session.flush()


def plan_from_offer(session: Session, offer: WishlistOffer, today: date) -> WishlistItem:
    """Make a plan to buy of an offer worth going for, with the offer chosen in it."""
    if offer.item_id is not None:
        raise FlowError(gettext(ERROR_HAS_PLAN), "offer")
    item = WishlistItem(
        kind=WishKind.PURCHASE,
        status=WishStatus.PLANNED,
        title=offer.title[:MAX_TITLE],
        species_id=offer.species_id,
        sex=offer.sex,
        season_target=next_season(None, today),
        morph_options=[],
        requirements=[],
    )
    session.add(item)
    session.flush()
    log(session, item, gettext("Plan made of an offer"))
    choose_offer(session, item, offer)
    return item


@dataclass(frozen=True)
class OfferRow:
    """One offer as the offers list shows it."""

    offer: WishlistOffer
    species: Species | None
    plan: WishlistItem | None
    photo_id: int | None
    photos: int


@dataclass(frozen=True)
class OfferFilters:
    """What the offers list is narrowed to."""

    status: WishOfferStatus | None = None
    species_id: int | None = None
    loose: bool = False
    search: str | None = None

    @property
    def active(self) -> bool:
        """Whether anything narrows the list."""
        return any((self.status, self.species_id, self.loose, self.search))


def offer_filters(params: Any) -> OfferFilters:  # noqa: ANN401
    """Read the offers list's filters from the query."""
    status = params.get("offer_status")
    species = params.get("species_id")
    return OfferFilters(
        status=WishOfferStatus(status)
        if status in {item.value for item in WishOfferStatus}
        else None,
        species_id=int(species) if is_whole(species) else None,
        loose=params.get("loose") == "1",
        search=str(params.get("q") or "").strip()[:100] or None,
    )


def offer_list(session: Session, filters: OfferFilters) -> list[tuple[str, list[OfferRow]]]:
    """Return every offer, grouped by verdict: weighed, chosen, turned down."""
    rows = list(session.scalars(select(WishlistOffer)))
    if filters.status is not None:
        rows = [row for row in rows if row.status is filters.status]
    if filters.species_id is not None:
        rows = [row for row in rows if row.species_id == filters.species_id]
    if filters.loose:
        rows = [row for row in rows if row.item_id is None]
    if filters.search is not None:
        wanted = filters.search.casefold()
        rows = [
            row
            for row in rows
            if wanted in row.title.casefold() or wanted in (row.seller or "").casefold()
        ]
    species = {row.id: row for row in session.scalars(select(Species))}
    plan_ids = {row.item_id for row in rows if row.item_id}
    plans_by_id = (
        {
            row.id: row
            for row in session.scalars(select(WishlistItem).where(WishlistItem.id.in_(plan_ids)))
        }
        if plan_ids
        else {}
    )
    photos: dict[int, list[int]] = {}
    for photo_id, offer_id in session.execute(
        select(WishlistPhoto.id, WishlistPhoto.offer_id)
        .where(WishlistPhoto.offer_id.is_not(None))
        .order_by(WishlistPhoto.id)
    ):
        photos.setdefault(int(offer_id), []).append(int(photo_id))
    made = [
        OfferRow(
            offer=row,
            species=species.get(row.species_id) if row.species_id else None,
            plan=plans_by_id.get(row.item_id) if row.item_id else None,
            photo_id=photos.get(row.id, [None])[0],
            photos=len(photos.get(row.id, [])),
        )
        for row in rows
    ]
    groups: list[tuple[str, list[OfferRow]]] = []
    for status in (WishOfferStatus.OPEN, WishOfferStatus.CHOSEN, WishOfferStatus.REJECTED):
        members = [row for row in made if row.offer.status is status]
        members.sort(
            key=lambda row: (row.offer.created_at, row.offer.id),
            reverse=True,
        )
        groups.append((status.value, members))
    return groups


def loose_offers(session: Session, item: WishlistItem) -> list[WishlistOffer]:
    """Return the offers not tied to any plan that could answer this one, its species first."""
    rows = list(
        session.scalars(
            select(WishlistOffer).where(
                WishlistOffer.item_id.is_(None),
                WishlistOffer.status != WishOfferStatus.REJECTED,
            )
        )
    )
    rows.sort(key=lambda row: (row.species_id != item.species_id, row.sex != item.sex, row.title))
    return rows


def open_plans(session: Session, offer: WishlistOffer) -> list[WishlistItem]:
    """Return the open plans an offer could be tied to, its species first."""
    rows = list(
        session.scalars(
            select(WishlistItem).where(
                WishlistItem.status.in_(OPEN),
                WishlistItem.kind.in_({WishKind.PURCHASE, WishKind.HOLDBACK, WishKind.EQUIPMENT}),
            )
        )
    )
    rows.sort(
        key=lambda row: (
            row.species_id != offer.species_id,
            row.sex != offer.sex if offer.sex else False,
            row.title,
        )
    )
    return rows


# Pictures


def photos_of(
    session: Session, *, item_id: int | None = None, offer_id: int | None = None
) -> list[WishlistPhoto]:
    """Return the pictures of one plan or one offer, oldest first."""
    statement = select(WishlistPhoto).order_by(WishlistPhoto.id)
    if item_id is not None:
        statement = statement.where(WishlistPhoto.item_id == item_id)
    else:
        statement = statement.where(WishlistPhoto.offer_id == offer_id)
    return list(session.scalars(statement))


def add_photo(
    session: Session,
    raw: bytes,
    original_name: str,
    *,
    item: WishlistItem | None = None,
    offer: WishlistOffer | None = None,
    settings: Any = None,  # noqa: ANN401
) -> WishlistPhoto:
    """Keep a picture of a plan or an offer on the share."""
    owner = f"plan-{item.sync_id}" if item is not None else f"offer-{offer.sync_id}"  # type: ignore[union-attr]
    stored = media.store_picture(raw, original_name, owner, settings)
    photo = WishlistPhoto(
        item_id=item.id if item is not None else None,
        offer_id=offer.id if offer is not None and item is None else None,
        path=stored.path,
        original_name=original_name[:255],
        mime=stored.mime,
        size=stored.size,
    )
    session.add(photo)
    session.flush()
    return photo


def remove_photo(
    session: Session,
    photo: WishlistPhoto,
    settings: Any = None,  # noqa: ANN401
) -> None:
    """Forget a picture and delete its files if the share is there."""
    media.forget_picture(photo.path, settings)
    session.delete(photo)
    session.flush()


def adoptable_targets(session: Session, candidate: WishlistItem) -> list[WishlistItem]:
    """Return the open plans a passed-over candidate could move under, same species first."""
    rows = list(
        session.scalars(
            select(WishlistItem).where(
                WishlistItem.status.in_(OPEN),
                WishlistItem.kind.in_({WishKind.PURCHASE, WishKind.EQUIPMENT}),
                WishlistItem.id != candidate.id,
            )
        )
    )
    rows.sort(
        key=lambda row: (
            row.species_id != candidate.species_id,
            row.sex != candidate.sex,
            row.title,
        )
    )
    return rows


def adopt(session: Session, candidate: WishlistItem, target: WishlistItem | None) -> WishlistOffer:
    """Turn an old passed-over candidate into an offer turned down, on its own or under a plan.

    Before offers existed, a passed-over animal was a plan of its own. It
    becomes an offer with its price, reason and notes, and the old entry goes.
    """
    if candidate.kind is not WishKind.REJECTED_CANDIDATE:
        raise FlowError(gettext(ERROR_TARGET), "target_id")
    if target is not None and (target.status not in OPEN or target.id == candidate.id):
        raise FlowError(gettext(ERROR_TARGET), "target_id")
    reason = candidate.reason or candidate.close_reason or gettext("Passed over")
    offer = WishlistOffer(
        item_id=target.id if target is not None else None,
        species_id=candidate.species_id,
        title=candidate.title[:MAX_TITLE],
        sex=candidate.sex,
        price=candidate.price,
        currency=candidate.currency if candidate.price is not None else None,
        notes="\n".join(
            part
            for part in (
                candidate.notes,
                ", ".join(candidate.morph_options or []),
                candidate.purpose,
            )
            if part
        )
        or None,
        status=WishOfferStatus.REJECTED,
        reason=reason[:MAX_REASON],
    )
    session.add(offer)
    session.flush()
    if target is not None:
        for note in notes_of(session, candidate.id):
            note.item_id = target.id
        session.flush()
        _log_offer(
            session,
            offer,
            N_("Offer passed over: %(offer)s — %(reason)s"),
            reason=offer.reason or "",
        )
    remove(session, candidate)
    return offer


# Money


@dataclass(frozen=True)
class SeasonMoney:
    """What the open plans of a season will cost, against its budget."""

    season: str
    budget: Decimal | None
    # In the home currency (the add-on option); the `_czk` names are kept from
    # when it could only be crowns, like the columns behind them.
    committed_czk: Decimal
    # What open plans priced in other currencies will cost, per currency.
    committed_foreign: dict[str, Decimal]
    unpriced: int
    spent_czk: Decimal

    @property
    def left(self) -> Decimal | None:
        """What the budget leaves after what is spent and what is planned in the home currency."""
        if self.budget is None:
            return None
        return self.budget - self.spent_czk - self.committed_czk

    @property
    def over(self) -> bool:
        """Whether the plans in the home currency alone already go past the budget."""
        return self.left is not None and self.left < 0


def plan_cost(item: WishlistItem) -> tuple[Decimal | None, str | None]:
    """Return what one plan is expected to cost: its price, else its budget (home currency)."""
    if item.price is not None:
        return item.price, item.currency or plans.home_currency()
    if item.budget_czk is not None:
        return item.budget_czk, plans.home_currency()
    return None, None


def season_money(session: Session, season: str) -> SeasonMoney:
    """Return the money of one season's plans.

    Open plans that take money - purchases and equipment - count with their
    price or, before there is one, their budget. Other currencies are summed apart, not
    converted: a rate typed once is wrong a month later. What the plans of the
    season already came true for counts as spent, from the expenses they wrote.
    """
    row = session.scalar(select(WishlistSeason).where(WishlistSeason.season == season))
    czk = Decimal(0)
    foreign: dict[str, Decimal] = {}
    unpriced = 0
    spent = Decimal(0)
    for item in session.scalars(
        select(WishlistItem).where(
            WishlistItem.season_target == season,
            WishlistItem.kind.in_(set(COSTS_MONEY)),
        )
    ):
        if item.status in OPEN:
            amount, currency = plan_cost(item)
            if amount is None:
                unpriced += 1
            elif plans.in_home(currency):
                czk += amount
            else:
                foreign[str(currency)] = foreign.get(str(currency), Decimal(0)) + amount
        elif item.status is WishStatus.DONE and item.expense_id is not None:
            expense = session.get(Expense, item.expense_id)
            if expense is not None:
                spent += expense.amount
    return SeasonMoney(
        season=season,
        budget=row.budget_czk if row is not None else None,
        committed_czk=czk,
        committed_foreign=dict(sorted(foreign.items())),
        unpriced=unpriced,
        spent_czk=spent,
    )


def set_budget(session: Session, season: object, amount: object) -> WishlistSeason:
    """Set, change or clear what a season may cost."""
    text = str(season or "").strip()
    if not SEASON.match(text):
        raise FlowError(gettext(ERROR_SEASON), "season")
    value = parse_money(amount)
    row = session.scalar(select(WishlistSeason).where(WishlistSeason.season == text))
    if row is None:
        row = WishlistSeason(season=text)
        session.add(row)
    row.budget_czk = value
    session.flush()
    return row


# The board


@dataclass(frozen=True)
class Card:
    """One plan as the board shows it."""

    item: WishlistItem
    species: Species | None
    partner: Animal | None
    result: Animal | None
    notes: int
    last_note: datetime | None
    offers_open: int
    offers_total: int
    issues: int
    due: str | None

    @property
    def priority(self) -> WishPriority:
        """The plan's priority, want when not said."""
        return self.item.priority or WishPriority.WANT


@dataclass(frozen=True)
class BoardFilters:
    """What the board is narrowed to."""

    tab: str = TAB_ANIMALS
    season: str | None = None
    species_id: int | None = None
    priority: WishPriority | None = None
    search: str | None = None

    @property
    def active(self) -> bool:
        """Whether anything beyond the tab narrows the board."""
        return any((self.season, self.species_id, self.priority, self.search))


def board_filters(params: Any) -> BoardFilters:  # noqa: ANN401
    """Read the board's filters from the query, ignoring what is not one."""
    tab = params.get("tab")
    season = params.get("season")
    species = params.get("species_id")
    priority = params.get("priority")
    search = str(params.get("q") or "").strip()[:100] or None
    return BoardFilters(
        tab=tab if tab in TABS else TAB_ANIMALS,
        season=season if season and SEASON.match(season) else None,
        species_id=int(species) if is_whole(species) else None,
        priority=WishPriority(priority)
        if priority in {item.value for item in WishPriority}
        else None,
        search=search,
    )


def tab_of(item: WishlistItem) -> str:
    """Return the tab a plan is shown under."""
    if item.status in CLOSED or item.kind is WishKind.REJECTED_CANDIDATE:
        return TAB_ARCHIVE
    for tab, kinds in TAB_KINDS.items():
        if item.kind in kinds:
            return tab
    return TAB_ARCHIVE


def due_state(item: WishlistItem, today: date) -> str | None:
    """Return whether an open plan's decision is overdue, due soon, or neither."""
    if item.decide_by is None or item.status not in OPEN:
        return None
    if item.decide_by < today:
        return "overdue"
    if item.decide_by <= today + timedelta(days=SOON_DAYS):
        return "soon"
    return None


def _sort_key(card: Card) -> tuple[Any, ...]:
    item = card.item
    return (
        PRIORITY_ORDER[item.priority],
        item.decide_by or date.max,
        item.season_target or "9999",
        item.title.casefold(),
    )


@dataclass(frozen=True)
class Board:
    """The plans of one tab, in groups, with how many plans each tab holds."""

    groups: list[tuple[str, list[Card]]]
    counts: dict[str, int]

    @property
    def empty(self) -> bool:
        """Whether the tab shows no plan at all."""
        return not any(cards for _key, cards in self.groups)


def board(session: Session, filters: BoardFilters, today: date) -> Board:
    """Return the board: the plans of the tab asked for, grouped and sorted.

    An open tab groups by status, planned before ideas; the archive by how a
    plan ended, with the old passed-over candidates apart until they are moved
    under the plan they were offered for.
    """
    items = list(session.scalars(select(WishlistItem)))
    counts = dict.fromkeys(TABS, 0)
    for item in items:
        counts[tab_of(item)] += 1
    counts[TAB_OFFERS] = int(session.scalar(select(func.count(WishlistOffer.id))) or 0)
    if filters.tab == TAB_OFFERS:
        return Board(groups=[], counts=counts)
    chosen = [item for item in items if tab_of(item) == filters.tab and _matches(item, filters)]
    cards = _cards(session, chosen, today)
    if filters.tab == TAB_ARCHIVE:
        keys = ("candidates", WishStatus.DONE.value, WishStatus.DROPPED.value)

        def key_of(card: Card) -> str:
            if card.item.kind is WishKind.REJECTED_CANDIDATE:
                return "candidates"
            return card.item.status.value

        archive_sort = True
    else:
        keys = (WishStatus.PLANNED.value, WishStatus.IDEA.value)

        def key_of(card: Card) -> str:
            return card.item.status.value

        archive_sort = False
    groups: list[tuple[str, list[Card]]] = []
    for key in keys:
        members = [card for card in cards if key_of(card) == key]
        if archive_sort:
            members.sort(
                key=lambda card: (card.item.closed_on or date.min, card.item.id), reverse=True
            )
        else:
            members.sort(key=_sort_key)
        groups.append((key, members))
    return Board(groups=groups, counts=counts)


def _matches(item: WishlistItem, filters: BoardFilters) -> bool:
    if filters.season is not None and item.season_target != filters.season:
        return False
    if filters.species_id is not None and item.species_id != filters.species_id:
        return False
    if filters.priority is not None and (item.priority or WishPriority.WANT) != filters.priority:
        return False
    return filters.search is None or filters.search.casefold() in item.title.casefold()


def _cards(session: Session, items: list[WishlistItem], today: date) -> list[Card]:
    if not items:
        return []
    ids = [item.id for item in items]
    notes = {
        item_id: (count, last)
        for item_id, count, last in session.execute(
            select(
                WishlistNote.item_id,
                func.count(WishlistNote.id),
                func.max(WishlistNote.created_at),
            )
            .where(WishlistNote.item_id.in_(ids))
            .group_by(WishlistNote.item_id)
        )
    }
    offers: dict[int, list[int]] = {}
    for item_id, status in session.execute(
        select(WishlistOffer.item_id, WishlistOffer.status).where(WishlistOffer.item_id.in_(ids))
    ):
        counted = offers.setdefault(item_id, [0, 0])
        counted[1] += 1
        if status is not WishOfferStatus.REJECTED:
            counted[0] += 1
    species = {row.id: row for row in session.scalars(select(Species))}
    animal_ids = {item.pair_with_id for item in items if item.pair_with_id} | {
        item.result_animal_id for item in items if item.result_animal_id
    }
    animals = (
        {row.id: row for row in session.scalars(select(Animal).where(Animal.id.in_(animal_ids)))}
        if animal_ids
        else {}
    )
    cards: list[Card] = []
    for item in items:
        count, last = notes.get(item.id, (0, None))
        open_offers, all_offers = offers.get(item.id, [0, 0])
        issues = (
            len(plans.genetics_check(session, item))
            if item.status in OPEN and item.pair_with_id is not None
            else 0
        )
        cards.append(
            Card(
                item=item,
                species=species.get(item.species_id) if item.species_id else None,
                partner=animals.get(item.pair_with_id) if item.pair_with_id else None,
                result=animals.get(item.result_animal_id) if item.result_animal_id else None,
                notes=count,
                last_note=last,
                offers_open=open_offers,
                offers_total=all_offers,
                issues=issues,
                due=due_state(item, today),
            )
        )
    return cards


# Elsewhere in the add-on


def for_animal(session: Session, animal_id: int) -> tuple[list[WishlistItem], WishlistItem | None]:
    """Return the open plans meant to pair with an animal, and the plan it came from."""
    meant = list(
        session.scalars(
            select(WishlistItem)
            .where(WishlistItem.pair_with_id == animal_id, WishlistItem.status.in_(OPEN))
            .order_by(WishlistItem.season_target, WishlistItem.title)
        )
    )
    origin = session.scalar(select(WishlistItem).where(WishlistItem.result_animal_id == animal_id))
    return meant, origin


def decisions_due(session: Session, today: date) -> list[WishlistItem]:
    """Return the open plans whose decision is due within the next few days or overdue."""
    return list(
        session.scalars(
            select(WishlistItem)
            .where(
                WishlistItem.status.in_(OPEN),
                WishlistItem.decide_by.is_not(None),
                WishlistItem.decide_by <= today + timedelta(days=SOON_DAYS),
            )
            .order_by(WishlistItem.decide_by, WishlistItem.title)
        )
    )


__all__ = [
    "TABS",
    "Board",
    "BoardFilters",
    "Card",
    "FlowError",
    "Fulfilment",
    "OfferForm",
    "SeasonMoney",
    "add_note",
    "add_offer",
    "adopt",
    "adoptable_targets",
    "board",
    "board_filters",
    "choose_offer",
    "close",
    "decisions_due",
    "for_animal",
    "fulfil",
    "log",
    "log_changes",
    "next_season",
    "notes_of",
    "offers_of",
    "parse_fulfilment",
    "parse_offer",
    "postpone",
    "reject_offer",
    "remove",
    "remove_note",
    "remove_offer",
    "reopen",
    "reopen_offer",
    "season_money",
    "set_budget",
    "set_status",
    "snapshot",
]
