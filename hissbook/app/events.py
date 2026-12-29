"""What is recorded about an animal, and what a payload of each kind must hold.

An event is the small, frequent thing: fed, refused, shed, weighed, measured,
a note. It is written from a phone standing in front of the rack, often with
one thumb, so the writing side has to be short and forgiving and the reading
side has to make sense a year later.

Every kind of event carries a different payload, and the payload is validated
by a model of its own rather than trusted because a form sent it. A weight of
zero grams, a weight of forty kilograms, a length with no measure named, a
supplement nobody gives — all are refused here, once, for every caller.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Final, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.enums import EventType, FoodGroup, LengthMeasure, PreyState, SupplementKind
from app.i18n import get_timezone
from app.models import (
    Animal,
    Enclosure,
    Event,
    MaintenanceItem,
    MaintenanceLog,
    StockMovement,
)

# A hatchling ball python weighs about 60 g and the heaviest reticulated
# python on record is well under 200 kg, but a keeper's scale reads grams and
# a slip of the thumb turns 600 into 6000. Twenty kilograms is above anything
# kept in a rack and low enough to catch the slip.
MIN_WEIGHT_G: Final[int] = 1
MAX_WEIGHT_G: Final[int] = 20_000
MIN_LENGTH_MM: Final[int] = 1
MAX_LENGTH_MM: Final[int] = 10_000
MAX_PREY_COUNT: Final[int] = 20
# A tub of small crickets for a clutch of hatchling geckos is counted in dozens,
# and a feed of them is still one feed. Two hundred is above a real tub and low
# enough to catch a thumb resting on the zero.
MAX_INSECT_COUNT: Final[int] = 200
MAX_TEXT: Final[int] = 200

# How long the quick log offers to take a record back. Long enough to notice
# the wrong button, short enough that the timeline is not rewritten later.
UNDO_WINDOW: Final[timedelta] = timedelta(minutes=10)

# Why a record was refused. The sentence a keeper reads is built in the
# template from the code, so it can be translated and so nothing long or
# unicode ends up in a redirect's query string.
REASON_PAYLOAD: Final[str] = "payload"
REASON_WEIGHT: Final[str] = "weight"
REASON_LENGTH: Final[str] = "length"
REASON_COUNT: Final[str] = "count"
REASON_UNDO_LATE: Final[str] = "undo_late"
REASON_SUBJECT: Final[str] = "subject"
REASON_DIET: Final[str] = "diet"
REASON_FEEDER: Final[str] = "feeder"
REASON_SOURCE: Final[str] = "source"
REASON_NOT_BACK: Final[str] = "not_back"
REASON_WHEN: Final[str] = "when"

# The most plants one bowl is written with. A salad of thirty things is a
# typing accident, and the names still have to fit the text of the feed.
MAX_PLANTS_IN_FEED: Final[int] = 12

# Payload fields a form sends as several values under one name.
LISTS: Final[frozenset[str]] = frozenset({"dusted", "retained", "plant_ids"})

# A weighing this far from the last one is a typed digit until the keeper says
# otherwise. Three times or a third catches the two mistakes a phone keyboard
# actually makes - a missing zero and an extra one - and no kept reptile does
# either to itself inside three months. Past that a growing juvenile genuinely
# can, so the question steps aside rather than crying wolf.
SUSPECT_FACTOR: Final[int] = 3
SUSPECT_WITHIN: Final[timedelta] = timedelta(days=90)


class Payload(BaseModel):
    """What every payload has in common: nothing beyond what is declared."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class FeedPayload(Payload):
    """A feeding, accepted or refused.

    Only whether it was taken is always there. The rest depends on what was
    fed, and `app.diet` settles that against the species before the payload
    gets here: a salad carries no count and no prey state, a cricket is counted
    and may have been dusted, a mouse is counted and was offered alive or not.
    What is checked here is only what holds for every food - that a count is a
    count and a supplement is one a keeper gives.
    """

    accepted: bool = True
    food_group: FoodGroup | None = None
    count: int | None = Field(default=None, ge=1, le=MAX_INSECT_COUNT)
    prey_state: PreyState | None = None
    dusted: list[SupplementKind] | None = Field(default=None, max_length=len(SupplementKind))
    # The plants of a salad, by their catalogue entry: polníček and Chinese
    # cabbage in one bowl are one feed, not two. Their names are written into
    # `prey` as well, so every screen and export that reads a feed reads them.
    plant_ids: list[int] | None = Field(default=None, max_length=MAX_PLANTS_IN_FEED)
    prey: str | None = Field(default=None, max_length=MAX_TEXT)
    # The size fed, and, once the stock is deducted, where it came from.
    feeder_item_id: int | None = None
    colony_id: int | None = None
    litter_id: int | None = None
    # Offered and left in the box: whether it was taken is not known until the
    # morning. Until then it is not a meal, and not a refusal either.
    pending: bool | None = None
    # Of a counted feed, how many were actually eaten - six crickets out of
    # ten. None means all of them, or none for a refusal.
    eaten: int | None = Field(default=None, ge=0, le=MAX_INSECT_COUNT)

    @field_validator("dusted")
    @classmethod
    def _each_once(cls, value: list[SupplementKind] | None) -> list[SupplementKind] | None:
        """Keep each supplement once, in the order it was ticked."""
        if not value:
            return None
        return list(dict.fromkeys(value))

    @field_validator("plant_ids")
    @classmethod
    def _each_plant_once(cls, value: list[int] | None) -> list[int] | None:
        """Keep each plant once, in the order it was ticked."""
        if not value:
            return None
        return list(dict.fromkeys(value))

    @model_validator(mode="after")
    def _outcome(self) -> FeedPayload:
        """Keep what was offered, what was eaten and whether it counts in step."""
        if self.pending:
            self.accepted = False
            self.eaten = None
            return self
        self.pending = None
        if self.eaten is None:
            return self
        if self.count is not None and self.eaten > self.count:
            raise ValueError("eaten")
        if self.count is not None and self.eaten == self.count:
            # All of it: a whole meal needs no figure of its own.
            self.eaten = None
            self.accepted = True
            return self
        self.accepted = self.eaten > 0
        if self.eaten == 0:
            self.eaten = None
        return self


