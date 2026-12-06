"""A feed that takes what it fed off the stock, in the same breath.

The feed event has carried a size, a colony and a litter since T05, and they
stayed empty until the colonies existed and until a feed knew what the animal
eats. This is where the two meet.

*One transaction.* The event and the movement it causes are written in the same
session and committed together. A feed whose movement cannot be written is not
stored either, because a timeline saying "fed a hopper" while the colony still
counts it is exactly the mismatch the stock screen exists to catch.

*Where it came from is chosen, not guessed.* A rodent is taken from a litter,
and the litter decides the size - the size of that litter today, which is what
the movement records. A roach or a cricket is taken from one size in one bin.
What was fed can also come from outside the stock altogether - a bag of frozen
mice from the shop - and then nothing is taken off anything. The stock is never
refused for running short: a count that goes below nothing is a mismatch the
stock screen shows, with a count of the bin to settle it, and refusing the feed
would only mean the feed was not recorded.

*A refusal of live prey can be put back.* Frozen prey that was refused is
thrown away, so its movement stays. A live one walks back into its box, and one
tap writes the same number back against the same size, litter and colony -
once. Insects are always live, and of a feed only partly eaten the ones left
over can go back the same way.

*Offered, then confirmed.* Prey left in a box overnight is written as offered
and confirmed in the morning: taken, refused, or for counted food how many were
eaten. The stock moves when it was offered, because that is when it left the
box.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import diet, events, feed_history, feeders
from app.diet import INSECTS
from app.enums import EventType, FeederKind, FoodGroup, PreyState, StockReason
from app.events import REASON_NOT_BACK, REASON_PAYLOAD, REASON_SOURCE, EventError
from app.i18n import local_today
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

# How a source is written in the form: the size of a litter, one size in one
# bin, or a size that comes from outside the stock.
LITTER: str = "litter"
STOCK: str = "stock"
ITEM: str = "item"


@dataclass(frozen=True)
class Source:
    """Something a feed can be taken from, and how much of it is left."""

    value: str
    colony: Colony
    item: FeederItem
    litter: Litter | None
    remaining: int


@dataclass(frozen=True)
class Offered:
    """One feeder species as the feed form offers it: from the stock, or not."""

    species: FeederSpecies
    stock: list[Source]
    items: list[FeederItem]


def _active_colonies(session: Session, species_id: int) -> list[Colony]:
    return list(
        session.scalars(
            select(Colony)
            .where(Colony.species_id == species_id, Colony.active.is_(True))
            .order_by(Colony.name, Colony.id)
        )
    )


def offered(session: Session, menu: diet.FeedMenu, today: date | None = None) -> list[Offered]:
    """Return what the feed form can take a feed from, species by species.

    Only the feeders the menu offers are here, so a tortoise's form has no
    colony to take a mouse from. A litter or a bin with nothing left in it is
    not offered; the size itself still is, as food from outside the stock.
    """
    day = today or local_today()
    found: list[Offered] = []
    for choice in menu.feeders:
        stock: list[Source] = []
        for colony in _active_colonies(session, choice.species.id):
            if choice.species.kind is FeederKind.RODENT:
                for entry in feeders.litters_of(session, colony.id, choice.items, day):
                    if entry.item is None or entry.remaining <= 0:
                        continue
                    stock.append(
                        Source(
                            value=f"{LITTER}:{entry.litter.id}",
                            colony=colony,
                            item=entry.item,
                            litter=entry.litter,
                            remaining=entry.remaining,
                        )
                    )
                continue
            held = feeders.colony_quantities(session, colony.id)
            for item in choice.items:
                left = held.get(item.id, 0)
                if left > 0:
                    stock.append(
                        Source(
                            value=f"{STOCK}:{item.id}:{colony.id}",
                            colony=colony,
                            item=item,
                            litter=None,
                            remaining=left,
                        )
                    )
        found.append(Offered(species=choice.species, stock=stock, items=choice.items))
    return found


@dataclass(frozen=True)
class Preset:
    """What the feed form starts at: the animal's last feed, where still on offer."""

    food_group: FoodGroup | None
    source: str
    count: int | None
    dusted: list[str]
    last: Event | None


def last_feed(session: Session, animal_id: int) -> Event | None:
    """Return the animal's newest feed, whatever came of it."""
    return session.scalar(
        select(Event)
        .where(Event.animal_id == animal_id, Event.type == EventType.FEED)
        .order_by(Event.ts.desc(), Event.id.desc())
        .limit(1)
    )


