"""Pairings, clutches, incubation, and the hatchlings that come out of it.

This is the part of the year the rest of the software exists for, and it is
also the part where a mistake is expensive: a clutch attributed to the wrong
male is a genetic record that is wrong for the life of every animal in it, and
nobody finds out until the next generation.

So the rules are strict and stated once, here. A pairing is one male and one
female in one season. A clutch belongs to a female and, when it is known, to
the pairing that made it. Eggs are counted three ways — laid, fertile, slugs —
and the fertile ones are the ceiling on how many animals can come out. Nothing
is recorded from a hatch that the clutch does not allow.

Hatching dates are a window, not a day: a species carries a shortest and a
longest incubation and the panel shows both ends and counts down to the nearer.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Final

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.animals import next_uid
from app.enums import AnimalStatus, HatchPrecision, Origin, PairingStatus, Sex
from app.i18n import local_today
from app.models import Animal, AnimalGene, Clutch, EggRemoval, Pairing, PairingEvent, Species

# What a keeper can still do to a pairing once the season has moved on.
OPEN_STATUSES: Final[frozenset[PairingStatus]] = frozenset(
    {PairingStatus.PLANNED, PairingStatus.ACTIVE}
)

SEASON_STARTS_IN_MONTH: Final[int] = 7


class BreedingError(Exception):
    """Something the records do not allow, carrying a reason for the screen."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


REASON_SAME_ANIMAL: Final[str] = "same_animal"
REASON_SEX: Final[str] = "sex"
REASON_SPECIES: Final[str] = "species"
REASON_DUPLICATE: Final[str] = "duplicate"
REASON_EGGS: Final[str] = "eggs"
REASON_TOO_MANY: Final[str] = "too_many"
REASON_NO_FERTILE: Final[str] = "no_fertile"


def season_of(day: date | None = None) -> str:
    """Return the breeding season a day belongs to, as 2026/27.

    A season straddles the turn of the year, so the second half of one year and
    the first half of the next are one season. July is the cut: by then last
    season's eggs have hatched and next season's pairings are being planned.
    """
    today = day or local_today()
    start = today.year if today.month >= SEASON_STARTS_IN_MONTH else today.year - 1
    return f"{start}/{(start + 1) % 100:02d}"


def create_pairing(
    session: Session,
    male: Animal,
    female: Animal,
    season: str | None = None,
    note: str | None = None,
) -> Pairing:
    """Put a male and a female together for a season, refusing the impossible."""
    if male.id == female.id:
        raise BreedingError(REASON_SAME_ANIMAL)
    if male.sex is not Sex.MALE or female.sex is not Sex.FEMALE:
        raise BreedingError(REASON_SEX)
    if male.species_id != female.species_id:
        raise BreedingError(REASON_SPECIES)

    for_season = season or season_of()
    existing = session.scalar(
        select(Pairing).where(
            Pairing.male_id == male.id,
            Pairing.female_id == female.id,
            Pairing.season == for_season,
        )
    )
    if existing is not None:
        raise BreedingError(REASON_DUPLICATE)

    pairing = Pairing(
        male_id=male.id,
        female_id=female.id,
        season=for_season,
        status=PairingStatus.PLANNED,
        note=note or None,
    )
    session.add(pairing)
    session.flush()
    return pairing


def record_pairing_event(
    session: Session,
    pairing: Pairing,
    kind: object,
    when: datetime | None = None,
    note: str | None = None,
) -> PairingEvent:
    """Note a milestone, and let the first one start the pairing off."""
    event = PairingEvent(
        pairing_id=pairing.id,
        ts=when or datetime.now(UTC),
        type=kind,  # type: ignore[arg-type]
        note=note or None,
    )
    session.add(event)
    if pairing.status is PairingStatus.PLANNED:
        pairing.status = PairingStatus.ACTIVE
    session.flush()
    return event


