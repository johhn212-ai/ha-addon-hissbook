"""Reminders: what needs doing, in the panel and on the keeper's phone.

Four decisions shape the module.

*Most reminders are worked out, not stored.* An animal is due to be fed because
of when it last ate and how often its species eats. A stored "feed" reminder
would be a second copy of that fact, and the next feed would have to remember
to move it. So feeding, weighing, upkeep, hatching, feeder stock and old
crickets are worked out each time from the records, as the overview does.

*A reminder the keeper writes is stored* - the vet on Thursday, a tube to order
- in `reminder`, once or every so many days, about an animal or about nothing
in particular.

*A notification goes once.* Everything worth a notification has a key: the
animal and the day it fell due, the clutch and the day its window opens, the
part and its due date, the reminder and its due time. A key that has gone out
is written down and never goes out again. Low stock and old crickets are a
state rather than a date, so their key is forgotten once the state is over, and
a size that runs low again after it was topped up is news again.

*Nothing worked out is sent at night.* It waits for the morning time set in
the options and goes as one message. A reminder the keeper set for a time goes
at that time.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from typing import Final

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app import (
    colony_care,
    feeders,
    health,
    notify,
    overview,
    plan,
    quarantine,
    upkeep,
    wishlist_flow,
)
from app.breeding import countdown, incubating
from app.digits import is_whole
from app.enums import EventType, FeederKind, ReminderKind
from app.events import pending_feeds
from app.i18n import (
    N_,
    format_date,
    format_datetime,
    get_timezone,
    gettext,
    local_text,
    ngettext,
)
from app.labels import colony_chore_label, maintenance_kind_label
from app.models import Animal, Colony, Event, FeederSpecies, Reminder, SentNotice
from app.settings import get_settings

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

# How long a sent key is kept. A feed that fell due three months ago will not be
# worked out again, so its key has nothing left to guard.
KEEP_SENT_DAYS: Final[int] = 90
# A notification is read on a lock screen; past this it says how many more.
MAX_LINES: Final[int] = 12
# How far ahead the reminders screen shows what the keeper wrote.
AHEAD_DAYS: Final[int] = 14

MAX_TEXT: Final[int] = 200
MAX_REPEAT_DAYS: Final[int] = 365
EARLIEST: Final[date] = date(2000, 1, 1)
LATEST_YEARS: Final[int] = 10

ERROR_TEXT: Final[str] = N_("Say what the reminder is about, in at most 200 characters.")
ERROR_DAY: Final[str] = N_("Pick the day it is due.")
ERROR_TIME: Final[str] = N_("A time is written as hours and minutes, like 08:30.")
ERROR_REPEAT: Final[str] = N_("Repeat every 1 to 365 days, or leave it empty.")
ERROR_ANIMAL: Final[str] = N_("Pick an animal from the list, or none.")


class Topic(StrEnum):
    """What a notice is about, which decides where it is shown and when it goes."""

    FEED = "feed"
    WEIGH = "weigh"
    UPKEEP = "upkeep"
    HATCH = "hatch"
    STOCK = "stock"
    PLAN = "plan"
    WISH = "wish"
    CRICKETS = "crickets"
    COLONY = "colony"
    CARE = "care"
    OWN = "own"


# Shown in this order, the one that goes at its own time first.
TOPICS: Final[tuple[Topic, ...]] = tuple(Topic)
ORDER: Final[dict[Topic, int]] = {
    Topic.OWN: 0,
    Topic.FEED: 1,
    Topic.CARE: 1,
    Topic.HATCH: 2,
    Topic.STOCK: 3,
    Topic.PLAN: 4,
    Topic.WISH: 4,
    Topic.CRICKETS: 5,
    Topic.COLONY: 5,
    Topic.UPKEEP: 6,
    Topic.WEIGH: 7,
}
# Keys under these stand only while the state they describe does.
WHILE_TRUE: Final[frozenset[Topic]] = frozenset({Topic.STOCK, Topic.CRICKETS})


@dataclass(frozen=True)
class Notice:
    """One thing worth telling the keeper, with the key it is sent under once."""

    key: str
    topic: Topic
    line: str
    route: str
    params: dict[str, int] = field(default_factory=dict)
    # Worked-out notices wait for the morning; the keeper's own go on time.
    held: bool = True
    reminder_id: int | None = None


@dataclass(frozen=True)
class Dispatch:
    """What one round of sending did."""

    sent: int
    reason: str | None = None


@dataclass(frozen=True)
class ReminderForm:
    """A reminder as typed, with what is wrong with it."""

    text: str = ""
    day: str = ""
    at: str = ""
    repeat_days: str = ""
    animal_id: str = ""
    errors: dict[str, str] = field(default_factory=dict)

    @property
    def valid(self) -> bool:
        """Whether it can be stored as it is."""
        return not self.errors


def _named(animal: Animal) -> str:
    return f"{animal.uid} {animal.name}" if animal.name else animal.uid


def _when(day: date, today: date) -> str:
    if day >= today:
        return gettext("due today")
    return gettext("overdue since %(day)s") % {"day": format_date(day, "short")}


def _feeding(session: Session, today: date) -> list[Notice]:
    due, _never = overview.feeding_due(session, today)
    return [
        Notice(
            key=f"feed:{entry.animal.id}:{entry.due_on.isoformat()}",
            topic=Topic.FEED,
            line=gettext("Feed %(animal)s (%(when)s)")
            % {"animal": _named(entry.animal), "when": _when(entry.due_on, today)},
            route="animals_detail",
            params={"animal_id": entry.animal.id},
        )
        for entry in due
        if entry.due_on is not None
    ]


def _weighing(session: Session, today: date) -> list[Notice]:
    every = get_settings().weigh_every_days
    if every <= 0:
        return []
    last: dict[int | None, datetime] = dict(
        session.execute(
            select(Event.animal_id, func.max(Event.ts))
            .where(Event.type == EventType.WEIGHT, Event.animal_id.is_not(None))
            .group_by(Event.animal_id)
        ).all()
    )
    found: list[Notice] = []
    for animal in session.scalars(
        select(Animal).where(Animal.deleted_at.is_(None)).order_by(Animal.uid)
    ):
        if animal.status in overview.NOT_FED:
            continue
        weighed = last.get(animal.id)
        # An animal nobody has weighed yet is counted from the day it was
        # written down, so a new arrival is not due on its first day.
        since = weighed if weighed is not None else animal.created_at
        due = since.astimezone(get_timezone()).date() + timedelta(days=every)
        if due > today:
            continue
        found.append(
            Notice(
                key=f"weigh:{animal.id}:{due.isoformat()}",
                topic=Topic.WEIGH,
                line=gettext("Weigh %(animal)s (%(when)s)")
                % {"animal": _named(animal), "when": _when(due, today)},
                route="animals_detail",
                params={"animal_id": animal.id},
            )
        )
    return found


def _upkeep(session: Session, today: date) -> list[Notice]:
    found: list[Notice] = []
    for entry in upkeep.due_now(session, today):
        if entry.due_on is None or entry.days_left is None or entry.days_left > 0:
            continue
        name = entry.item.label or maintenance_kind_label(entry.item.kind)
        if entry.where:
            name = f"{name} ({entry.where})"
        found.append(
            Notice(
                key=f"upkeep:{entry.item.id}:{entry.due_on.isoformat()}",
                topic=Topic.UPKEEP,
                line=gettext("See to %(part)s (%(when)s)")
                % {"part": name, "when": _when(entry.due_on, today)},
                route="upkeep_list",
            )
        )
    return found


# How long before the first possible hatch day a clutch is mentioned: a week
# ahead to get the hatchling tubs ready, two days ahead to watch.
HATCH_WARNINGS: Final[tuple[int, ...]] = (7, 2)


def _hatching(session: Session, today: date) -> list[Notice]:
    found: list[Notice] = []
    for clutch in incubating(session):
        left = countdown(clutch, today)
        if clutch.hatch_from is None or left.days_to_first is None:
            continue
        ahead = next((days for days in sorted(HATCH_WARNINGS) if left.days_to_first <= days), None)
        if ahead is None:
            continue
        female = session.get(Animal, clutch.female_id)
        found.append(
            Notice(
                key=f"hatch:{clutch.id}:{clutch.hatch_from.isoformat()}:{ahead}",
                topic=Topic.HATCH,
                line=gettext("The clutch of %(female)s may hatch from %(day)s")
                % {
                    "female": _named(female) if female is not None else "—",
                    "day": format_date(clutch.hatch_from, "short"),
                },
                route="breeding_clutch_detail",
                params={"clutch_id": clutch.id},
            )
        )
    return found


def _care(session: Session, today: date) -> list[Notice]:
    """Quarantines whose planned end has come, and prey still left in a box."""
    found: list[Notice] = []
    for animal, stretch in quarantine.due_to_end(session, today):
        planned = stretch.planned_end
        if planned is None:
            continue
        found.append(
            Notice(
                key=f"quarantine:{stretch.row.id}:{planned.isoformat()}",
                topic=Topic.CARE,
                line=gettext("Quarantine of %(animal)s is up (%(when)s)")
                % {"animal": _named(animal), "when": _when(planned, today)},
                route="animals_detail",
                params={"animal_id": animal.id},
            )
        )
    for dose in health.doses_due(session, today):
        medicine = dose.course.row
        what = medicine.name if not medicine.dose else f"{medicine.name} {medicine.dose}"
        found.append(
            Notice(
                key=f"dose:{medicine.id}:{dose.due_on.isoformat()}",
                topic=Topic.CARE,
                line=gettext("Give %(medicine)s to %(animal)s (%(when)s)")
                % {
                    "medicine": what,
                    "animal": _named(dose.animal),
                    "when": _when(dose.due_on, today),
                },
                route="animals_detail",
                params={"animal_id": dose.animal.id},
            )
        )
    for event in pending_feeds(session):
        animal = session.get(Animal, event.animal_id) if event.animal_id else None
        if animal is None:
            continue
        found.append(
            Notice(
                key=f"pending:{event.id}",
                topic=Topic.CARE,
                line=gettext("Confirm the feed of %(animal)s") % {"animal": _named(animal)},
                route="animals_detail",
                params={"animal_id": animal.id},
            )
        )
    return found


def _stock(session: Session, today: date) -> list[Notice]:
    _blocks, short = overview.feeder_stock(session, today)
    found: list[Notice] = []
    for entry in short:
        size = f"{local_text(entry.species.name_i18n)} {local_text(entry.size.item.name_i18n)}"
        if entry.size.negative:
            line = gettext("%(size)s counts to %(count)s; count the box") % {
                "size": size,
                "count": entry.size.quantity,
            }
        else:
            line = gettext(
                "%(size)s is running low: %(count)s left, the threshold is %(least)s"
            ) % {
                "size": size,
                "count": entry.size.quantity,
                "least": entry.size.item.min_stock,
            }
        found.append(
            Notice(
                key=f"stock:{entry.size.item.id}",
                topic=Topic.STOCK,
                line=line,
                route="feeders_stock",
            )
        )
    return found


def _plan(session: Session, today: date) -> list[Notice]:
    """Sizes the litters will not cover in the next fortnight.

    The key carries the day the size runs out, so the same forecast goes once,
    and a forecast that moves - a litter lost, an animal added - is news again.
    """
    found: list[Notice] = []
    for size in plan.build(session, today).shortfalls:
        if size.short_on is None:
            continue
        found.append(
            Notice(
                key=f"plan:{size.item.id}:{size.short_on.isoformat()}",
                topic=Topic.PLAN,
                line=ngettext(
                    "%(size)s runs out on %(day)s, %(num)s feed short in two weeks",
                    "%(size)s runs out on %(day)s, %(num)s feeds short in two weeks",
                    size.missing,
                )
                % {
                    "size": (
                        f"{local_text(size.feeder.name_i18n)} {local_text(size.item.name_i18n)}"
                    ),
                    "day": format_date(size.short_on, "short"),
                    "num": size.missing,
                },
                route="feeders_plan",
            )
        )
    return found


def _wishes(session: Session, today: date) -> list[Notice]:
    """Plans whose decision is due within a few days, or overdue.

    The key carries the day, so moving the day makes it news again.
    """
    return [
        Notice(
            key=f"wish:{item.id}:{item.decide_by.isoformat()}",
            topic=Topic.WISH,
            line=gettext("Decide on %(title)s (%(when)s)")
            % {"title": item.title, "when": _when(item.decide_by, today)},
            route="wishlist_item",
            params={"item_id": item.id},
        )
        for item in wishlist_flow.decisions_due(session, today)
        if item.decide_by is not None
    ]


def _crickets(session: Session, today: date) -> list[Notice]:
    kept = set(session.scalars(select(Colony.species_id).where(Colony.active.is_(True))))
    found: list[Notice] = []
    for species in session.scalars(
        select(FeederSpecies).where(FeederSpecies.kind == FeederKind.CRICKET)
    ):
        if species.id not in kept:
            continue
        batch = feeders.oldest_live_batch(session, species.id, today=today)
        if batch is None or not batch.stale:
            continue
        found.append(
            Notice(
                key=f"crickets:{batch.movement.id}",
                topic=Topic.CRICKETS,
                line=ngettext(
                    "The oldest batch of %(name)s is %(num)s day old",
                    "The oldest batch of %(name)s is %(num)s days old",
                    batch.age_days,
                )
                % {"name": local_text(species.name_i18n), "num": batch.age_days},
                route="feeders_stock",
            )
        )
    return found


def _colonies(session: Session, today: date) -> list[Notice]:
    """The feeder colonies' chores that fall due today or were due before."""
    found: list[Notice] = []
    for colony, state in colony_care.due(session, today):
        chore = state.chore
        what = chore.label or colony_chore_label(chore.kind)
        if state.late:
            line = ngettext(
                "%(colony)s: %(what)s, %(num)s day late",
                "%(colony)s: %(what)s, %(num)s days late",
                state.late,
            ) % {"colony": colony.name, "what": what, "num": state.late}
        else:
            line = gettext("%(colony)s: %(what)s today") % {"colony": colony.name, "what": what}
        found.append(
            Notice(
                key=f"colony:{chore.id}:{state.due_on.isoformat() if state.due_on else ''}",
                topic=Topic.COLONY,
                line=line,
                route="feeders_colony",
                params={"colony_id": colony.id},
            )
        )
    return found