class WeightPayload(Payload):
    """A weighing, in whole grams, which is what a keeper's scale reads."""

    grams: int = Field(ge=MIN_WEIGHT_G, le=MAX_WEIGHT_G)


class LengthPayload(Payload):
    """A measurement, in whole millimetres."""

    mm: int = Field(ge=MIN_LENGTH_MM, le=MAX_LENGTH_MM)
    measure: LengthMeasure = LengthMeasure.TOTAL


# Where a stuck shed is left behind. Each is a different worry: eye caps
# are the one that must not be left, a ring on the tail tip costs it.
ShedStage = Literal["opaque", "shed"]
RetainedPart = Literal["eyecaps", "tail", "patches"]
SHED_STAGES: Final[tuple[str, ...]] = ("opaque", "shed")
RETAINED_PARTS: Final[tuple[str, ...]] = ("eyecaps", "tail", "patches")


class ShedPayload(Payload):
    """A shed: the blue phase it starts with, or the skin coming off.

    A snake goes opaque about a week before it sheds and is best left alone
    and not fed in between, so the start is worth a record of its own. The
    shed itself is whole or not, and a shed that is not whole says where the
    skin stayed - which is what tells the keeper to look at the humidity.
    """

    stage: ShedStage = "shed"
    complete: bool = True
    retained: list[RetainedPart] | None = Field(default=None, max_length=len(RETAINED_PARTS))

    @field_validator("retained")
    @classmethod
    def _parts_once(cls, value: list[RetainedPart] | None) -> list[RetainedPart] | None:
        if not value:
            return None
        return list(dict.fromkeys(value))

    @model_validator(mode="after")
    def _consistent(self) -> ShedPayload:
        if self.stage == "opaque":
            # Nothing has come off yet, so there is nothing to judge.
            self.complete = True
            self.retained = None
        elif self.retained:
            self.complete = False
        return self


