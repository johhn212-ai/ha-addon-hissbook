"""What wears out, when it was last seen to, and when it is next due.

A UVB tube still lights long after it has stopped emitting anything useful,
which is why the add-on records its age rather than its state: nothing on the
shelf tells a keeper that the animal underneath has been without ultraviolet
since February. The same is true of a thermostat that has never been checked
against a second probe and of substrate that was changed "a while ago".

The interval was recorded from the start; nothing counted from it. This is the
counting. Three decisions are worth stating:

*Not every action resets the clock.* Checking a UVB tube does not make it
newer, so a check is written down and the countdown carries on. Replacing it
does. Cleaning resets substrate and a filter, and nothing else — a cleaned
tube is a clean tube of the same age.

*An item with no date is its own answer, not a silent pass.* An item that has
never been fitted and never been logged has no due date that can be worked out,
and saying so is the whole point: it is the tube nobody knows the age of.

*An item that was removed is retired, not overdue.* It is not there any more.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import MaintenanceAction, MaintenanceKind
from app.i18n import local_today
from app.models import Cabinet, Compartment, Enclosure, MaintenanceItem, MaintenanceLog, Rack

# How far ahead is worth putting on the first screen. Long enough to order a
# tube and have it arrive.
SOON_DAYS: Final[int] = 14

# Doing one of these makes the part new again, whatever it is.
RENEWS: Final[frozenset[MaintenanceAction]] = frozenset(
    {MaintenanceAction.INSTALLED, MaintenanceAction.REPLACED}
)
# And for these, so does cleaning it. A cleaned tube is a clean tube of the
# same age; cleaned substrate is new substrate.
RENEWED_BY_CLEANING: Final[frozenset[MaintenanceKind]] = frozenset(
    {MaintenanceKind.SUBSTRATE, MaintenanceKind.FILTER, MaintenanceKind.CLEANING}
)

# What a due date could not be worked out from.
NO_INTERVAL: Final[str] = "no_interval"
NO_DATE: Final[str] = "no_date"
RETIRED: Final[str] = "retired"
DUE: Final[str] = "due"


def renews(item: MaintenanceItem, action: MaintenanceAction) -> bool:
    """Whether doing this to this part starts its life over."""
    if action in RENEWS:
        return True
    return action is MaintenanceAction.CLEANED and item.kind in RENEWED_BY_CLEANING


@dataclass(frozen=True)
class Upkeep:
    """One part, when it was last seen to, and when it wants seeing to again."""

    item: MaintenanceItem
    where: str
    enclosure_id: int | None
    last: MaintenanceLog | None
    since: date | None
    due_on: date | None
    days_left: int | None
    code: str

    @property
    def known(self) -> bool:
        """Whether a due date could be worked out at all."""
        return self.code == DUE

    @property
    def retired(self) -> bool:
        """Whether the part has been taken out and is no longer counted."""
        return self.code == RETIRED

    @property
    def overdue(self) -> bool:
        """Whether it is already past due."""
        return self.known and self.days_left is not None and self.days_left < 0

    @property
    def soon(self) -> bool:
        """Whether it falls due within the ordering window."""
        return self.known and self.days_left is not None and 0 <= self.days_left <= SOON_DAYS

    def warranty_left(self, today: date) -> int | None:
        """Days of warranty left: negative once it has run out, None when unknown."""
        if self.item.warranty_until is None:
            return None
        return (self.item.warranty_until - today).days

    @property
    def order_now(self) -> bool:
        """Whether it is due soon or overdue and no spare is on the shelf."""
        # A thorough cleaning is work, not a part: there is nothing to order.
        if self.item.kind is MaintenanceKind.CLEANING:
            return False
        return (self.overdue or self.soon) and not self.item.spare_count

    @property
    def name(self) -> str:
        """What to call it on a screen, before translation of the kind."""
        return self.item.label or ""


def logs_for(session: Session, item_id: int) -> list[MaintenanceLog]:
    """Return everything done to one part, most recent first."""
    return list(
        session.scalars(
            select(MaintenanceLog)
            .where(MaintenanceLog.item_id == item_id)
            .order_by(MaintenanceLog.done_on.desc(), MaintenanceLog.id.desc())
        )
    )


def _place_names(session: Session) -> dict[tuple[str, int], tuple[str, int | None]]:
    """Return a readable name for every place a part can be attached to."""
    names: dict[tuple[str, int], tuple[str, int | None]] = {}
    for enclosure in session.scalars(select(Enclosure)):
        names[("enclosure", enclosure.id)] = (enclosure.name, enclosure.id)
    for rack in session.scalars(select(Rack)):
        names[("rack", rack.id)] = (rack.label or rack.name, None)
    for cabinet in session.scalars(select(Cabinet)):
        names[("cabinet", cabinet.id)] = (cabinet.label or cabinet.name, None)
    for compartment in session.scalars(select(Compartment)):
        cabinet = session.get(Cabinet, compartment.cabinet_id)
        label = cabinet.label or cabinet.name if cabinet is not None else ""
        names[("compartment", compartment.id)] = (label, compartment.enclosure_id)
    return names


def _where_of(
    item: MaintenanceItem, names: dict[tuple[str, int], tuple[str, int | None]]
) -> tuple[str, int | None]:
    for field, key in (
        ("enclosure", item.enclosure_id),
        ("rack", item.rack_id),
        ("cabinet", item.cabinet_id),
        ("compartment", item.compartment_id),
    ):
        if key is not None:
            return names.get((field, key), ("", None))
    return ("", None)


def _one(
    item: MaintenanceItem,
    history: list[MaintenanceLog],
    where: tuple[str, int | None],
    today: date,
) -> Upkeep:
    last = history[0] if history else None
    if last is not None and last.action is MaintenanceAction.REMOVED:
        return Upkeep(
            item=item,
            where=where[0],
            enclosure_id=where[1],
            last=last,
            since=last.done_on,
            due_on=None,
            days_left=None,
            code=RETIRED,
        )

    # The clock runs from the last thing that actually made the part new, or
    # from the day it was fitted if nothing has been done to it since.
    renewed = next((entry for entry in history if renews(item, entry.action)), None)
    since = renewed.done_on if renewed is not None else item.installed_on

    if item.interval_days is None:
        code, due_on, days_left = NO_INTERVAL, None, None
    elif since is None:
        code, due_on, days_left = NO_DATE, None, None
    else:
        due_on = since + timedelta(days=item.interval_days)
        code, days_left = DUE, (due_on - today).days

    return Upkeep(
        item=item,
        where=where[0],
        enclosure_id=where[1],
        last=last,
        since=since,
        due_on=due_on,
        days_left=days_left,
        code=code,
    )


def everything(session: Session, today: date | None = None) -> list[Upkeep]:
    """Return every part, soonest due first, with the unanswerable ones last."""
    day = today or local_today()
    names = _place_names(session)
    history: dict[int, list[MaintenanceLog]] = {}
    for entry in session.scalars(
        select(MaintenanceLog).order_by(MaintenanceLog.done_on.desc(), MaintenanceLog.id.desc())
    ):
        history.setdefault(entry.item_id, []).append(entry)

    found = [
        _one(item, history.get(item.id, []), _where_of(item, names), day)
        for item in session.scalars(select(MaintenanceItem).order_by(MaintenanceItem.id))
    ]

    # Due dates first, then what cannot be worked out, then what is gone. A
    # part nobody knows the age of is not the least urgent thing on the list,
    # so it sits above the retired ones rather than at the bottom.
    def order(entry: Upkeep) -> tuple[int, int, int]:
        rank = {DUE: 0, NO_DATE: 1, NO_INTERVAL: 2, RETIRED: 3}[entry.code]
        return (rank, entry.days_left if entry.days_left is not None else 0, entry.item.id)

    return sorted(found, key=order)


def due_now(session: Session, today: date | None = None) -> list[Upkeep]:
    """Return what is overdue or falls due soon, for the first screen."""
    return [entry for entry in everything(session, today) if entry.overdue or entry.soon]


def for_enclosure(session: Session, enclosure_id: int, today: date | None = None) -> list[Upkeep]:
    """Return the parts attached to one place, or to the compartment holding it."""
    return [entry for entry in everything(session, today) if entry.enclosure_id == enclosure_id]


def record(
    session: Session,
    item: MaintenanceItem,
    action: MaintenanceAction,
    done_on: date | None = None,
    note: str | None = None,
) -> MaintenanceLog:
    """Write down that something was done to a part."""
    entry = MaintenanceLog(
        item_id=item.id,
        done_on=done_on or local_today(),
        action=action,
        note=(note or None),
    )
    session.add(entry)
    # The date the part was fitted is what the countdown falls back on, so the
    # first time a part is installed it is worth filling in rather than leaving
    # the keeper with an item that says its age is not known.
    if item.installed_on is None and renews(item, action):
        item.installed_on = entry.done_on
    session.flush()
    return entry


__all__ = [
    "DUE",
    "NO_DATE",
    "NO_INTERVAL",
    "RETIRED",
    "SOON_DAYS",
    "Upkeep",
    "due_now",
    "everything",
    "for_enclosure",
    "logs_for",
    "record",
    "renews",
]