def last_meal(session: Session, animal_id: int, looked_at: int = 30) -> Event | None:
    """Return the newest feed that was eaten: what the last-fed tile names.

    A refusal or a feed still left in the box is not a meal, the same as the
    tile's date counts it.
    """
    for event in session.scalars(
        select(Event)
        .where(Event.animal_id == animal_id, Event.type == EventType.FEED)
        .order_by(Event.ts.desc(), Event.id.desc())
        .limit(looked_at)
    ):
        if event.payload.get("accepted", True) and not event.payload.get("pending"):
            return event
    return None


def _group_of(raw: object, menu: diet.FeedMenu) -> FoodGroup | None:
    try:
        group = FoodGroup(str(raw))
    except ValueError:
        return menu.default
    return group if group in menu.groups else menu.default


def _source_like(last: dict[str, object], choices: list[Offered]) -> str:
    """The option that gives the same size from the same box as last time.

    A litter has grown since, so a rodent is matched by size: the oldest litter
    that is that size today. A size fed from the stock and no longer held there
    is not swapped for one from outside, which would take nothing off the
    stock; the form then starts empty and the keeper chooses.
    """
    raw_item = last.get("feeder_item_id")
    if raw_item in (None, ""):
        return ""
    try:
        item_id = int(str(raw_item))
    except ValueError:
        return ""
    colony = str(last.get("colony_id") or "")
    matches = [source for block in choices for source in block.stock if source.item.id == item_id]
    for source in matches:
        if str(source.colony.id) == colony:
            return source.value
    if matches:
        return matches[0].value
    if colony:
        return ""
    if any(item.id == item_id for block in choices for item in block.items):
        return f"{ITEM}:{item_id}"
    return ""


def preset(
    session: Session,
    animal_id: int,
    menu: diet.FeedMenu,
    choices: list[Offered],
    now: datetime | None = None,
) -> Preset:
    """Return the feed form's starting values, so one tap repeats the last feed.

    The last feed given at the same part of the day: in the morning the
    greens, in the evening the crickets, for an animal fed twice a day.
    """
    last = feed_history.same_phase_feed(session, animal_id, now)
    if last is None:
        return Preset(menu.default, "", None, [], None)
    given = dict(last.payload)
    count = given.get("count")
    return Preset(
        food_group=_group_of(given.get("food_group"), menu),
        source=_source_like(given, choices),
        count=int(str(count)) if count not in (None, "") and str(count).isdigit() else None,
        dusted=[str(kind) for kind in given.get("dusted") or []],
        last=last,
    )


@dataclass(frozen=True)
class SaladPreset:
    """What the salad form starts at: the bowl last given, plant by plant."""

    plant_ids: list[int]
    dusted: list[str]
    last: Event | None
    # Every plant of the recent salads, newest first: the order the form lists them in.
    recent_ids: list[int] = field(default_factory=list)


def salad_preset(session: Session, animal_id: int, looked_at: int = 60) -> SaladPreset:
    """Return the plants and supplements of the animal's last salad.

    A keeper mixes the same bowl for days at a time, so the last one is the
    best start for the next: one tap repeats it, a tick or two changes it.
    """
    found: SaladPreset | None = None
    recent: list[int] = []
    for event in session.scalars(
        select(Event)
        .where(Event.animal_id == animal_id, Event.type == EventType.FEED)
        .order_by(Event.ts.desc(), Event.id.desc())
        .limit(looked_at)
    ):
        ids = [int(value) for value in event.payload.get("plant_ids") or [] if str(value).isdigit()]
        if not ids:
            continue
        recent.extend(ids)
        if found is None:
            found = SaladPreset(
                plant_ids=ids,
                dusted=[str(kind) for kind in event.payload.get("dusted") or []],
                last=event,
            )
    if found is None:
        return SaladPreset(plant_ids=[], dusted=[], last=None)
    return SaladPreset(found.plant_ids, found.dusted, found.last, recent)


def _number(raw: str) -> int:
    try:
        return int(raw)
    except ValueError as error:
        raise EventError(REASON_SOURCE) from error