class DefecationPayload(Payload):
    """That the animal has passed a stool. Nothing else needs saying."""


class SupplementPayload(Payload):
    """A supplement given."""

    kind: SupplementKind = SupplementKind.CALCIUM


class HealthPayload(Payload):
    """Something wrong, and what was done about it."""

    symptom: str = Field(min_length=1, max_length=MAX_TEXT)
    treatment: str | None = Field(default=None, max_length=MAX_TEXT)


class UvbChangePayload(Payload):
    """A UVB tube replaced. Belongs to a place rather than an animal."""


class WaterPayload(Payload):
    """Fresh water in the bowl. Belongs to a place rather than an animal."""


class CleaningPayload(Payload):
    """A place cleaned: the mess picked out, or everything taken apart."""

    scope: Literal["spot", "full"] = "spot"


class NotePayload(Payload):
    """A note. The note itself is a column of the event."""


PAYLOADS: Final[dict[EventType, type[Payload]]] = {
    EventType.FEED: FeedPayload,
    EventType.WEIGHT: WeightPayload,
    EventType.LENGTH: LengthPayload,
    EventType.SHED: ShedPayload,
    EventType.DEFECATION: DefecationPayload,
    EventType.SUPPLEMENT: SupplementPayload,
    EventType.HEALTH: HealthPayload,
    EventType.UVB_CHANGE: UvbChangePayload,
    EventType.WATER: WaterPayload,
    EventType.CLEANING: CleaningPayload,
    EventType.NOTE: NotePayload,
}

# Two dragons share one bowl, so its water is written once, about the place.
HOME_EVENTS: Final[frozenset[EventType]] = frozenset({EventType.WATER, EventType.CLEANING})
# What a place can have recorded about it. An enclosure does not shed.
PLACE_EVENTS: Final[frozenset[EventType]] = (
    frozenset({EventType.UVB_CHANGE, EventType.HEALTH, EventType.NOTE}) | HOME_EVENTS
)
# What a thorough cleaning wrote into the upkeep, kept in its payload by
# `app.home_care` and never taken from a form.
UPKEEP_LOGS: Final[str] = "upkeep_logs"


