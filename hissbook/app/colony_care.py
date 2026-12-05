"""Keeping the feeders: what is done to a colony again and again, and when it is due.

A feeder colony is livestock of its own. The mice want food and water every
day and fresh bedding every week, a cricket bin wants gel and greens and a
clean-out; none of it is a movement of stock, and none of it is about one
animal. A chore says what is done and how often; each time it is done is a
line in its log. What falls due is worked out from the newest line and the
interval, the day counted in the keeper's time zone, and is never stored.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Final

from sqlalchemy import delete, func, select
from sqlalchemy import update as sql_update
from sqlalchemy.orm import Session

from app.costs import Season, season_of
from app.enums import ColonyChoreKind, ColonyKind, ExpenseCategory, StockReason
from app.i18n import N_, gettext, local_day, local_today
from app.models import Colony, ColonyChore, ColonyChoreLog, Expense, StockMovement

MIN_EVERY: Final[int] = 1
MAX_EVERY: Final[int] = 365
MAX_LABEL: Final[int] = 64
MAX_NOTE: Final[int] = 500
# How many of a colony's past chores its card lists.
LOG_SHOWN: Final[int] = 15

ERROR_KIND: Final[str] = N_("Pick what is done from the list.")
ERROR_EVERY: Final[str] = N_("Every 1 to 365 days, or leave it empty for no schedule.")
ERROR_LABEL: Final[str] = N_("Name a chore of your own, up to 64 characters.")

# What a keeper usually does, by the kind of colony, with how often. A
# starting point the keeper changes, not husbandry advice: the catalogue's
# feeder cards say how each species is kept.
USUAL: Final[dict[ColonyKind, tuple[tuple[ColonyChoreKind, int], ...]]] = {
    ColonyKind.RODENT_BREEDING: (
        (ColonyChoreKind.FEED, 1),
        (ColonyChoreKind.WATER, 1),
        (ColonyChoreKind.BEDDING, 7),
        (ColonyChoreKind.CLEAN, 30),
    ),
    ColonyKind.RODENT_GROWOUT: (
        (ColonyChoreKind.FEED, 1),
        (ColonyChoreKind.WATER, 1),
        (ColonyChoreKind.BEDDING, 7),
    ),
    ColonyKind.CRICKET_STORAGE: (
        (ColonyChoreKind.FEED, 1),
        (ColonyChoreKind.WATER, 2),
        (ColonyChoreKind.CLEAN, 7),
    ),
    ColonyKind.ROACH: (
        (ColonyChoreKind.FEED, 2),
        (ColonyChoreKind.WATER, 3),
        (ColonyChoreKind.CLEAN, 30),
    ),
}


class ChoreError(ValueError):
    """A chore the form describes cannot be kept as it is."""

    def __init__(self, message: str, field: str) -> None:
        super().__init__(message)
        self.message = message
        self.field = field


@dataclass(frozen=True)
class ChoreState:
    """A chore as its colony's card and the overview show it."""

    chore: ColonyChore
    last: ColonyChoreLog | None
    due_on: date | None
    today: date

    @property
    def days_left(self) -> int | None:
        """Days until it is due: negative when late, None without a schedule."""
        return None if self.due_on is None else (self.due_on - self.today).days

    @property
    def due(self) -> bool:
        """Whether it should be done today or was due before."""
        return self.due_on is not None and self.due_on <= self.today

    @property
    def late(self) -> int:
        """How many days past its day it is; nought when not late."""
        left = self.days_left
        return -left if left is not None and left < 0 else 0


def every_of(raw: object) -> int | None:
    """Read an interval from a form: empty is none, anything else 1 to 365."""
    text = str(raw or "").strip()
    if not text:
        return None
    if not text.isdigit() or not MIN_EVERY <= int(text) <= MAX_EVERY:
        raise ChoreError(gettext(ERROR_EVERY), "every_days")
    return int(text)


def kind_of(raw: object) -> ColonyChoreKind:
    """Read what is done from a form."""
    try:
        return ColonyChoreKind(str(raw or ""))
    except ValueError as error:
        raise ChoreError(gettext(ERROR_KIND), "kind") from error