def _own(session: Session, now: datetime) -> list[Notice]:
    found: list[Notice] = []
    for reminder in session.scalars(
        select(Reminder)
        .where(Reminder.done_at.is_(None), Reminder.due_at <= now)
        .order_by(Reminder.due_at)
    ):
        animal = session.get(Animal, reminder.animal_id) if reminder.animal_id else None
        text = reminder.note or ""
        line = f"{text} ({_named(animal)})" if animal is not None else text
        found.append(
            Notice(
                key=f"own:{reminder.id}:{reminder.due_at.isoformat()}",
                topic=Topic.OWN,
                line=line,
                route="animals_detail" if animal is not None else "reminders_list",
                params={"animal_id": animal.id} if animal is not None else {},
                held=False,
                reminder_id=reminder.id,
            )
        )
    return found


def gather(session: Session, now: datetime | None = None) -> list[Notice]:
    """Return everything worth telling the keeper right now, most pressing first."""
    moment = now or datetime.now(UTC)
    today = moment.astimezone(get_timezone()).date()
    found = [
        *_own(session, moment),
        *_feeding(session, today),
        *_care(session, today),
        *_hatching(session, today),
        *_stock(session, today),
        *_plan(session, today),
        *_wishes(session, today),
        *_crickets(session, today),
        *_colonies(session, today),
        *_upkeep(session, today),
        *_weighing(session, today),
    ]
    return sorted(found, key=lambda notice: ORDER[notice.topic])