class EventError(Exception):
    """A record that cannot be stored, carrying the reason it was refused."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _reason_for(kind: EventType, error: ValidationError) -> str:
    """Say which figure was wrong, so the screen can name it."""
    fields = {str(item["loc"][0]) for item in error.errors() if item["loc"]}
    if any("eaten" in str(item.get("msg", "")) for item in error.errors()):
        fields.add("eaten")
    if kind is EventType.WEIGHT and "grams" in fields:
        return REASON_WEIGHT
    if kind is EventType.LENGTH and "mm" in fields:
        return REASON_LENGTH
    if kind is EventType.FEED and fields & {"count", "eaten"}:
        return REASON_COUNT
    return REASON_PAYLOAD


def validate_payload(kind: EventType, values: dict[str, Any]) -> dict[str, Any]:
    """Return the payload as it will be stored, or raise EventError."""
    model = PAYLOADS[kind]
    given = {key: value for key, value in values.items() if value not in (None, "", [])}
    try:
        payload = model.model_validate(given)
    except ValidationError as error:
        raise EventError(_reason_for(kind, error)) from error
    return payload.model_dump(mode="json", exclude_none=True)


@dataclass(frozen=True)
class Doubt:
    """A weighing that does not sit with the one before it."""

    grams: int
    last_grams: int
    last_at: datetime
    days: int

    @property
    def heavier(self) -> bool:
        """Whether the new figure is the larger of the two."""
        return self.grams > self.last_grams


def doubtful_weight(
    session: Session, animal_id: int, grams: int, at: datetime | None = None
) -> Doubt | None:
    """Return why a weighing is worth questioning, or None if it is not.

    This does not refuse anything. A weight far from the last one is usually a
    digit and occasionally a real animal, and only the keeper standing in front
    of the scale can tell which.

    It cannot catch everything: 950 typed as 590 is a transposition no rule
    distinguishes from a fortnight off food. What it catches is the missing or
    extra zero, which is the mistake that actually happens.
    """
    moment = at or datetime.now(UTC)
    previous = latest(session, animal_id, EventType.WEIGHT)
    if previous is None:
        return None
    try:
        before = int(previous.payload.get("grams"))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if before <= 0:
        return None

    gap = moment - previous.ts
    if gap > SUSPECT_WITHIN or gap < timedelta(0):
        return None
    if before / SUSPECT_FACTOR < grams < before * SUSPECT_FACTOR:
        return None
    return Doubt(
        grams=grams,
        last_grams=before,
        last_at=previous.ts,
        days=max(gap.days, 0),
    )


def record(
    session: Session,
    kind: EventType,
    *,
    animal: Animal | None = None,
    enclosure: Enclosure | None = None,
    payload: dict[str, Any] | None = None,
    note: str | None = None,
    user: str | None = None,
    ts: datetime | None = None,
) -> Event:
    """Write one event, with its payload checked first."""
    if (animal is None) == (enclosure is None):
        raise EventError(REASON_SUBJECT)
    if animal is not None and kind in HOME_EVENTS:
        raise EventError(REASON_SUBJECT)
    event = Event(
        animal_id=animal.id if animal is not None else None,
        enclosure_id=enclosure.id if enclosure is not None else None,
        type=kind,
        ts=ts or datetime.now(UTC),
        payload=validate_payload(kind, payload or {}),
        note=(note or None),
        user=user or None,
    )
    session.add(event)
    session.flush()
    return event


# How far back a record may be written by hand. Older history comes in by the
# import; a typed year off by one is caught here instead of landing on a chart.
BACKDATE_LIMIT: Final[timedelta] = timedelta(days=5 * 366)
# A phone's clock a minute ahead of the server's is not the future.
CLOCK_SLACK: Final[timedelta] = timedelta(minutes=5)


def moment_of(raw: str | None, now: datetime | None = None) -> datetime | None:
    """Return when a back-dated record happened, in UTC, or None for now.

    The form sends the keeper's local wall time (``2026-11-28T19:30``, or a
    bare day, taken as noon). Raises EventError for anything unreadable, in the
    future, or further back than BACKDATE_LIMIT.
    """
    text = (raw or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as error:
        raise EventError(REASON_WHEN) from error
    if len(text) == len("2026-01-01"):
        parsed = parsed.replace(hour=12)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=get_timezone())
    moment = parsed.astimezone(UTC)
    current = now or datetime.now(UTC)
    if moment > current + CLOCK_SLACK or moment < current - BACKDATE_LIMIT:
        raise EventError(REASON_WHEN)
    # Within the slack it is simply now: a "back-dated" record a minute ahead
    # must not sort above one written after it.
    return min(moment, current)


def can_undo(event: Event, now: datetime | None = None) -> bool:
    """Whether the quick log may still take this record back."""
    moment = now or datetime.now(UTC)
    return moment - event.ts <= UNDO_WINDOW


def undo(session: Session, event: Event, now: datetime | None = None) -> None:
    """Take back a record made moments ago."""
    if not can_undo(event, now):
        raise EventError(REASON_UNDO_LATE)
    remove(session, event)


def _take_back_upkeep(session: Session, event: Event) -> None:
    """Forget what a thorough cleaning wrote into the upkeep of its place."""
    written = event.payload.get(UPKEEP_LOGS)
    if event.type is not EventType.CLEANING or not isinstance(written, list):
        return
    for log_id in written:
        entry = session.get(MaintenanceLog, log_id)
        if entry is None:
            continue
        item = session.get(MaintenanceItem, entry.item_id)
        session.delete(entry)
        session.flush()
        # The first cleaning ever also started the item's clock.
        if (
            item is not None
            and item.installed_on == entry.done_on
            and session.scalar(
                select(MaintenanceLog.id).where(MaintenanceLog.item_id == item.id).limit(1)
            )
            is None
        ):
            item.installed_on = None


def remove(session: Session, event: Event) -> None:
    """Take a record out of the timeline, and what it did to the feeder stock.

    A feed taken from a colony wrote a movement against it. A feed that did not
    happen did not take anything out of the box either, so the movement goes
    with the event - and would otherwise stop the event being deleted at all,
    since it points at it.
    """
    for movement in session.scalars(
        select(StockMovement).where(StockMovement.event_id == event.id)
    ):
        session.delete(movement)
    _take_back_upkeep(session, event)
    session.flush()
    session.delete(event)
    session.flush()


def timeline(animal_id: int, kinds: set[EventType] | None = None) -> Select[tuple[Event]]:
    """Return the query for one animal's events, newest first."""
    statement = select(Event).where(Event.animal_id == animal_id)
    if kinds:
        statement = statement.where(Event.type.in_(kinds))
    return statement.order_by(Event.ts.desc(), Event.id.desc())