def _from_litter(session: Session, litter_id: int, day: date) -> Source:
    litter = session.get(Litter, litter_id)
    if litter is None:
        raise EventError(REASON_SOURCE)
    colony = session.get(Colony, litter.colony_id)
    if colony is None or not colony.active:
        raise EventError(REASON_SOURCE)
    item = feeders.size_for_age(
        feeders.items_of(session, colony.species_id), (day - litter.born_date).days
    )
    if item is None:
        raise EventError(REASON_SOURCE)
    return Source(
        value=f"{LITTER}:{litter.id}", colony=colony, item=item, litter=litter, remaining=0
    )


def _from_bin(session: Session, item_id: int, colony_id: int) -> Source:
    item = session.get(FeederItem, item_id)
    colony = session.get(Colony, colony_id)
    if item is None or colony is None or not colony.active:
        raise EventError(REASON_SOURCE)
    feeder = session.get(FeederSpecies, colony.species_id)
    # A rodent is taken from a litter, never from a size: the size of a litter
    # is worked out from its age, and a movement against the size alone would
    # not come off any litter at all.
    if feeder is None or feeder.kind is FeederKind.RODENT or item.species_id != colony.species_id:
        raise EventError(REASON_SOURCE)
    return Source(
        value=f"{STOCK}:{item.id}:{colony.id}", colony=colony, item=item, litter=None, remaining=0
    )


def resolve(session: Session, raw: str, day: date) -> tuple[FeederItem, Source | None]:
    """Return the size a feed names, and the stock it comes from if any.

    Raises EventError for anything that is not one of the three shapes, or that
    points at a litter or bin that is gone, closed or of another species.
    """
    kind, _, rest = raw.partition(":")
    if kind == ITEM:
        item = session.get(FeederItem, _number(rest))
        if item is None:
            raise EventError(REASON_SOURCE)
        return item, None
    if kind == LITTER:
        source = _from_litter(session, _number(rest), day)
        return source.item, source
    if kind == STOCK:
        item_part, _, colony_part = rest.partition(":")
        source = _from_bin(session, _number(item_part), _number(colony_part))
        return source.item, source
    raise EventError(REASON_SOURCE)


def feed(
    session: Session,
    animal: Animal,
    species: Species,
    payload: dict[str, Any],
    *,
    source: str | None = None,
    note: str | None = None,
    user: str | None = None,
    now: datetime | None = None,
) -> Event:
    """Record a feed, and take what was fed off the stock it came from.

    Nothing is committed here. The caller commits once, so the event and the
    movement are stored together or not at all.
    """
    moment = now or datetime.now(UTC)
    given = dict(payload)
    taken: Source | None = None
    if source not in (None, ""):
        item, taken = resolve(session, str(source), moment.date())
        named = given.get("feeder_item_id")
        if named not in (None, "") and str(named) != str(item.id):
            raise EventError(REASON_SOURCE)
        given["feeder_item_id"] = str(item.id)

    prepared = diet.prepare_feed(
        session, species, given, usual=diet.usual_prey_state(session, animal.id)
    )
    if taken is not None:
        prepared["colony_id"] = taken.colony.id
        if taken.litter is not None:
            prepared["litter_id"] = taken.litter.id

    event = events.record(
        session,
        EventType.FEED,
        animal=animal,
        payload=prepared,
        note=note,
        user=user,
        ts=moment,
    )
    if taken is not None:
        feeders.record(
            session,
            taken.colony,
            taken.item,
            -int(event.payload.get("count") or 1),
            StockReason.FEED,
            litter=taken.litter,
            ts=event.ts,
            user=user,
            event_id=event.id,
        )
    return event


def _movements(session: Session, event_id: int) -> list[StockMovement]:
    return list(
        session.scalars(
            select(StockMovement)
            .where(StockMovement.event_id == event_id)
            .order_by(StockMovement.id)
        )
    )


def _alive(event: Event) -> bool:
    """Whether what was fed walks back into a box: live prey, or any insect."""
    if event.payload.get("prey_state") == PreyState.LIVE.value:
        return True
    try:
        return FoodGroup(str(event.payload.get("food_group"))) in INSECTS
    except ValueError:
        return False


def leftover(event: Event) -> int:
    """Return how many of what was fed were not eaten.

    All of it for a refusal, the difference for a feed partly eaten, nothing
    for a whole meal or a feed still waiting to be confirmed.
    """
    if event.type is not EventType.FEED or event.payload.get("pending"):
        return 0
    count = int(event.payload.get("count") or 1)
    if not event.payload.get("accepted", True):
        return count
    eaten = event.payload.get("eaten")
    if eaten is None:
        return 0
    return max(0, count - int(eaten))