def grouped(notices: list[Notice]) -> list[tuple[Topic, list[Notice]]]:
    """Return the notices under their topics, in the order they are shown."""
    groups: dict[Topic, list[Notice]] = {}
    for notice in notices:
        groups.setdefault(notice.topic, []).append(notice)
    return sorted(groups.items(), key=lambda pair: ORDER[pair[0]])


def own_due(session: Session, now: datetime | None = None) -> list[Reminder]:
    """Return the keeper's own reminders that are due or overdue, oldest first."""
    moment = now or datetime.now(UTC)
    return list(
        session.scalars(
            select(Reminder)
            .where(Reminder.done_at.is_(None), Reminder.due_at <= moment)
            .order_by(Reminder.due_at)
        )
    )


def upcoming(session: Session, now: datetime | None = None) -> list[Reminder]:
    """Return the keeper's own reminders not yet done, soonest first."""
    moment = now or datetime.now(UTC)
    return list(
        session.scalars(
            select(Reminder)
            .where(
                Reminder.done_at.is_(None),
                Reminder.due_at <= moment + timedelta(days=AHEAD_DAYS),
            )
            .order_by(Reminder.due_at)
        )
    )


def later(session: Session, now: datetime | None = None) -> list[Reminder]:
    """Return the keeper's own reminders further off than the screen's fortnight."""
    moment = now or datetime.now(UTC)
    return list(
        session.scalars(
            select(Reminder)
            .where(
                Reminder.done_at.is_(None),
                Reminder.due_at > moment + timedelta(days=AHEAD_DAYS),
            )
            .order_by(Reminder.due_at)
        )
    )


