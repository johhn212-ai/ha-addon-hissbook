"""What a keeper wants to know without opening anything: what needs doing.

The dashboard is the first screen after the sidebar, so it answers the three
questions that are asked standing in the doorway with a mug of coffee: who is
due to be fed, is anything reading wrong, and is the collection backed up.

Everything here is derived rather than stored. Nothing is written by this
module, and a figure that cannot be worked out is left out rather than guessed
at: an animal whose species has no interval, or one that has never been fed,
appears as its own case instead of being folded into the count of what is due.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import feeders
from app.backup import last_run, last_success
from app.breeding import Countdown, countdown, incubating, season_of
from app.digits import is_whole
from app.entities import resolve_for_enclosure
from app.enums import AnimalStatus, EventType, PairingStatus
from app.events import can_undo, pending_feeds
from app.feeders import SizeStock, SpeciesStock
from app.ha_client import HomeAssistant, get_client
from app.i18n import local_day, local_today
from app.models import (
    Animal,
    BackupRun,
    Cabinet,
    Colony,
    Enclosure,
    Event,
    FeederSpecies,
    Pairing,
    Rack,
    Species,
)
from app.placement import Outgrown, outgrown
from app.readings import Reading, readings_for
from app.upkeep import Upkeep, due_now

# An animal whose status says it is not being kept for feeding is not overdue.
NOT_FED: Final[frozenset[AnimalStatus]] = frozenset({AnimalStatus.SOLD, AnimalStatus.DECEASED})
# Juveniles eat on the shorter interval; everything else on the adult one.
YOUNG: Final[frozenset[AnimalStatus]] = frozenset({AnimalStatus.JUVENILE})


@dataclass(frozen=True)
class Due:
    """One animal and when it was last fed."""

    animal: Animal
    species: Species
    enclosure: Enclosure | None
    last_fed: datetime | None
    interval_days: int

    @property
    def due_on(self) -> date | None:
        """The day it should next be offered food, counted in local days."""
        if self.last_fed is None:
            return None
        return local_day(self.last_fed) + timedelta(days=self.interval_days)

    def overdue_days(self, today: date) -> int:
        """How many days past due it is; zero when it is due today."""
        due = self.due_on
        return 0 if due is None else max(0, (today - due).days)

    @property
    def never(self) -> bool:
        """Whether there is no feeding on record at all."""
        return self.last_fed is None


@dataclass(frozen=True)
class Wrong:
    """One place reading outside what it should ever read."""

    enclosure: Enclosure
    reading: Reading


@dataclass(frozen=True)
class Short:
    """One feeder size that is running low, or that counts to less than nothing."""

    species: FeederSpecies
    size: SizeStock


def feeder_stock(session: Session, today: date) -> tuple[list[SpeciesStock], list[Short]]:
    """Return the stock of every feeder species kept, and the sizes that need looking at.

    A species nobody keeps a colony of has nothing to say on the first screen.
    A size below its threshold is running low; a size the records count to
    less than nothing is a mismatch that a count of the bin settles, and it is
    listed first, because it is the one that is wrong rather than merely short.
    """
    kept = set(session.scalars(select(Colony.species_id)))
    if not kept:
        return [], []
    blocks = [block for block in feeders.stock(session, today) if block.species.id in kept]
    short = [
        Short(species=block.species, size=size)
        for block in blocks
        for size in block.sizes
        if size.negative or size.low
    ]
    short.sort(key=lambda entry: (not entry.size.negative, entry.size.quantity))
    return blocks, short


@dataclass(frozen=True)
class Round:
    """Today's feeding round, for the ring at the top of the overview.

    An animal fed today is done; one still due, today or late, is left. A
    refusal leaves the animal due, so it stays among what is left: offered
    is not fed.
    """

    done: int
    left: int

    @property
    def total(self) -> int:
        """Everything the round holds today."""
        return self.done + self.left

    @property
    def percent(self) -> int:
        """How much of the round is done, as a whole percent; a round of nothing is done."""
        if self.total == 0:
            return 100
        return (100 * self.done) // self.total


@dataclass
class Overview:
    """Everything the first screen shows."""

    due: list[Due] = field(default_factory=list)
    never_fed: list[Due] = field(default_factory=list)
    wrong: list[Wrong] = field(default_factory=list)
    animals: int = 0
    places: int = 0
    occupied: int = 0
    cabinets: int = 0
    racks: int = 0
    last_backup: BackupRun | None = None
    last_good_backup: BackupRun | None = None
    readings_known: bool = False
    season: str = ""
    pairings: list[Pairing] = field(default_factory=list)
    hatching: list[Countdown] = field(default_factory=list)
    outgrown: list[Outgrown] = field(default_factory=list)
    upkeep: list[Upkeep] = field(default_factory=list)
    feeders: list[SpeciesStock] = field(default_factory=list)
    short: list[Short] = field(default_factory=list)
    fed_today: int = 0
    today: date | None = None
    # Feeds offered and not confirmed yet, oldest first.
    pending: list[Event] = field(default_factory=list)

    @property
    def late(self) -> int:
        """How many of the animals due are past their day."""
        day = self.today or local_today()
        return sum(1 for item in self.due if item.overdue_days(day) > 0)

    @property
    def round(self) -> Round:
        """Today's feeding round: fed so far against what is still due."""
        return Round(done=self.fed_today, left=len(self.due))

    @property
    def upkeep_overdue(self) -> int:
        """How many parts are past due rather than merely coming up."""
        return sum(1 for entry in self.upkeep if entry.overdue)

    @property
    def backup_age(self) -> int | None:
        """Local days since the last backup, when the last one worked; None otherwise."""
        run = self.last_backup
        if run is None or run.error:
            return None
        day = self.today or local_today()
        return max(0, (day - local_day(run.finished_at)).days)

    @property
    def next_hatch(self) -> Countdown | None:
        """The clutch whose window opens first, past the window before any other."""
        if not self.hatching:
            return None
        return min(
            self.hatching,
            key=lambda down: (
                not down.overdue,
                down.days_to_first if down.days_to_first is not None else 10_000,
            ),
        )

    @property
    def mismatch(self) -> bool:
        """Whether any feeder size counts to less than nothing."""
        return any(entry.size.negative for entry in self.short)

    @property
    def free(self) -> int:
        """How many places are standing empty."""
        return max(0, self.places - self.occupied)