def can_put_back(event: Event, movements: list[StockMovement]) -> bool:
    """Whether some of this feed was left, alive, taken from stock and not yet returned."""
    if event.type is not EventType.FEED:
        return False
    if leftover(event) <= 0 or not _alive(event):
        return False
    if any(movement.reason is StockReason.RETURN for movement in movements):
        return False
    return any(movement.reason is StockReason.FEED and movement.delta < 0 for movement in movements)


def put_back(session: Session, event: Event, user: str | None = None) -> StockMovement:
    """Write what was left of a live feed back into the box it came out of."""
    movements = _movements(session, event.id)
    if not can_put_back(event, movements):
        raise EventError(REASON_NOT_BACK)
    taken = next(
        movement
        for movement in movements
        if movement.reason is StockReason.FEED and movement.delta < 0
    )
    colony = session.get(Colony, taken.colony_id) if taken.colony_id is not None else None
    item = session.get(FeederItem, taken.feeder_item_id)
    if colony is None or item is None:
        raise EventError(REASON_NOT_BACK)
    litter = session.get(Litter, taken.litter_id) if taken.litter_id is not None else None
    return feeders.record(
        session,
        colony,
        item,
        min(leftover(event), -taken.delta),
        StockReason.RETURN,
        litter=litter,
        user=user,
        event_id=event.id,
    )


# How an offered feed turned out.
TAKEN: str = "taken"
REFUSED: str = "refused"
PARTLY: str = "partly"
OUTCOMES: frozenset[str] = frozenset({TAKEN, REFUSED, PARTLY})


def confirm(
    session: Session,
    event: Event,
    outcome: str,
    *,
    eaten: str | int | None = None,
    give_back: bool = False,
    user: str | None = None,
) -> Event:
    """Settle a feed that was offered: taken, refused or partly eaten.

    The day of the feed stays the day it was offered. With `give_back`, what
    was left of a live feed taken from the stock goes back to it in the same
    transaction. Nothing is committed here.
    """
    if not events.is_pending(event) or outcome not in OUTCOMES:
        raise EventError(REASON_PAYLOAD)
    given = {key: value for key, value in event.payload.items() if key not in {"pending", "eaten"}}
    if outcome == TAKEN:
        given["accepted"] = True
    elif outcome == REFUSED:
        given["accepted"] = False
    else:
        if eaten in (None, ""):
            raise EventError(events.REASON_COUNT)
        given["eaten"] = eaten
        given["accepted"] = True
    event.payload = events.validate_payload(EventType.FEED, given)
    if user:
        event.user = user
    session.flush()
    if give_back and can_put_back(event, _movements(session, event.id)):
        put_back(session, event, user=user)
    return event


def returnable(session: Session, entries: list[Event]) -> set[int]:
    """Return the ids of the feeds among these that can still be put back."""
    candidates = [
        event
        for event in entries
        if event.type is EventType.FEED
        and leftover(event) > 0
        and event.payload.get("colony_id") is not None
    ]
    if not candidates:
        return set()
    by_event: dict[int, list[StockMovement]] = {event.id: [] for event in candidates}
    for movement in session.scalars(
        select(StockMovement).where(StockMovement.event_id.in_(list(by_event)))
    ):
        if movement.event_id is not None:
            by_event[movement.event_id].append(movement)
    return {event.id for event in candidates if can_put_back(event, by_event[event.id])}


def put_back_ids(session: Session, entries: list[Event]) -> set[int]:
    """Return the ids of the feeds among these whose prey was put back."""
    ids = [event.id for event in entries if event.type is EventType.FEED]
    if not ids:
        return set()
    return {
        movement.event_id
        for movement in session.scalars(
            select(StockMovement).where(
                StockMovement.event_id.in_(ids), StockMovement.reason == StockReason.RETURN
            )
        )
        if movement.event_id is not None
    }


__all__ = [
    "ITEM",
    "LITTER",
    "STOCK",
    "Offered",
    "Source",
    "can_put_back",
    "feed",
    "offered",
    "put_back",
    "put_back_ids",
    "resolve",
    "returnable",
]