def morning(now: datetime) -> bool:
    """Whether it is late enough in the keeper's day for worked-out notices."""
    hours, minutes = (int(part) for part in get_settings().notify_time.split(":"))
    return now.astimezone(get_timezone()).time() >= time(hour=hours, minute=minutes)


def _forget(session: Session, notices: list[Notice], now: datetime) -> None:
    """Drop the keys that no longer guard anything.

    A state that is over - a size topped up, a batch of crickets used up - lets
    its key go, so the next time it happens is news. Every other key is kept
    until it is too old to be worked out again.
    """
    live = {notice.key for notice in notices}
    for topic in WHILE_TRUE:
        prefix = f"{topic.value}:"
        stale = [
            key
            for key in session.scalars(
                select(SentNotice.key).where(SentNotice.key.startswith(prefix))
            )
            if key not in live
        ]
        if stale:
            session.execute(delete(SentNotice).where(SentNotice.key.in_(stale)))
    session.execute(
        delete(SentNotice).where(SentNotice.sent_at < now - timedelta(days=KEEP_SENT_DAYS))
    )


def compose(notices: list[Notice]) -> tuple[str, str]:
    """Return the title and the message for a round of notices."""
    shown = notices[:MAX_LINES]
    lines = [f"• {notice.line}" for notice in shown]
    rest = len(notices) - len(shown)
    if rest > 0:
        lines.append(
            ngettext("…and %(num)s more in the panel", "…and %(num)s more in the panel", rest)
            % {"num": rest}
        )
    return gettext("HerpKeeper reminders"), "\n".join(lines)


