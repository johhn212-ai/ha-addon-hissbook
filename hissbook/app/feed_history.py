"""What an animal ate, day by day, and what it weighed and measured over time.

*A day can have more than one feed.* A bearded dragon gets its greens in the
morning and its crickets in the evening. Both are feeds of their own, each with
its own time, and the day is made of both: the page says what was given in the
morning and what in the evening, not only the last thing that went in.

*The part of the day comes from the clock.* No field is added for it. A feed
written at eight is a morning feed, one at seven in the evening an evening feed,
in the configured time zone. A feed back-dated to a bare day is taken at noon by
the quick log and lands in the afternoon - its time is shown next to it, so the
keeper sees why.

*History is read, never stored.* Every figure here is worked out from the
events, so a feed removed from the timeline disappears from the totals too.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import EventType, FeedPhase, LengthMeasure
from app.events import Weighing
from app.i18n import get_timezone, local_day
from app.models import Event

# Hours of local time at which a part of the day begins. Anything before the
# morning begins - a feed written at one in the night - still belongs to the
# evening before it, as far as the keeper is concerned.
MORNING_FROM: Final[int] = 4
AFTERNOON_FROM: Final[int] = 12
EVENING_FROM: Final[int] = 17

# How far back the history goes when nothing else is asked for, in days.
HISTORY_PERIODS: Final[tuple[str, ...]] = ("30", "90", "365", "all")
DEFAULT_PERIOD: Final[str] = "90"

# How many feeds the form looks back over for one given at the same part of
# the day. Thirty covers a month of twice-daily feeding.
PRESET_LOOKBACK: Final[int] = 30


def phase_of(moment: datetime) -> FeedPhase:
    """Return the part of the day an instant falls in, in local time."""
    hour = moment.astimezone(get_timezone()).hour
    if MORNING_FROM <= hour < AFTERNOON_FROM:
        return FeedPhase.MORNING
    if AFTERNOON_FROM <= hour < EVENING_FROM:
        return FeedPhase.AFTERNOON
    return FeedPhase.EVENING


def is_meal(event: Event) -> bool:
    """Whether a feed was eaten: not refused, not still waiting in the box."""
    return bool(event.payload.get("accepted", True)) and not event.payload.get("pending")


def is_refusal(event: Event) -> bool:
    """Whether a feed was settled as refused."""
    return not event.payload.get("pending") and not event.payload.get("accepted", True)


def _feeds(session: Session, animal_id: int, since: datetime | None = None) -> list[Event]:
    statement = select(Event).where(Event.animal_id == animal_id, Event.type == EventType.FEED)
    if since is not None:
        statement = statement.where(Event.ts >= since)
    return list(session.scalars(statement.order_by(Event.ts, Event.id)))


@dataclass(frozen=True)
class PhaseFeeds:
    """The feeds of one part of one day, in the order they were given."""

    phase: FeedPhase
    entries: list[Event]


@dataclass(frozen=True)
class FeedDay:
    """Everything given to one animal on one local day."""

    day: date
    phases: list[PhaseFeeds]

    @property
    def entries(self) -> list[Event]:
        """Every feed of the day, earliest first."""
        return [entry for phase in self.phases for entry in phase.entries]

    @property
    def eaten(self) -> bool:
        """Whether anything that day was eaten."""
        return any(is_meal(entry) for entry in self.entries)

    @property
    def several(self) -> bool:
        """Whether the day was fed in more than one part."""
        return len(self.phases) > 1


def _day_of(day: date, entries: list[Event]) -> FeedDay:
    grouped: dict[FeedPhase, list[Event]] = {}
    for entry in sorted(entries, key=lambda event: (event.ts, event.id)):
        grouped.setdefault(phase_of(entry.ts), []).append(entry)
    return FeedDay(
        day=day,
        phases=[PhaseFeeds(phase, grouped[phase]) for phase in FeedPhase if phase in grouped],
    )


def feed_days(session: Session, animal_id: int, since: datetime | None = None) -> list[FeedDay]:
    """Return the animal's feeds grouped by local day and part of it, newest day first."""
    by_day: dict[date, list[Event]] = {}
    for entry in _feeds(session, animal_id, since):
        by_day.setdefault(local_day(entry.ts), []).append(entry)
    return [_day_of(day, by_day[day]) for day in sorted(by_day, reverse=True)]