def label_of(raw: object, kind: ColonyChoreKind) -> str | None:
    """Read a chore's own name; one of the kind Other needs it."""
    text = " ".join(str(raw or "").split())
    if len(text) > MAX_LABEL or (kind is ColonyChoreKind.OTHER and not text):
        raise ChoreError(gettext(ERROR_LABEL), "label")
    return text or None


def note_of(raw: object) -> str | None:
    """Read what the keeper wants to say about one time a chore was done."""
    text = str(raw or "").strip()
    return text[:MAX_NOTE] or None


def chores_of(session: Session, colony_id: int) -> list[ColonyChore]:
    """Return a colony's chores in the order a keeper goes through them."""
    order = {kind: index for index, kind in enumerate(ColonyChoreKind)}
    found = list(session.scalars(select(ColonyChore).where(ColonyChore.colony_id == colony_id)))
    return sorted(found, key=lambda chore: (order[chore.kind], chore.label or "", chore.id))


def _last(session: Session, chore_ids: list[int]) -> dict[int, ColonyChoreLog]:
    """Return the newest log line of each chore."""
    if not chore_ids:
        return {}
    newest = (
        select(ColonyChoreLog.chore_id, func.max(ColonyChoreLog.done_at).label("at"))
        .where(ColonyChoreLog.chore_id.in_(chore_ids))
        .group_by(ColonyChoreLog.chore_id)
        .subquery()
    )
    found: dict[int, ColonyChoreLog] = {}
    for line in session.scalars(
        select(ColonyChoreLog)
        .join(
            newest,
            (ColonyChoreLog.chore_id == newest.c.chore_id)
            & (ColonyChoreLog.done_at == newest.c.at),
        )
        .order_by(ColonyChoreLog.id)
    ):
        found[line.chore_id] = line
    return found


def _state(chore: ColonyChore, last: ColonyChoreLog | None, today: date) -> ChoreState:
    if chore.every_days is None:
        due_on = None
    elif last is None:
        # Never written down: due now, or the schedule would never start.
        due_on = today
    else:
        due_on = date.fromordinal(local_day(last.done_at).toordinal() + chore.every_days)
    return ChoreState(chore=chore, last=last, due_on=due_on, today=today)


def states(session: Session, colony_id: int, today: date | None = None) -> list[ChoreState]:
    """Return a colony's chores with when each was last done and when it is due."""
    day = today or local_today()
    chores = chores_of(session, colony_id)
    last = _last(session, [chore.id for chore in chores])
    return [_state(chore, last.get(chore.id), day) for chore in chores]


def due(session: Session, today: date | None = None) -> list[tuple[Colony, ChoreState]]:
    """Return every chore of an active colony that falls due today or before, latest first."""
    day = today or local_today()
    found: list[tuple[Colony, ChoreState]] = []
    for colony in session.scalars(
        select(Colony).where(Colony.active.is_(True)).order_by(Colony.name)
    ):
        found.extend((colony, state) for state in states(session, colony.id, day) if state.due)
    return sorted(found, key=lambda pair: (-pair[1].late, pair[0].name))


def log_of(session: Session, colony_id: int, limit: int = LOG_SHOWN) -> list[ColonyChoreLog]:
    """Return what was last done to a colony, newest first."""
    return list(
        session.scalars(
            select(ColonyChoreLog)
            .join(ColonyChore, ColonyChore.id == ColonyChoreLog.chore_id)
            .where(ColonyChore.colony_id == colony_id)
            .order_by(ColonyChoreLog.done_at.desc(), ColonyChoreLog.id.desc())
            .limit(limit)
        )
    )


def add(
    session: Session,
    colony: Colony,
    kind: ColonyChoreKind,
    label: str | None,
    every_days: int | None,
) -> ColonyChore:
    """Give a colony a chore."""
    chore = ColonyChore(colony_id=colony.id, kind=kind, label=label, every_days=every_days)
    session.add(chore)
    session.flush()
    return chore


def add_usual(session: Session, colony: Colony) -> list[ColonyChore]:
    """Give a colony the chores its kind usually has, leaving out any kind it already has."""
    held = {chore.kind for chore in chores_of(session, colony.id)}
    return [
        add(session, colony, kind, None, every)
        for kind, every in USUAL.get(colony.kind, ())
        if kind not in held
    ]


