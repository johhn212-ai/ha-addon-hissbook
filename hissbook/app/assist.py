"""Records and questions that come from Home Assistant: a voice assistant, a script, a button.

Home Assistant fires ``hissbook_request`` and this answers with
``hissbook_response`` carrying the same ``request_id`` (``app.assist_listener``
keeps the connection). Three decisions shape it.

*Nothing heard is written straight away.* ``log`` only prepares a record: it is
tried against the same checks as the forms, rolled back, and handed out as a
draft with a short code and everything needed to read it back. ``confirm`` with
that code writes it. A misheard number is caught by the keeper, not found on a
chart in spring.

*What is confirmed is what was read back.* The draft keeps the animals, the
food and the source it settled on, by id, so nothing is looked up a second time
between the question and the yes.

*The answer is figures and codes, not sentences.* Whoever asked puts it into
words, in the language and the voice they speak. Names of animals, food and
plants are in the add-on's own language.

Names are matched the way they are spoken: without accents, and with the
endings a Czech sentence puts on them ("zvaž Kinga", "nakrm Káju").
"""

from __future__ import annotations

import logging
import re
import secrets
import threading
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from difflib import SequenceMatcher
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import diet, events, feed_history, feeding, glance, home_care, notify, overview, plants
from app.db import session_scope
from app.enums import EventType, FoodGroup, LengthMeasure
from app.events import EventError
from app.i18n import get_timezone, local_day, local_text, local_today, set_language
from app.labels import food_group_label
from app.models import Animal, Enclosure, Event, FeederItem, FeederSpecies, Plant, Species

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

# How long a draft waits for its yes.
DRAFT_FOR: Final[timedelta] = timedelta(minutes=3)
# A yes that comes this soon was not said by anybody: an assistant that
# confirms in the same breath has not asked. The draft stays.
ASKED_FOR: Final[timedelta] = timedelta(seconds=2)
MAX_DRAFTS: Final[int] = 20
MAX_ANIMALS: Final[int] = 30
MAX_OPTIONS: Final[int] = 15

E_ACTION: Final[str] = "unknown_action"
E_KIND: Final[str] = "unknown_kind"
E_NO_ANIMAL: Final[str] = "animal_missing"
E_UNKNOWN_ANIMAL: Final[str] = "animal_unknown"
E_AMBIGUOUS_ANIMAL: Final[str] = "animal_ambiguous"
E_NO_PLACE: Final[str] = "animal_without_place"
E_NO_FOOD: Final[str] = "food_missing"
E_UNKNOWN_FOOD: Final[str] = "food_unknown"
E_SIZE: Final[str] = "food_size_missing"
E_VALUE: Final[str] = "value_missing"
E_CODE: Final[str] = "draft_unknown"
E_TOO_SOON: Final[str] = "draft_not_read_back"
E_NOTHING_TO_UNDO: Final[str] = "nothing_to_undo"
E_BROKEN: Final[str] = "internal"

OUTCOMES: Final[frozenset[str]] = frozenset({"taken", "refused", "partly", "offered"})
# What a request may ask to have written, and the event it becomes.
KINDS: Final[dict[str, EventType]] = {
    "feed": EventType.FEED,
    "weight": EventType.WEIGHT,
    "length": EventType.LENGTH,
    "shed": EventType.SHED,
    "defecation": EventType.DEFECATION,
    "water": EventType.WATER,
    "cleaning": EventType.CLEANING,
    "note": EventType.NOTE,
}


class RequestError(Exception):
    """A request that cannot be met, with what the asker needs to put it right."""

    def __init__(self, code: str, **details: Any) -> None:  # noqa: ANN401
        super().__init__(code)
        self.code = code
        self.details = details


# --- Names as they are spoken -------------------------------------------------