def interval_for(animal: Animal, species: Species) -> int:
    """Return how many days apart the animal is fed: shorter while it is young."""
    if animal.status in YOUNG:
        return species.feed_interval_juvenile_days
    return species.feed_interval_adult_days


def _last_feed_by_animal(session: Session) -> dict[int, datetime]:
    """Return when each animal last took food, ignoring refusals."""
    latest: dict[int, datetime] = {}
    for event in session.scalars(
        select(Event).where(Event.type == EventType.FEED).order_by(Event.ts)
    ):
        if event.animal_id is None or not event.payload.get("accepted", True):
            continue
        latest[event.animal_id] = event.ts
    return latest


def fed_on(session: Session, day: date) -> int:
    """Return how many animals kept for feeding took food on this local day."""
    fed = _last_feed_by_animal(session)
    if not fed:
        return 0
    kept = session.scalars(
        select(Animal.id).where(
            Animal.deleted_at.is_(None),
            Animal.status.not_in(NOT_FED),
            Animal.id.in_(list(fed)),
        )
    )
    return sum(1 for animal_id in kept if local_day(fed[animal_id]) == day)


def feeding_due(session: Session, today: date | None = None) -> tuple[list[Due], list[Due]]:
    """Return what is due to be fed, and what has never been fed at all."""
    day = today or local_today()
    species_by_id = {item.id: item for item in session.scalars(select(Species))}
    fed = _last_feed_by_animal(session)

    # An animal with prey in its box is waiting for the morning, not due: it
    # is on the list of feeds to confirm instead.
    waiting = {event.animal_id for event in pending_feeds(session)}
    due: list[Due] = []
    never: list[Due] = []
    for animal in session.scalars(select(Animal).where(Animal.deleted_at.is_(None))):
        if animal.status in NOT_FED or animal.id in waiting:
            continue
        species = species_by_id.get(animal.species_id)
        if species is None:
            continue
        entry = Due(
            animal=animal,
            species=species,
            enclosure=session.get(Enclosure, animal.enclosure_id) if animal.enclosure_id else None,
            last_fed=fed.get(animal.id),
            interval_days=interval_for(animal, species),
        )
        if entry.never:
            never.append(entry)
        elif entry.due_on is not None and entry.due_on <= day:
            due.append(entry)

    due.sort(key=lambda item: item.due_on or day)
    never.sort(key=lambda item: item.animal.uid)
    return due, never