def create_clutch(
    session: Session,
    female: Animal,
    laid_date: date,
    eggs_total: int,
    eggs_fertile: int,
    eggs_slug: int = 0,
    pairing: Pairing | None = None,
    incubator_id: int | None = None,
    incubation_temp_c: float | None = None,
    note: str | None = None,
) -> Clutch:
    """Record eggs, working out the hatching window from the species."""
    if eggs_total < 0 or eggs_fertile < 0 or eggs_slug < 0:
        raise BreedingError(REASON_EGGS)
    if eggs_fertile + eggs_slug > eggs_total:
        raise BreedingError(REASON_EGGS)

    species = session.get(Species, female.species_id)
    hatch_from, hatch_to = incubation_window(species, laid_date)

    clutch = Clutch(
        female_id=female.id,
        pairing_id=pairing.id if pairing is not None else None,
        laid_date=laid_date,
        eggs_total=eggs_total,
        eggs_fertile=eggs_fertile,
        eggs_slug=eggs_slug,
        incubator_id=incubator_id,
        incubation_temp_c=incubation_temp_c
        if incubation_temp_c is not None
        else (species.incubation_temp_c if species else None),
        hatch_from=hatch_from,
        hatch_to=hatch_to,
        hatched_count=0,
        note=note or None,
    )
    session.add(clutch)
    if pairing is not None and pairing.status in OPEN_STATUSES:
        pairing.status = PairingStatus.DONE
    session.flush()
    return clutch


def incubation_window(species: Species | None, laid_date: date) -> tuple[date | None, date | None]:
    """Return the first and last day the eggs are expected to hatch."""
    if species is None or species.incubation_days_min is None:
        return None, None
    first = laid_date + timedelta(days=species.incubation_days_min)
    last = laid_date + timedelta(days=species.incubation_days_max or species.incubation_days_min)
    return first, last


@dataclass(frozen=True)
class Countdown:
    """How far a clutch is from hatching."""

    clutch: Clutch
    days_to_first: int | None
    days_to_last: int | None

    @property
    def due(self) -> bool:
        """Whether the window has opened."""
        return self.days_to_first is not None and self.days_to_first <= 0

    @property
    def overdue(self) -> bool:
        """Whether the window has closed with eggs still in it."""
        return self.days_to_last is not None and self.days_to_last < 0


def countdown(clutch: Clutch, today: date | None = None) -> Countdown:
    """Return how many days remain of the incubation, at each end."""
    day = today or local_today()
    return Countdown(
        clutch=clutch,
        days_to_first=(clutch.hatch_from - day).days if clutch.hatch_from else None,
        days_to_last=(clutch.hatch_to - day).days if clutch.hatch_to else None,
    )


# Why an egg left a clutch. The first two were never going to hatch and are
# not among the fertile eggs; the rest were, and lower what is still to hatch.
REMOVAL_REASONS: Final[tuple[str, ...]] = ("infertile", "slug", "mould", "dead", "other")
NEVER_FERTILE: Final[frozenset[str]] = frozenset({"infertile", "slug"})
REASON_REMOVAL: Final[str] = "removal"


def removals(session: Session, clutch_id: int) -> list[EggRemoval]:
    """Return the eggs taken out of a clutch, the latest first."""
    return list(
        session.scalars(
            select(EggRemoval)
            .where(EggRemoval.clutch_id == clutch_id)
            .order_by(EggRemoval.removed_on.desc(), EggRemoval.id.desc())
        )
    )


def _removed(session: Session, clutch_id: int, *, fertile: bool) -> int:
    reasons = [reason for reason in REMOVAL_REASONS if (reason in NEVER_FERTILE) != fertile]
    return int(
        session.scalar(
            select(func.coalesce(func.sum(EggRemoval.count), 0)).where(
                EggRemoval.clutch_id == clutch_id, EggRemoval.reason.in_(reasons)
            )
        )
        or 0
    )


def still_to_hatch(session: Session, clutch: Clutch) -> int:
    """Fertile eggs neither hatched nor taken out."""
    return max(
        0, clutch.eggs_fertile - clutch.hatched_count - _removed(session, clutch.id, fertile=True)
    )