def _words(text: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", text.casefold())
    bare = "".join(character for character in plain if not unicodedata.combining(character))
    return re.findall(r"[a-z0-9]+", bare)


def _shared(one: str, other: str) -> int:
    length = 0
    for left, right in zip(one, other, strict=False):
        if left != right:
            break
        length += 1
    return length


def _closeness(spoken: str, written: str) -> int:
    """How many letters a spoken word shares with a name, 0 when it is another word."""
    if spoken == written:
        return len(written) + 1
    if min(len(spoken), len(written)) < 3 or abs(len(spoken) - len(written)) > 3:
        return 0
    shared = _shared(spoken, written)
    return shared if shared >= max(3, len(written) - 2) else 0


def _name_score(spoken: list[str], written: list[str]) -> int:
    """Score a whole name: every word said has to belong to it."""
    if not spoken or not written:
        return 0
    total = 0
    for word in spoken:
        best = max(_closeness(word, other) for other in written)
        if best == 0:
            return 0
        total += best
    return total


def _best[T](scored: Iterable[tuple[int, T]]) -> list[T]:
    found = [(score, item) for score, item in scored if score > 0]
    if not found:
        return []
    top = max(score for score, _ in found)
    return [item for score, item in found if score == top]


# --- Who it is about ----------------------------------------------------------


def _kept(session: Session) -> list[Animal]:
    return list(
        session.scalars(
            select(Animal)
            .where(Animal.deleted_at.is_(None), Animal.status.not_in(overview.NOT_FED))
            .order_by(Animal.uid)
        )
    )


def _called(animal: Animal) -> str:
    return animal.name or animal.uid


def _group(session: Session, spoken: list[str], kept: list[Animal]) -> list[Animal]:
    """Return every animal of a kind named in the plural: "agamy", "the dragons"."""
    if len(spoken) != 1 or len(spoken[0]) < 4:
        return []
    species = {row.id: row for row in session.scalars(select(Species))}
    meant = {
        species_id
        for species_id, row in species.items()
        for name in (row.name_i18n or {}).values()
        if any(_closeness(spoken[0], word) for word in _words(name))
    }
    return [animal for animal in kept if animal.species_id in meant]


def _one_name(session: Session, text: str, kept: list[Animal]) -> list[Animal]:
    spoken = _words(text)
    if not spoken:
        return []
    by_uid = [animal for animal in kept if _words(animal.uid) == spoken]
    if by_uid:
        return by_uid
    named = _best((_name_score(spoken, _words(animal.name or "")), animal) for animal in kept)
    if len(named) == 1:
        return named
    if len(named) > 1:
        raise RequestError(
            E_AMBIGUOUS_ANIMAL, said=text, options=[_who(session, row) for row in named]
        )
    several = _group(session, spoken, kept)
    if several:
        return several
    # Speech recognition writes "Safyra" and "Kalahary": close enough to ask
    # about, since the name is read back before anything is written.
    whole = "".join(spoken)
    near = [
        (SequenceMatcher(None, whole, "".join(_words(animal.name or ""))).ratio(), animal)
        for animal in kept
        if animal.name
    ]
    near.sort(key=lambda pair: pair[0], reverse=True)
    if near and near[0][0] >= 0.75 and (len(near) == 1 or near[0][0] - near[1][0] >= 0.1):
        return [near[0][1]]
    raise RequestError(
        E_UNKNOWN_ANIMAL, said=text, options=[_called(row) for row in kept][:MAX_ANIMALS]
    )


def _names_in(raw: object) -> list[str]:
    if isinstance(raw, list):
        return [str(value).strip() for value in raw if str(value).strip()]
    return [part.strip() for part in re.split(r"[,;]", str(raw or "")) if part.strip()]


def find_animals(session: Session, raw: object) -> list[Animal]:
    """Return the animals a request names, each once, in the order they were said."""
    names = _names_in(raw)
    if not names:
        raise RequestError(E_NO_ANIMAL)
    kept = _kept(session)
    found: dict[int, Animal] = {}
    for name in names:
        for animal in _one_name(session, name, kept):
            found.setdefault(animal.id, animal)
    return list(found.values())[:MAX_ANIMALS]


def _who(session: Session, animal: Animal) -> dict[str, Any]:
    species = session.get(Species, animal.species_id)
    place = session.get(Enclosure, animal.enclosure_id) if animal.enclosure_id else None
    return {
        "name": _called(animal),
        "uid": animal.uid,
        "species": local_text(species.name_i18n) if species is not None else None,
        "place": place.name if place is not None else None,
    }


# --- What it was fed ----------------------------------------------------------


@dataclass(frozen=True)
class Food:
    """A food settled on, as the feed form would have sent it."""

    payload: dict[str, Any]
    source: str | None = None
    count: int | None = None


def _feeder_name(species: FeederSpecies, item: FeederItem) -> str:
    return f"{local_text(species.name_i18n)}, {local_text(item.name_i18n)}"


def _all_words(names: dict[str, str] | None) -> list[str]:
    return [word for name in (names or {}).values() for word in _words(name)]


def _salad(
    session: Session, species: Species, menu: diet.FeedMenu, animal: Animal, text: str
) -> list[int] | None:
    """Return the plants of a bowl, or None when some part of it is no plant."""
    if not menu.eats_plants:
        return None
    offered = plants.recent_first(
        plants.for_feeding(session, species, menu.groups),
        feeding.salad_preset(session, animal.id).recent_ids,
    )
    chosen: list[int] = []
    for part in re.split(r"[,;+]|\s+(?:a|and|s)\s+", text):
        spoken = _words(part)
        if not spoken:
            continue
        found = _best((_plant_score(spoken, plant), plant) for plant in offered)
        if not found:
            return None
        # The list starts with what this animal gets, so the first of equals is
        # the one the keeper means.
        chosen.append(found[0].id)
    return list(dict.fromkeys(chosen)) or None


def _plant_score(spoken: list[str], plant: Plant) -> int:
    best = 0
    for name in (plant.name_i18n or {}).values():
        words = _words(name)
        score = _name_score(spoken, words)
        if score:
            # "Dandelion" is the plant called so before the one that mentions it.
            leads = bool(words) and _closeness(spoken[0], words[0]) > 0
            best = max(best, score * 2 + (1 if leads else 0))
    return best


def _sizes(menu: diet.FeedMenu, text: str) -> list[tuple[FeederSpecies, FeederItem]]:
    """Return the sizes of the feeders a few words may mean, all equally likely."""
    spoken = [word for word in _words(text) if not word.isdigit()]
    scored: list[tuple[int, tuple[FeederSpecies, FeederItem]]] = []
    for choice in menu.feeders:
        kind = _all_words(choice.species.name_i18n)
        for item in choice.items:
            size = _all_words(item.name_i18n)
            kinds = sum(1 for word in spoken if any(_closeness(word, other) for other in kind))
            either = sum(
                1 for word in spoken if any(_closeness(word, other) for other in [*kind, *size])
            )
            scored.append((either * 10 + kinds, (choice.species, item)))
    return _best(scored)


def _group_named(menu: diet.FeedMenu, text: str) -> FoodGroup | None:
    spoken = _words(text)
    named = _best(
        (_name_score(spoken, _words(food_group_label(offer.group))), offer.group)
        for offer in menu.offers
    )
    return named[0] if named else None


def _can_be_fed(menu: diet.FeedMenu, session: Session, species: Species) -> list[str]:
    names = [_feeder_name(choice.species, item) for choice in menu.feeders for item in choice.items]
    if menu.eats_plants:
        names += [
            local_text(plant.name_i18n)
            for plant in plants.for_feeding(session, species, menu.groups)
        ]
    return names[:MAX_OPTIONS]


def _as_before(
    session: Session, animal: Animal, menu: diet.FeedMenu, choices: list[feeding.Offered]
) -> Food | None:
    """Return the last feed given at this part of the day, to be given again."""
    start = feeding.preset(session, animal.id, menu, choices)
    if start.last is None:
        return None
    before = start.last.payload
    payload: dict[str, Any] = {"food_group": before.get("food_group")}
    if start.dusted:
        payload["dusted"] = start.dusted
    if before.get("plant_ids"):
        payload["plant_ids"] = list(before["plant_ids"])
        return Food(payload)
    if before.get("feeder_item_id") and not start.source:
        # Fed from the stock last time and no longer held there: which one it
        # is now is for the keeper to say.
        return None
    return Food(payload, source=start.source or None, count=start.count)


def find_food(session: Session, animal: Animal, species: Species, text: str) -> Food:
    """Return what a few spoken words mean for this animal, or its usual food for none."""
    menu = diet.menu_for(session, species)
    choices = feeding.offered(session, menu)
    usual = _as_before(session, animal, menu, choices)
    if not text.strip():
        if usual is None:
            raise RequestError(
                E_NO_FOOD,
                animal=_called(animal),
                options=_can_be_fed(menu, session, species),
            )
        return usual
    bowl = _salad(session, species, menu, animal, text)
    if bowl:
        return Food({"plant_ids": bowl})

    found = _sizes(menu, text)
    if not found:
        group = _group_named(menu, text)
        if group is not None:
            return Food({"food_group": group.value})
        raise RequestError(
            E_UNKNOWN_FOOD,
            said=text,
            animal=_called(animal),
            options=_can_be_fed(menu, session, species),
        )
    item = _settle_size(session, animal, found, choices)
    if item is None:
        raise RequestError(
            E_SIZE,
            said=text,
            animal=_called(animal),
            options=[_feeder_name(kind, size) for kind, size in found][:MAX_OPTIONS],
        )
    last = feed_history.same_phase_feed(session, animal.id)
    same_box = (
        last.payload.get("colony_id")
        if last is not None and last.payload.get("feeder_item_id") == item.id
        else None
    )
    held = [source for block in choices for source in block.stock if source.item.id == item.id]
    source = next(
        (entry for entry in held if entry.colony.id == same_box), held[0] if held else None
    )
    count = (
        usual.count
        if usual is not None and last is not None and last.payload.get("feeder_item_id") == item.id
        else None
    )
    return Food(
        {}, source=source.value if source is not None else f"{feeding.ITEM}:{item.id}", count=count
    )


def _settle_size(
    session: Session,
    animal: Animal,
    found: list[tuple[FeederSpecies, FeederItem]],
    choices: list[feeding.Offered],
) -> FeederItem | None:
    """Choose between sizes: the only one, the one this animal gets, the one in stock."""
    by_id = {item.id: item for _, item in found}
    if len(by_id) == 1:
        return next(iter(by_id.values()))
    for event in session.scalars(events.timeline(animal.id, {EventType.FEED}).limit(30)):
        fed = event.payload.get("feeder_item_id")
        if isinstance(fed, int) and fed in by_id:
            return by_id[fed]
    held = {
        source.item.id
        for block in choices
        for source in block.stock
        if source.item.id in by_id and source.remaining > 0
    }
    return by_id[held.pop()] if len(held) == 1 else None


# --- Writing ------------------------------------------------------------------


@dataclass(frozen=True)
class Entry:
    """One record settled on, by id, so confirming looks nothing up again."""

    kind: EventType
    animal_id: int | None = None
    enclosure_id: int | None = None
    payload: dict[str, Any] = field(default_factory=dict)
    source: str | None = None
    note: str | None = None
    # A feed offered earlier that this one settles, and how it turned out.
    settles: int | None = None
    outcome: str | None = None


@dataclass
class Draft:
    """Records waiting for a yes."""

    entries: list[Entry]
    user: str | None
    when: datetime | None
    made_at: datetime


class _Desk:
    """The drafts handed out and the records last written, for this run of the add-on."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._drafts: dict[str, Draft] = {}
        self._written: tuple[datetime, list[int]] | None = None

    def put(self, draft: Draft) -> str:
        with self._lock:
            self._drop_old(draft.made_at)
            while len(self._drafts) >= MAX_DRAFTS:
                self._drafts.pop(next(iter(self._drafts)))
            code = self._new_code()
            self._drafts[code] = draft
            return code

    def _new_code(self) -> str:
        while True:
            code = f"{secrets.randbelow(9000) + 1000}"
            if code not in self._drafts:
                return code

    def _drop_old(self, now: datetime) -> None:
        for code in [key for key, row in self._drafts.items() if now - row.made_at > DRAFT_FOR]:
            del self._drafts[code]

    def take(self, code: str, now: datetime) -> Draft:
        with self._lock:
            self._drop_old(now)
            draft = self._drafts.get(code)
            if draft is None:
                raise RequestError(E_CODE)
            if now - draft.made_at < ASKED_FOR:
                raise RequestError(E_TOO_SOON, draft=code)
            return self._drafts.pop(code)

    def drop(self, code: str) -> bool:
        with self._lock:
            return self._drafts.pop(code, None) is not None

    def wrote(self, event_ids: list[int], now: datetime) -> None:
        with self._lock:
            self._written = (now, event_ids)

    def last_written(self, now: datetime) -> list[int]:
        with self._lock:
            if self._written is None or now - self._written[0] > events.UNDO_WINDOW:
                return []
            return list(self._written[1])

    def forget_written(self) -> None:
        with self._lock:
            self._written = None

    def clear(self) -> None:
        with self._lock:
            self._drafts.clear()
            self._written = None


desk: Final[_Desk] = _Desk()


def _whole(raw: object) -> int | None:
    if raw in (None, ""):
        return None
    try:
        return round(float(str(raw).replace(",", ".").replace(" ", "")))
    except (ValueError, OverflowError) as error:
        raise RequestError(E_VALUE, said=str(raw)) from error


def _needed(data: dict[str, Any], name: str) -> int:
    value = _whole(data.get(name))
    if value is None:
        raise RequestError(E_VALUE, field=name)
    return value


def _feed_entry(session: Session, animal: Animal, data: dict[str, Any]) -> Entry:
    outcome = str(data.get("outcome") or "taken")
    if outcome not in OUTCOMES:
        raise RequestError(E_VALUE, field="outcome")
    text = str(data.get("food") or "")
    eaten = _whole(data.get("eaten"))
    waiting = events.pending_feeds(session, animal.id)
    if waiting and outcome != "offered" and not text.strip():
        # Left in the box last night and gone in the morning: the same feed.
        return Entry(
            EventType.FEED,
            animal_id=animal.id,
            payload={"eaten": eaten} if outcome == "partly" else {},
            settles=waiting[-1].id,
            outcome=outcome,
        )
    species = session.get(Species, animal.species_id)
    if species is None:
        raise RequestError(E_BROKEN)
    food = find_food(session, animal, species, text)
    payload = dict(food.payload)
    count = _whole(data.get("count")) or food.count
    if count is not None:
        payload["count"] = count
    if data.get("dusted"):
        payload["dusted"] = _names_in(data["dusted"])
    payload["accepted"] = outcome in {"taken", "partly"}
    if outcome == "offered":
        payload["pending"] = True
    if outcome == "partly":
        if eaten is None:
            raise RequestError(E_VALUE, field="eaten")
        payload["eaten"] = eaten
    return Entry(
        EventType.FEED,
        animal_id=animal.id,
        payload=payload,
        source=food.source,
        note=str(data.get("note") or "") or None,
    )


def _usual_measure(session: Session, animal_id: int) -> LengthMeasure:
    last = events.latest(session, animal_id, EventType.LENGTH)
    try:
        return LengthMeasure(str(last.payload.get("measure"))) if last else LengthMeasure.TOTAL
    except ValueError:
        return LengthMeasure.TOTAL


def _animal_entry(session: Session, kind: EventType, animal: Animal, data: dict[str, Any]) -> Entry:
    if kind is EventType.FEED:
        return _feed_entry(session, animal, data)
    note = str(data.get("note") or "") or None
    payload: dict[str, Any] = {}
    if kind is EventType.WEIGHT:
        payload = {"grams": _needed(data, "grams")}
    elif kind is EventType.LENGTH:
        measure = str(data.get("measure") or "") or _usual_measure(session, animal.id).value
        payload = {"mm": _needed(data, "mm"), "measure": measure}
    elif kind is EventType.SHED:
        payload = {
            "stage": "opaque" if data.get("stage") == "opaque" else "shed",
            "complete": data.get("complete") is not False,
        }
    elif kind is EventType.NOTE and note is None:
        raise RequestError(E_VALUE, field="note")
    return Entry(kind, animal_id=animal.id, payload=payload, note=note)


def _entries(session: Session, kind: EventType, data: dict[str, Any]) -> list[Entry]:
    found = find_animals(session, data.get("animals"))
    if kind not in events.HOME_EVENTS:
        return [_animal_entry(session, kind, animal, data) for animal in found]
    # Water and cleaning belong to the place, once, however many live there.
    places: dict[int, None] = {}
    for animal in found:
        if animal.enclosure_id is None:
            raise RequestError(E_NO_PLACE, animal=_called(animal))
        places.setdefault(animal.enclosure_id)
    payload = (
        {"scope": "full" if data.get("scope") == "full" else "spot"}
        if kind is EventType.CLEANING
        else {}
    )
    return [Entry(kind, enclosure_id=place_id, payload=payload) for place_id in places]


def _write(session: Session, entry: Entry, user: str | None, when: datetime | None) -> Event:
    if entry.settles is not None:
        offered = session.get(Event, entry.settles)
        if offered is None:
            raise EventError(events.REASON_PAYLOAD)
        return feeding.confirm(
            session,
            offered,
            str(entry.outcome),
            eaten=entry.payload.get("eaten"),
            give_back=True,
            user=user,
        )
    if entry.enclosure_id is not None:
        place = session.get(Enclosure, entry.enclosure_id)
        if place is None:
            raise EventError(events.REASON_SUBJECT)
        return home_care.record(
            session, place, entry.kind, entry.payload, note=entry.note, user=user, ts=when
        )
    animal = session.get(Animal, entry.animal_id) if entry.animal_id is not None else None
    if animal is None or animal.deleted_at is not None:
        raise EventError(events.REASON_SUBJECT)
    species = session.get(Species, animal.species_id)
    if entry.kind is EventType.FEED and species is not None:
        return feeding.feed(
            session,
            animal,
            species,
            entry.payload,
            source=entry.source,
            note=entry.note,
            user=user,
            now=when,
        )
    return events.record(
        session,
        entry.kind,
        animal=animal,
        payload=entry.payload,
        note=entry.note,
        user=user,
        ts=when,
    )


# --- Reading back -------------------------------------------------------------


def _moment(at: datetime, today: date) -> dict[str, Any]:
    local = at.astimezone(get_timezone())
    return {
        "date": local.date().isoformat(),
        "time": local.strftime("%H:%M"),
        "days_ago": max(0, (today - local.date()).days),
    }


def _food_text(session: Session, event: Event) -> str | None:
    named = diet.feeders_named(session, [event])
    raw = event.payload.get("feeder_item_id")
    if isinstance(raw, int) and raw in named:
        return _feeder_name(named[raw].species, named[raw].item)
    if event.payload.get("prey"):
        return str(event.payload["prey"])
    group = event.payload.get("food_group")
    return food_group_label(str(group)) if group else None


def _outcome_of(event: Event) -> str:
    if event.payload.get("pending"):
        return "offered"
    if not event.payload.get("accepted", True):
        return "refused"
    return "partly" if event.payload.get("eaten") is not None else "taken"


def _feed_facts(session: Session, event: Event) -> dict[str, Any]:
    return {
        "food": _food_text(session, event),
        "count": event.payload.get("count"),
        "eaten": event.payload.get("eaten"),
        "dusted": event.payload.get("dusted"),
        "outcome": _outcome_of(event),
    }


def _described(
    session: Session, event: Event, doubt: events.Doubt | None, before: Event | None
) -> dict[str, Any]:
    """Return one record as it is read back before the yes, and after it."""
    said: dict[str, Any] = {"kind": event.type.value}
    if event.animal_id is not None:
        animal = session.get(Animal, event.animal_id)
        if animal is not None:
            said.update(_who(session, animal))
    elif event.enclosure_id is not None:
        place = session.get(Enclosure, event.enclosure_id)
        said["place"] = place.name if place is not None else None
        said["residents"] = [
            _called(row) for row in _kept(session) if row.enclosure_id == event.enclosure_id
        ]
    if event.type is EventType.FEED:
        said.update(_feed_facts(session, event))
        said["from_stock"] = event.payload.get("colony_id") is not None
    elif event.type is EventType.NOTE:
        said["note"] = event.note
    else:
        said.update(
            {key: value for key, value in event.payload.items() if key != events.UPKEEP_LOGS}
        )
    if before is not None:
        figure = "grams" if event.type is EventType.WEIGHT else "mm"
        said["last"] = {
            figure: before.payload.get(figure),
            **_moment(before.ts, local_today()),
        }
    if doubt is not None:
        said["doubtful"] = True
    return said


def _before(session: Session, entry: Entry) -> Event | None:
    if entry.animal_id is None or entry.kind not in {EventType.WEIGHT, EventType.LENGTH}:
        return None
    return events.latest(session, entry.animal_id, entry.kind)


def _doubt(session: Session, entry: Entry, when: datetime | None) -> events.Doubt | None:
    if entry.kind is not EventType.WEIGHT or entry.animal_id is None:
        return None
    return events.doubtful_weight(session, entry.animal_id, int(entry.payload["grams"]), when)


def _write_all(
    session: Session, entries: list[Entry], user: str | None, when: datetime | None
) -> tuple[list[int], list[dict[str, Any]]]:
    ids: list[int] = []
    said: list[dict[str, Any]] = []
    for entry in entries:
        before = _before(session, entry)
        doubt = _doubt(session, entry, when)
        event = _write(session, entry, user, when)
        # A feed offered yesterday and settled now is not taken back whole.
        if entry.settles is None:
            ids.append(event.id)
        said.append(_described(session, event, doubt, before))
    return ids, said


# --- What can be asked --------------------------------------------------------


def _log(data: dict[str, Any], now: datetime) -> dict[str, Any]:
    kind = KINDS.get(str(data.get("kind") or ""))
    if kind is None:
        raise RequestError(E_KIND, options=list(KINDS))
    user = str(data.get("user") or "").strip()[:60] or None
    when = events.moment_of(str(data.get("when") or ""), now)
    with session_scope() as session:
        entries = _entries(session, kind, data)
        # Tried for real and taken back, so what is read back has passed every
        # check the forms make and is what will be written.
        try:
            _, said = _write_all(session, entries, user, when)
        finally:
            session.rollback()
    code = desk.put(Draft(entries=entries, user=user, when=when, made_at=now))
    return {"draft": code, "entries": said, "when": when.isoformat() if when else None}


def _confirm(data: dict[str, Any], now: datetime) -> dict[str, Any]:
    draft = desk.take(str(data.get("draft") or "").strip(), now)
    with session_scope() as session:
        ids, said = _write_all(session, draft.entries, draft.user, draft.when)
    desk.wrote(ids, now)
    return {"written": True, "entries": said}


def _cancel(data: dict[str, Any], now: datetime) -> dict[str, Any]:
    return {"cancelled": desk.drop(str(data.get("draft") or "").strip())}


def _undo(data: dict[str, Any], now: datetime) -> dict[str, Any]:
    ids = desk.last_written(now)
    with session_scope() as session:
        found = [event for event in (session.get(Event, row) for row in ids) if event is not None]
        if not found:
            raise RequestError(E_NOTHING_TO_UNDO)
        said = [_described(session, event, None, None) for event in found]
        for event in found:
            events.remove(session, event)
    desk.forget_written()
    return {"undone": True, "entries": said}


def _measured(event: Event | None, figure: str, today: date) -> dict[str, Any] | None:
    if event is None:
        return None
    return {figure: event.payload.get(figure), **_moment(event.ts, today)}


def _status(data: dict[str, Any], now: datetime) -> dict[str, Any]:
    today = local_day(now)
    found: list[dict[str, Any]] = []
    with session_scope() as session:
        for animal in find_animals(session, data.get("animals")):
            species = session.get(Species, animal.species_id)
            look = glance.of(session, animal, species)
            meal = feeding.last_meal(session, animal.id)
            last = feeding.last_feed(session, animal.id)
            weight = _measured(events.latest(session, animal.id, EventType.WEIGHT), "grams", today)
            if weight is not None:
                weight["change"] = look.weight_change
            home = (
                home_care.of(session, animal.enclosure_id)
                if animal.enclosure_id is not None
                else home_care.HomeCare()
            )
            found.append(
                {
                    **_who(session, animal),
                    "last_meal": (
                        {**_feed_facts(session, meal), **_moment(meal.ts, today)} if meal else None
                    ),
                    # Only when something came after the last meal: refused, or
                    # still in the box.
                    "since_then": (
                        {**_feed_facts(session, last), **_moment(last.ts, today)}
                        if last is not None and (meal is None or last.id != meal.id)
                        else None
                    ),
                    "feed_in_days": look.due_in(today),
                    "weight": weight,
                    "length": _measured(
                        events.latest(session, animal.id, EventType.LENGTH), "mm", today
                    ),
                    "last_shed": _moment(look.last_shed, today) if look.last_shed else None,
                    "blue_since": _moment(look.opaque_since, today) if look.opaque_since else None,
                    "water": _moment(home.water.ts, today) if home.water else None,
                    "cleaned": _moment(home.cleaned.ts, today) if home.cleaned else None,
                }
            )
    return {"animals": found}


def _due(data: dict[str, Any], now: datetime) -> dict[str, Any]:
    today = local_day(now)
    with session_scope() as session:
        due, never = overview.feeding_due(session, today)
        waiting = events.pending_feeds(session)
        return {
            "due": [
                {
                    "name": _called(row.animal),
                    "species": local_text(row.species.name_i18n),
                    "place": row.enclosure.name if row.enclosure is not None else None,
                    "overdue_days": row.overdue_days(today),
                }
                for row in due
            ],
            "never_fed": [_called(row.animal) for row in never],
            "to_confirm": [
                _called(animal)
                for animal in (session.get(Animal, event.animal_id) for event in waiting)
                if animal is not None
            ],
        }


def _animals(data: dict[str, Any], now: datetime) -> dict[str, Any]:
    with session_scope() as session:
        return {"animals": [_who(session, animal) for animal in _kept(session)]}


ACTIONS: Final[dict[str, Callable[[dict[str, Any], datetime], dict[str, Any]]]] = {
    "log": _log,
    "confirm": _confirm,
    "cancel": _cancel,
    "undo": _undo,
    "status": _status,
    "due": _due,
    "animals": _animals,
}


def handle(data: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    """Answer one request. Never raises: whoever asked is waiting for an answer."""
    moment = now or datetime.now(UTC)
    answer: dict[str, Any] = {"request_id": str(data.get("request_id") or "")[:64]}
    set_language(notify.language())
    action = ACTIONS.get(str(data.get("action") or ""))
    try:
        if action is None:
            raise RequestError(E_ACTION, options=list(ACTIONS))
        answer.update(action(data, moment))
        answer["ok"] = True
    except RequestError as error:
        answer.update({"ok": False, "error": error.code, **error.details})
    except EventError as error:
        answer.update({"ok": False, "error": error.reason})
    except Exception:
        _LOGGER.exception("A request from Home Assistant could not be answered")
        answer.update({"ok": False, "error": E_BROKEN})
    return answer


__all__ = ["ACTIONS", "DRAFT_FOR", "KINDS", "RequestError", "desk", "find_animals", "handle"]