def latest(session: Session, animal_id: int, kind: EventType) -> Event | None:
    """Return the most recent event of one kind, if there is one."""
    return session.scalar(
        select(Event)
        .where(Event.animal_id == animal_id, Event.type == kind)
        .order_by(Event.ts.desc(), Event.id.desc())
        .limit(1)
    )


def latest_shed(session: Session, animal_id: int) -> tuple[Event | None, Event | None]:
    """Return the last shed that came off, and a blue phase begun since it.

    The second is None unless the animal went opaque after its last shed and
    has not shed since: that is an animal in the blue phase now.
    """
    came_off: Event | None = None
    opaque: Event | None = None
    for event in session.scalars(timeline(animal_id, {EventType.SHED})):
        if event.payload.get("stage", "shed") == "opaque":
            if came_off is None and opaque is None:
                opaque = event
            continue
        came_off = event
        break
    return came_off, opaque


@dataclass(frozen=True)
class Weighing:
    """One point of the weight history."""

    at: datetime
    grams: int


def weight_series(session: Session, animal_id: int) -> list[Weighing]:
    """Return every weighing of one animal, oldest first.

    A payload that somehow holds no usable weight is skipped rather than
    failing the chart: a broken record should not take the page down with it.
    """
    events = session.scalars(
        select(Event)
        .where(Event.animal_id == animal_id, Event.type == EventType.WEIGHT)
        .order_by(Event.ts, Event.id)
    )
    series: list[Weighing] = []
    for event in events:
        grams = event.payload.get("grams")
        try:
            series.append(Weighing(at=event.ts, grams=int(grams)))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            continue
    return series


def is_pending(event: Event) -> bool:
    """Whether this is a feed offered and not yet confirmed."""
    return event.type is EventType.FEED and bool(event.payload.get("pending"))


def pending_feeds(session: Session, animal_id: int | None = None) -> list[Event]:
    """Return the feeds still waiting to be confirmed, oldest first.

    Only those of animals still on the list: a feed offered to an animal
    removed since has nobody left to confirm it for.
    """
    statement = (
        select(Event)
        .join(Animal, Animal.id == Event.animal_id)
        .where(Event.type == EventType.FEED, Animal.deleted_at.is_(None))
        .order_by(Event.ts, Event.id)
    )
    if animal_id is not None:
        statement = statement.where(Event.animal_id == animal_id)
    return [event for event in session.scalars(statement) if event.payload.get("pending")]


def last_fed(session: Session, animal_id: int) -> Event | None:
    """Return the last feeding the animal actually took."""
    events = session.scalars(
        select(Event)
        .where(Event.animal_id == animal_id, Event.type == EventType.FEED)
        .order_by(Event.ts.desc(), Event.id.desc())
    )
    for event in events:
        if event.payload.get("accepted", True):
            return event
    return None