def remove_eggs(
    session: Session,
    clutch: Clutch,
    *,
    count: int,
    reason: str,
    removed_on: date,
    note: str | None = None,
) -> EggRemoval:
    """Write down eggs taken out of a clutch. Nothing is committed here.

    A fertile egg can only be taken out while one is still to hatch; a slug or
    an infertile egg only while the clutch has eggs that were never fertile.
    """
    if reason not in REMOVAL_REASONS or count < 1:
        raise BreedingError(REASON_REMOVAL)
    if removed_on < clutch.laid_date or removed_on > local_today():
        raise BreedingError(REASON_REMOVAL)
    if reason in NEVER_FERTILE:
        left = clutch.eggs_total - clutch.eggs_fertile - _removed(session, clutch.id, fertile=False)
    else:
        left = still_to_hatch(session, clutch)
    if count > left:
        raise BreedingError(REASON_TOO_MANY)
    removal = EggRemoval(
        clutch_id=clutch.id,
        count=count,
        reason=reason,
        removed_on=removed_on,
        note=(note or "").strip()[:500] or None,
    )
    session.add(removal)
    session.flush()
    return removal


def incubating(session: Session) -> list[Clutch]:
    """Return the clutches that still have eggs waiting to hatch."""
    return [
        clutch
        for clutch in session.scalars(select(Clutch).order_by(Clutch.hatch_from))
        if still_to_hatch(session, clutch) > 0
    ]


def hatch(
    session: Session,
    clutch: Clutch,
    count: int,
    hatched_on: date | None = None,
    sire: Animal | None = None,
) -> list[Animal]:
    """Create the hatchlings of a clutch, with their parents and their clutch.

    The count is capped by the fertile eggs, because an egg that was never
    fertile cannot produce an animal, and a clutch that over-reports is a
    record nobody can reconcile later.

    Nothing about the hatchlings is guessed: their sex is unknown until they are
    probed, their status is juvenile, and their genetics are left empty rather
    than predicted. A calculator says what is likely; a record says what is.
    """
    if count <= 0:
        raise BreedingError(REASON_EGGS)
    remaining = still_to_hatch(session, clutch)
    if remaining <= 0:
        raise BreedingError(REASON_NO_FERTILE)
    if count > remaining:
        raise BreedingError(REASON_TOO_MANY)

    female = session.get(Animal, clutch.female_id)
    if female is None:
        raise BreedingError(REASON_EGGS)
    father = sire
    if father is None and clutch.pairing_id is not None:
        pairing = session.get(Pairing, clutch.pairing_id)
        father = session.get(Animal, pairing.male_id) if pairing else None

    species = session.get(Species, female.species_id)
    if species is None:
        raise BreedingError(REASON_SPECIES)

    day = hatched_on or local_today()
    hatchlings: list[Animal] = []
    for _ in range(count):
        animal = Animal(
            uid=next_uid(session, species),
            species_id=species.id,
            sex=Sex.UNKNOWN,
            status=AnimalStatus.JUVENILE,
            origin=Origin.OWN,
            hatch_date=day,
            hatch_precision=HatchPrecision.DAY,
            sire_id=father.id if father is not None else None,
            dam_id=female.id,
            clutch_id=clutch.id,
        )
        session.add(animal)
        session.flush()
        hatchlings.append(animal)

    clutch.hatched_count += count
    session.flush()
    return hatchlings


def inherited_genes(session: Session, animal: Animal) -> list[AnimalGene]:
    """Return what is recorded about a hatchling's genetics; nothing is assumed."""
    return list(session.scalars(select(AnimalGene).where(AnimalGene.animal_id == animal.id)))


__all__ = [
    "BreedingError",
    "Countdown",
    "countdown",
    "create_clutch",
    "create_pairing",
    "hatch",
    "incubating",
    "incubation_window",
    "record_pairing_event",
    "season_of",
]
