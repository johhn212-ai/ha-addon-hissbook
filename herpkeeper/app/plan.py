"""The feed plan: what the collection eats in the next fortnight, and whether the litters keep up.

A breeder of rodents has to know two weeks ahead, because that is how long a
litter takes to grow from one size into the next. Four decisions shape the
module.

*Demand comes from the animals.* Every animal whose staple is rodents is fed on
its species' interval - the juvenile one while it is a juvenile - counted from
its last accepted feed, one rodent a feed. An animal never fed, or overdue, is
fed today.

*The size comes from the animal's weight.* The keeper's rule, a prey item
weighing a set percentage of the animal (the `prey_percent` option), picks the
size whose typical weight is nearest. An animal with no weighing, or a feeder
whose sizes carry no typical weight, gets no size, and the plan says so
rather than guessing.

*Supply is the litters as they will be.* A litter of pinkies today is a litter
of fuzzies next week. The plan walks the fortnight day by day, ages every
litter, and takes each feed from the oldest litter of the right size on that
day, the one about to outgrow it. Litters not yet born are not counted, and
rodents bought in frozen are not stock, as everywhere else in the add-on.

*A shortfall is a date.* For each size the plan gives the first day a feed
cannot be covered, and how many feeds over the fortnight go short.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Final

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import diet, feeders
from app.digits import is_whole
from app.enums import DietRole, EventType, FeederKind, FoodGroup
from app.i18n import local_day
from app.models import Animal, Colony, Event, FeederItem, FeederSpecies, Species
from app.overview import NOT_FED, YOUNG
from app.settings import get_settings

HORIZON_DAYS: Final[int] = 14
WEEK_DAYS: Final[int] = 7


@dataclass
class Need:
    """One animal, what size it takes, and the days it is due in the fortnight."""

    animal: Animal
    species: Species
    feeder: FeederSpecies | None
    item: FeederItem | None
    weight_g: int | None
    interval_days: int
    days: list[date] = field(default_factory=list)

    @property
    def sized(self) -> bool:
        """Whether a size could be worked out for it."""
        return self.item is not None


@dataclass
class SizePlan:
    """One size: how many are wanted, how many there are, and when they run out."""

    feeder: FeederSpecies
    item: FeederItem
    week: int = 0
    fortnight: int = 0
    have: int = 0
    short_on: date | None = None
    missing: int = 0

    @property
    def short(self) -> bool:
        """Whether a feed in the fortnight goes uncovered."""
        return self.short_on is not None


@dataclass(frozen=True)
class Plan:
    """The fortnight: every animal's need and every size's balance."""

    today: date
    percent: int
    needs: list[Need]
    sizes: list[SizePlan]

    @property
    def unsized(self) -> list[Need]:
        """Animals that eat rodents but whose size could not be worked out."""
        return [need for need in self.needs if not need.sized]

    @property
    def shortfalls(self) -> list[SizePlan]:
        """Sizes that run out within the fortnight, soonest first."""
        return sorted(
            (size for size in self.sizes if size.short_on is not None),
            key=lambda size: (size.short_on, size.item.sort_order),
        )


@dataclass
class _Litter:
    born: date
    remaining: int
    colony_id: int


def _eats_rodents(session: Session, species: Species) -> bool:
    menu = diet.menu_for(session, species)
    return any(
        offer.group is FoodGroup.RODENT and offer.role is DietRole.STAPLE for offer in menu.offers
    )


def _rodent_feeders(session: Session) -> list[FeederSpecies]:
    return list(
        session.scalars(
            select(FeederSpecies)
            .where(FeederSpecies.kind == FeederKind.RODENT)
            .order_by(FeederSpecies.code)
        )
    )


def _last_weights(session: Session) -> dict[int, int]:
    """Return each animal's most recent weighing in grams."""
    latest = (
        select(Event.animal_id, func.max(Event.ts).label("ts"))
        .where(Event.type == EventType.WEIGHT, Event.animal_id.is_not(None))
        .group_by(Event.animal_id)
        .subquery()
    )
    found: dict[int, int] = {}
    for event in session.scalars(
        select(Event).join(
            latest, (Event.animal_id == latest.c.animal_id) & (Event.ts == latest.c.ts)
        )
    ):
        grams = event.payload.get("grams")
        if event.animal_id is not None and grams is not None:
            found[event.animal_id] = int(grams)
    return found


def _last_feeds(session: Session) -> dict[int, tuple[datetime, str | None]]:
    """Return when each animal last took food, and the size it was given."""
    found: dict[int, tuple[datetime, str | None]] = {}
    for event in session.scalars(
        select(Event).where(Event.type == EventType.FEED).order_by(Event.ts, Event.id)
    ):
        if event.animal_id is None or not event.payload.get("accepted", True):
            continue
        found[event.animal_id] = (event.ts, event.payload.get("feeder_item_id"))
    return found


def size_for_weight(items: list[FeederItem], weight_g: int, percent: int) -> FeederItem | None:
    """Return the size whose typical weight is nearest the keeper's rule.

    On a tie the smaller size wins: a meal a little light is refused less often
    and never regurgitated.
    """
    target = weight_g * percent / 100
    weighed = [item for item in items if item.unit_weight_g]
    if not weighed:
        return None
    return min(
        weighed,
        key=lambda item: (abs(float(item.unit_weight_g or 0) - target), item.sort_order),
    )