def last_feed_day(session: Session, animal_id: int, looked_at: int = 60) -> FeedDay | None:
    """Return the day of the last meal with everything given on it.

    The day is the one the last-fed tile counts from: the newest feed eaten.
    A refusal or a feed still in the box that same day is shown with it, so
    the morning salad left untouched sits next to the evening crickets.
    """
    recent = list(
        session.scalars(
            select(Event)
            .where(Event.animal_id == animal_id, Event.type == EventType.FEED)
            .order_by(Event.ts.desc(), Event.id.desc())
            .limit(looked_at)
        )
    )
    meal = next((entry for entry in recent if is_meal(entry)), None)
    if meal is None:
        return None
    day = local_day(meal.ts)
    return _day_of(day, [entry for entry in recent if local_day(entry.ts) == day])


def same_phase_feed(session: Session, animal_id: int, now: datetime | None = None) -> Event | None:
    """Return the newest feed given at the part of the day it is now.

    In the morning the form starts at the last morning feed - the greens -
    and in the evening at the last evening feed. With no feed at this part of
    the day yet, the newest feed of any part, as before.
    """
    phase = phase_of(now or datetime.now(UTC))
    recent = list(
        session.scalars(
            select(Event)
            .where(Event.animal_id == animal_id, Event.type == EventType.FEED)
            .order_by(Event.ts.desc(), Event.id.desc())
            .limit(PRESET_LOOKBACK)
        )
    )
    if not recent:
        return None
    return next((entry for entry in recent if phase_of(entry.ts) is phase), recent[0])


def food_key(payload: dict[str, object]) -> str:
    """What a feed is counted under: its size, its group, or what was typed."""
    item = payload.get("feeder_item_id")
    if item not in (None, ""):
        return f"item:{item}"
    group = payload.get("food_group")
    if group:
        return f"group:{group}"
    prey = str(payload.get("prey") or "").strip()
    return f"prey:{prey}" if prey else "prey:"


@dataclass
class FoodTotal:
    """One food over the period: how often it was given and how it went."""

    key: str
    sample: Event
    feeds: int = 0
    eaten_feeds: int = 0
    refused: int = 0
    pending: int = 0
    # Pieces, for counted food only: offered, and of them eaten.
    pieces_offered: int = 0
    pieces_eaten: int = 0
    counted: bool = False
    last: datetime | None = None


@dataclass(frozen=True)
class FeedSummary:
    """The feeds of a period in figures."""

    foods: list[FoodTotal] = field(default_factory=list)
    feeds: int = 0
    refused: int = 0
    days_fed: int = 0
    days_several: int = 0
    # Average whole days between one day with a meal and the next.
    mean_gap_days: float | None = None

    @property
    def taken_share(self) -> int | None:
        """Per cent of settled feeds that were eaten."""
        settled = sum(food.eaten_feeds + food.refused for food in self.foods)
        if not settled:
            return None
        return round(sum(food.eaten_feeds for food in self.foods) / settled * 100)


def _pieces(payload: dict[str, object]) -> tuple[int, int]:
    raw = payload.get("count")
    if raw in (None, ""):
        return 0, 0
    try:
        offered = int(str(raw))
    except ValueError:
        return 0, 0
    if payload.get("pending"):
        return offered, 0
    if not payload.get("accepted", True):
        return offered, 0
    eaten = payload.get("eaten")
    if eaten in (None, ""):
        return offered, offered
    try:
        return offered, min(offered, int(str(eaten)))
    except ValueError:
        return offered, offered