def dispatch(
    session: Session,
    now: datetime | None = None,
    *,
    sender: Callable[[str, str], notify.Sent] | None = None,
) -> Dispatch:
    """Send what has not been sent yet, as one notification.

    Nothing is recorded unless Home Assistant took the notification, so a
    round that failed is tried again on the next one.
    """
    if not notify.configured():
        return Dispatch(sent=0, reason=notify.REASON_OFF)
    moment = now or datetime.now(UTC)
    notices = gather(session, moment)
    _forget(session, notices, moment)
    sent_before = set(session.scalars(select(SentNotice.key)))
    awake = morning(moment)
    pending = [
        notice for notice in notices if notice.key not in sent_before and (awake or not notice.held)
    ]
    if not pending:
        return Dispatch(sent=0)

    title, message = compose(pending)
    result = (sender or _send)(title, message)
    if not result.ok:
        return Dispatch(sent=0, reason=result.reason)
    for notice in pending:
        session.add(SentNotice(key=notice.key, sent_at=moment))
        if notice.reminder_id is not None:
            reminder = session.get(Reminder, notice.reminder_id)
            if reminder is not None:
                reminder.notified_at = moment
    session.flush()
    _LOGGER.info("Sent %s reminders in one notification", len(pending))
    return Dispatch(sent=len(pending))