def _feeder_for(
    session: Session,
    last_item_id: str | None,
    rodents: list[FeederSpecies],
    kept: set[int],
) -> FeederSpecies | None:
    """Return the rodent the animal is fed on: the one it was last given, or a kept one."""
    if last_item_id not in (None, "") and is_whole(str(last_item_id)):
        item = session.get(FeederItem, int(str(last_item_id)))
        if item is not None:
            for feeder in rodents:
                if feeder.id == item.species_id:
                    return feeder
    for feeder in rodents:
        if feeder.id in kept:
            return feeder
    return rodents[0] if rodents else None


def _days(first: date, interval: int, today: date, horizon: int) -> list[date]:
    day = max(first, today)
    end = today + timedelta(days=horizon)
    found: list[date] = []
    while day < end:
        found.append(day)
        day += timedelta(days=max(interval, 1))
    return found


def needs(session: Session, today: date, percent: int | None = None) -> list[Need]:
    """Return every rodent eater and what it needs over the fortnight."""
    rule = percent if percent is not None else get_settings().prey_percent
    rodents = _rodent_feeders(session)
    kept = set(session.scalars(select(Colony.species_id).where(Colony.active.is_(True))))
    items = {feeder.id: feeders.items_of(session, feeder.id) for feeder in rodents}
    weights = _last_weights(session)
    fed = _last_feeds(session)
    eaters: dict[int, bool] = {}

    found: list[Need] = []
    for animal in session.scalars(
        select(Animal).where(Animal.deleted_at.is_(None)).order_by(Animal.uid)
    ):
        if animal.status in NOT_FED:
            continue
        species = session.get(Species, animal.species_id)
        if species is None:
            continue
        if species.id not in eaters:
            eaters[species.id] = _eats_rodents(session, species)
        if not eaters[species.id]:
            continue
        interval = (
            species.feed_interval_juvenile_days
            if animal.status in YOUNG
            else species.feed_interval_adult_days
        )
        last = fed.get(animal.id)
        # Counted in local days, as the overview and the animal's page count them.
        first = (local_day(last[0]) + timedelta(days=interval)) if last is not None else today
        feeder = _feeder_for(session, last[1] if last else None, rodents, kept)
        weight = weights.get(animal.id)
        item = (
            size_for_weight(items.get(feeder.id, []), weight, rule)
            if feeder is not None and weight is not None
            else None
        )
        found.append(
            Need(
                animal=animal,
                species=species,
                feeder=feeder,
                item=item,
                weight_g=weight,
                interval_days=interval,
                days=_days(first, interval, today, HORIZON_DAYS),
            )
        )
    return found


def _litters(session: Session, feeder: FeederSpecies, today: date) -> list[_Litter]:
    found: list[_Litter] = []
    for colony in session.scalars(
        select(Colony).where(Colony.species_id == feeder.id, Colony.active.is_(True))
    ):
        for entry in feeders.litters_of(session, colony.id, today=today):
            if entry.remaining > 0:
                found.append(
                    _Litter(
                        born=entry.litter.born_date,
                        remaining=entry.remaining,
                        colony_id=colony.id,
                    )
                )
    # Oldest first: the litter about to outgrow a size is the one to feed from.
    return sorted(found, key=lambda litter: litter.born)


def build(session: Session, today: date, percent: int | None = None) -> Plan:
    """Return the plan for the fortnight starting today."""
    rule = percent if percent is not None else get_settings().prey_percent
    wanted = needs(session, today, rule)

    sizes: dict[int, SizePlan] = {}
    stock_by_feeder: dict[int, list[_Litter]] = {}
    items_by_feeder: dict[int, list[FeederItem]] = {}
    for need in wanted:
        if need.feeder is None or need.item is None:
            continue
        if need.feeder.id not in stock_by_feeder:
            stock_by_feeder[need.feeder.id] = _litters(session, need.feeder, today)
            items_by_feeder[need.feeder.id] = feeders.items_of(session, need.feeder.id)
        plan = sizes.setdefault(need.item.id, SizePlan(feeder=need.feeder, item=need.item))
        plan.fortnight += len(need.days)
        plan.week += sum(1 for day in need.days if day < today + timedelta(days=WEEK_DAYS))

    for feeder_id, litters in stock_by_feeder.items():
        items = items_by_feeder[feeder_id]
        for litter in litters:
            now = feeders.size_for_age(items, (today - litter.born).days)
            if now is not None and now.id in sizes:
                sizes[now.id].have += litter.remaining

    # Walk the fortnight day by day, taking each feed from the litter that is
    # of the right size on that day.
    by_day: dict[date, list[Need]] = {}
    for need in wanted:
        if need.item is None or need.feeder is None:
            continue
        for day in need.days:
            by_day.setdefault(day, []).append(need)
    for day in sorted(by_day):
        for need in by_day[day]:
            if need.item is None or need.feeder is None:
                continue
            items = items_by_feeder[need.feeder.id]
            source = next(
                (
                    litter
                    for litter in stock_by_feeder[need.feeder.id]
                    if litter.remaining > 0
                    and (size := feeders.size_for_age(items, (day - litter.born).days)) is not None
                    and size.id == need.item.id
                ),
                None,
            )
            plan = sizes[need.item.id]
            if source is None:
                plan.missing += 1
                if plan.short_on is None:
                    plan.short_on = day
                continue
            source.remaining -= 1

    ordered = sorted(
        sizes.values(), key=lambda size: (size.feeder.code, size.item.sort_order, size.item.id)
    )
    return Plan(today=today, percent=rule, needs=wanted, sizes=ordered)


__all__ = [
    "HORIZON_DAYS",
    "Need",
    "Plan",
    "SizePlan",
    "build",
    "needs",
    "size_for_weight",
]