def summary(days: list[FeedDay]) -> FeedSummary:
    """Return the totals of the given days, the food given most often first."""
    foods: dict[str, FoodTotal] = {}
    feeds = refused = 0
    for day in days:
        for entry in day.entries:
            payload = dict(entry.payload)
            key = food_key(payload)
            total = foods.get(key)
            if total is None:
                total = foods[key] = FoodTotal(key=key, sample=entry)
            total.feeds += 1
            feeds += 1
            if payload.get("pending"):
                total.pending += 1
            elif is_meal(entry):
                total.eaten_feeds += 1
            else:
                total.refused += 1
                refused += 1
            offered, eaten = _pieces(payload)
            if offered:
                total.counted = True
                total.pieces_offered += offered
                total.pieces_eaten += eaten
            if total.last is None or entry.ts > total.last:
                total.last = entry.ts
                total.sample = entry
    fed = sorted({day.day for day in days if day.eaten})
    gaps = [(later - earlier).days for earlier, later in pairwise(fed)]
    return FeedSummary(
        foods=sorted(foods.values(), key=lambda food: (-food.feeds, food.key)),
        feeds=feeds,
        refused=refused,
        days_fed=len(fed),
        days_several=sum(1 for day in days if day.several),
        mean_gap_days=round(sum(gaps) / len(gaps), 1) if gaps else None,
    )


def since_for(period: str, now: datetime | None = None) -> datetime | None:
    """Return where a period of the history starts, None for all of it."""
    if period not in HISTORY_PERIODS or period == "all":
        return None
    return (now or datetime.now(UTC)) - timedelta(days=int(period))


@dataclass(frozen=True)
class Measured:
    """One length measurement."""

    at: datetime
    mm: int
    measure: str
    note: str | None


def length_series(session: Session, animal_id: int) -> dict[str, list[Measured]]:
    """Return every length measured, oldest first, by what was measured.

    Total length and snout to vent are never mixed on one line: a dragon that
    lost its tail tip would seem to have shrunk.
    """
    found: dict[str, list[Measured]] = {}
    for entry in session.scalars(
        select(Event)
        .where(Event.animal_id == animal_id, Event.type == EventType.LENGTH)
        .order_by(Event.ts, Event.id)
    ):
        raw = entry.payload.get("mm")
        try:
            mm = int(str(raw))
        except (TypeError, ValueError):
            continue
        measure = str(entry.payload.get("measure") or LengthMeasure.TOTAL.value)
        found.setdefault(measure, []).append(
            Measured(at=entry.ts, mm=mm, measure=measure, note=entry.note)
        )
    order = [measure.value for measure in LengthMeasure]
    return {
        measure: found[measure]
        for measure in sorted(found, key=lambda m: order.index(m) if m in order else len(order))
    }


def as_points(series: list[Measured]) -> list[Weighing]:
    """The lengths in the shape the line chart draws."""
    return [Weighing(at=item.at, grams=item.mm) for item in series]


@dataclass(frozen=True)
class Step:
    """One weighing or measurement with the change since the one before it."""

    at: datetime
    value: int
    change: int | None
    days: int | None


def steps(points: list[Weighing]) -> list[Step]:
    """Return the points newest first, each with the change since the previous one."""
    found: list[Step] = []
    before: Weighing | None = None
    for point in sorted(points, key=lambda item: item.at):
        found.append(
            Step(
                at=point.at,
                value=point.grams,
                change=point.grams - before.grams if before is not None else None,
                days=(local_day(point.at) - local_day(before.at)).days
                if before is not None
                else None,
            )
        )
        before = point
    return list(reversed(found))


def sheds(session: Session, animal_id: int) -> list[Event]:
    """Return every shed and blue phase recorded, newest first."""
    return list(
        session.scalars(
            select(Event)
            .where(Event.animal_id == animal_id, Event.type == EventType.SHED)
            .order_by(Event.ts.desc(), Event.id.desc())
        )
    )


__all__ = [
    "DEFAULT_PERIOD",
    "HISTORY_PERIODS",
    "FeedDay",
    "FeedPhase",
    "FeedSummary",
    "FoodTotal",
    "Measured",
    "PhaseFeeds",
    "Step",
    "as_points",
    "feed_days",
    "food_key",
    "is_meal",
    "last_feed_day",
    "length_series",
    "phase_of",
    "same_phase_feed",
    "sheds",
    "since_for",
    "steps",
    "summary",
]