def _send(title: str, message: str) -> notify.Sent:
    return notify.send(title, message)


def complete(reminder: Reminder, now: datetime | None = None) -> None:
    """Mark a reminder done, or move a repeating one to its next turn.

    A repeating reminder moves by whole steps from when it was due, not from
    when it was ticked off, so "every 30 days" stays on the same weekday even
    when it is done late; a step already in the past is skipped.
    """
    moment = now or datetime.now(UTC)
    if not reminder.repeat_days:
        reminder.done_at = moment
        return
    step = timedelta(days=reminder.repeat_days)
    following = reminder.due_at + step
    while following <= moment:
        following += step
    reminder.due_at = following
    reminder.notified_at = None


def form_of(raw: dict[str, str] | None = None) -> ReminderForm:
    """Return an empty form, or one filled from what was posted."""
    data = raw or {}
    return ReminderForm(
        text=data.get("text", ""),
        day=data.get("day", ""),
        at=data.get("at", ""),
        repeat_days=data.get("repeat_days", ""),
        animal_id=data.get("animal_id", ""),
    )


def _clock(raw: str) -> time | None:
    hours, colon, minutes = raw.partition(":")
    if not colon or not is_whole(hours) or not is_whole(minutes) or len(minutes) != 2:
        return None
    if not 0 <= int(hours) <= 23 or not 0 <= int(minutes) <= 59:
        return None
    return time(hour=int(hours), minute=int(minutes))


def parse_form(
    session: Session, raw: dict[str, str], today: date
) -> tuple[ReminderForm, Reminder | None]:
    """Check what was posted and return the reminder it describes, if it is whole."""
    form = form_of({key: value.strip() for key, value in raw.items()})
    errors: dict[str, str] = {}

    if not form.text or len(form.text) > MAX_TEXT:
        errors["text"] = ERROR_TEXT

    day: date | None = None
    try:
        day = date.fromisoformat(form.day)
    except ValueError:
        errors["day"] = ERROR_DAY
    else:
        if day < EARLIEST or day > today.replace(year=today.year + LATEST_YEARS):
            errors["day"] = ERROR_DAY

    at = _clock(form.at or get_settings().notify_time)
    if at is None:
        errors["at"] = ERROR_TIME

    repeat: int | None = None
    if form.repeat_days:
        if not is_whole(form.repeat_days) or not 1 <= int(form.repeat_days) <= MAX_REPEAT_DAYS:
            errors["repeat_days"] = ERROR_REPEAT
        else:
            repeat = int(form.repeat_days)

    animal: Animal | None = None
    if form.animal_id:
        animal = session.get(Animal, int(form.animal_id)) if is_whole(form.animal_id) else None
        if animal is None or animal.deleted_at is not None:
            errors["animal_id"] = ERROR_ANIMAL

    if errors or day is None or at is None:
        return replace(form, errors=errors), None

    local = datetime.combine(day, at, tzinfo=get_timezone())
    return form, Reminder(
        kind=ReminderKind.CUSTOM,
        animal_id=animal.id if animal is not None else None,
        due_at=local.astimezone(UTC),
        repeat_days=repeat,
        note=form.text,
    )


def due_line(reminder: Reminder) -> str:
    """Return when a reminder is due, in the keeper's own time."""
    return format_datetime(reminder.due_at.astimezone(get_timezone()), "short")


__all__ = [
    "Dispatch",
    "Notice",
    "ReminderForm",
    "Topic",
    "complete",
    "compose",
    "dispatch",
    "form_of",
    "gather",
    "grouped",
    "later",
    "morning",
    "parse_form",
    "upcoming",
]