def out_of_range(session: Session, client: HomeAssistant | None = None) -> list[Wrong]:
    """Return every place whose reading is outside what it should ever read."""
    source = client or get_client()
    if not source.answered:
        return []
    wrong: list[Wrong] = []
    for enclosure in session.scalars(select(Enclosure)):
        entities = resolve_for_enclosure(session, enclosure)
        if not entities:
            continue
        for reading in readings_for(session, enclosure, entities, client=source):
            if reading.wrong:
                wrong.append(Wrong(enclosure=enclosure, reading=reading))
    return wrong


def _counted(session: Session) -> tuple[int, int]:
    """Return how many places there are and how many hold an animal."""
    places = list(session.scalars(select(Enclosure)))
    occupied = {
        animal.enclosure_id
        for animal in session.scalars(
            select(Animal).where(Animal.deleted_at.is_(None), Animal.enclosure_id.is_not(None))
        )
    }
    return len(places), len(occupied)


def build(
    session: Session, today: date | None = None, client: HomeAssistant | None = None
) -> Overview:
    """Gather everything the first screen shows, in one pass."""
    source = client or get_client()
    day = today or local_today()
    this_season = season_of(day)
    due, never = feeding_due(session, day)
    places, occupied = _counted(session)
    stocked, short = feeder_stock(session, day)
    return Overview(
        feeders=stocked,
        short=short,
        due=due,
        never_fed=never,
        wrong=out_of_range(session, source),
        animals=len(list(session.scalars(select(Animal).where(Animal.deleted_at.is_(None))))),
        places=places,
        occupied=occupied,
        cabinets=len(list(session.scalars(select(Cabinet)))),
        racks=len(list(session.scalars(select(Rack)))),
        last_backup=last_run(session),
        last_good_backup=last_success(session),
        readings_known=source.answered,
        season=this_season,
        pairings=list(
            session.scalars(
                select(Pairing).where(
                    Pairing.season == this_season,
                    Pairing.status.in_([PairingStatus.PLANNED, PairingStatus.ACTIVE]),
                )
            )
        ),
        hatching=[countdown(clutch, day) for clutch in incubating(session)],
        outgrown=outgrown(session),
        upkeep=due_now(session, day),
        fed_today=fed_on(session, day),
        today=day,
        pending=pending_feeds(session),
    )


@dataclass(frozen=True)
class JustFed:
    """The feed a round on the overview has just written, while it can be taken back."""

    event: Event
    animal: Animal
    taken: bool
    pending: bool = False


def just_fed(session: Session, raw: str | None, now: datetime | None = None) -> JustFed | None:
    """Return the feed the overview was sent back with, if it may still be undone.

    Anything else - another kind of record, one that is too old, one whose
    animal is gone - shows nothing: the banner offers a way back, and a way
    back that would be refused is worse than none.
    """
    if not is_whole(raw):
        return None
    event = session.get(Event, int(str(raw)))
    if event is None or event.type is not EventType.FEED or event.animal_id is None:
        return None
    if not can_undo(event, now):
        return None
    animal = session.get(Animal, event.animal_id)
    if animal is None:
        return None
    accepted = (event.payload or {}).get("accepted", True)
    taken = accepted not in (False, "false", "False", 0, "0")
    pending = bool((event.payload or {}).get("pending"))
    return JustFed(event=event, animal=animal, taken=taken and not pending, pending=pending)


__all__ = [
    "NOT_FED",
    "YOUNG",
    "Due",
    "JustFed",
    "Overview",
    "Round",
    "Short",
    "Wrong",
    "build",
    "fed_on",
    "feeder_stock",
    "feeding_due",
    "interval_for",
    "just_fed",
    "out_of_range",
]