def update(chore: ColonyChore, label: str | None, every_days: int | None) -> None:
    """Change a chore's own name and how often it is done."""
    chore.label = label
    chore.every_days = every_days


def remove(session: Session, chore: ColonyChore) -> None:
    """Take a chore away with every time it was written down."""
    session.execute(delete(ColonyChoreLog).where(ColonyChoreLog.chore_id == chore.id))
    session.delete(chore)
    session.flush()


def remove_all(session: Session, colony_id: int) -> None:
    """Take every chore of a colony away, for a colony that goes."""
    for chore in chores_of(session, colony_id):
        remove(session, chore)


def done(
    session: Session,
    chore: ColonyChore,
    *,
    at: datetime | None = None,
    note: str | None = None,
    user: str | None = None,
) -> ColonyChoreLog:
    """Write down that a chore was done, now or at the moment given."""
    line = ColonyChoreLog(
        chore_id=chore.id, done_at=at or datetime.now(UTC), note=note, user=user or None
    )
    session.add(line)
    session.flush()
    return line


# --- What a colony costs and what it brings in --------------------------------

ERROR_COST_WHAT: Final[str] = N_("Say what was bought, up to 200 characters.")
MAX_COST_WHAT: Final[int] = 200


@dataclass
class Economy:
    """A colony's money in one season: bought for it, bought into it, sold out of it."""

    season: Season
    costs: list[Expense] = field(default_factory=list)
    bought_in: Decimal = Decimal("0.00")
    sold: Decimal = Decimal("0.00")

    @property
    def spent(self) -> Decimal:
        """Food, gel, bedding and feeders bought for the colony."""
        return sum((cost.amount for cost in self.costs), self.bought_in)

    @property
    def balance(self) -> Decimal:
        """What the sales left after what was spent; below nought, a cost."""
        return self.sold - self.spent


def economy(session: Session, colony: Colony, today: date | None = None) -> Economy:
    """Return what a colony cost and brought in this season."""
    season = season_of(today or local_today())
    begin, finish = season.instants()
    costs = list(
        session.scalars(
            select(Expense)
            .where(
                Expense.colony_id == colony.id,
                Expense.date >= season.start,
                Expense.date < season.end,
            )
            .order_by(Expense.date.desc(), Expense.id.desc())
        )
    )

    def total(reason: StockReason) -> Decimal:
        value = session.scalar(
            select(func.sum(StockMovement.price_total)).where(
                StockMovement.colony_id == colony.id,
                StockMovement.reason == reason,
                StockMovement.ts >= begin,
                StockMovement.ts < finish,
            )
        )
        return Decimal(value or 0).quantize(Decimal("0.01"))

    return Economy(
        season=season,
        costs=costs,
        bought_in=total(StockReason.PURCHASE),
        sold=total(StockReason.SALE),
    )


def add_cost(
    session: Session, colony: Colony, *, what: object, amount: Decimal, day: date
) -> Expense:
    """Write down money spent on a colony; it counts in Money as keeping the feeders."""
    text = " ".join(str(what or "").split())
    if not text or len(text) > MAX_COST_WHAT:
        raise ChoreError(gettext(ERROR_COST_WHAT), "what")
    cost = Expense(
        date=day,
        category=ExpenseCategory.FEEDERS,
        amount=amount,
        note=f"{colony.name}: {text}"[:500],
        colony_id=colony.id,
    )
    session.add(cost)
    session.flush()
    return cost


def forget_colony_costs(session: Session, colony_id: int) -> None:
    """Keep the money of a colony that goes, without the colony it was spent on."""
    session.execute(
        sql_update(Expense).where(Expense.colony_id == colony_id).values(colony_id=None)
    )


def remove_log(session: Session, line: ColonyChoreLog) -> None:
    """Take one line back, a chore ticked by mistake."""
    session.delete(line)
    session.flush()


__all__ = [
    "LOG_SHOWN",
    "USUAL",
    "ChoreError",
    "ChoreState",
    "Economy",
    "add",
    "add_cost",
    "add_usual",
    "chores_of",
    "done",
    "due",
    "economy",
    "every_of",
    "forget_colony_costs",
    "kind_of",
    "label_of",
    "log_of",
    "note_of",
    "remove",
    "remove_all",
    "remove_log",
    "states",
    "update",
]
