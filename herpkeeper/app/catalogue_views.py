"""What the parts of the catalogue show that no single record holds.

The catalogue is five parts: the kept species, the feeder animals, the plants,
the substrates and the food. Each has a list and a card. A card gathers what is
written down elsewhere - a feeder's colonies and stock, which species rate a
substrate and where it lies, which species eat a food group - so that a keeper
looking at one thing sees everything the add-on knows about it in one place.
Nothing here is stored: every figure is worked out from the records each time.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Final

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import feeders, plants
from app.enums import DietRole, FoodGroup, SubstrateRating
from app.i18n import collation_key, get_language, local_text
from app.models import (
    Cabinet,
    Colony,
    Compartment,
    Enclosure,
    FeederSpecies,
    MaintenanceItem,
    Plant,
    Rack,
    Species,
    SpeciesDiet,
    SpeciesSubstrate,
    Substrate,
)
from app.species import feeder_care_of, feeder_lines_of, kept_counts, sorted_by_name

ROLES: Final[tuple[DietRole, ...]] = tuple(DietRole)
RATINGS: Final[tuple[SubstrateRating, ...]] = tuple(SubstrateRating)


def _by_name(rows: list[Species]) -> list[Species]:
    return sorted(rows, key=lambda row: collation_key(local_text(row.name_i18n)))


@dataclass(frozen=True)
class Eaters:
    """The species whose menu names one food group, by how much of it they eat."""

    roles: dict[DietRole, list[Species]]
    # Species with no menu at all are offered everything, this group included.
    unwritten: list[Species]

    @property
    def any(self) -> bool:
        """Whether any menu says anything about the group."""
        return any(self.roles.values())

    def of(self, role: DietRole) -> list[Species]:
        """Return the species that eat the group this much, by name."""
        return self.roles.get(role, [])


Menus = dict[FoodGroup, dict[DietRole, list[Species]]]


def _menus(session: Session) -> tuple[Menus, list[Species]]:
    """Return every menu line by group and role, and the species with no menu."""
    rows = session.execute(select(SpeciesDiet, Species).join(Species)).all()
    by_group: Menus = {}
    written: set[int] = set()
    for line, species in rows:
        by_group.setdefault(line.food_group, {}).setdefault(line.role, []).append(species)
        written.add(species.id)
    for roles in by_group.values():
        for role, members in roles.items():
            roles[role] = _by_name(members)
    unwritten = _by_name([row for row in session.scalars(select(Species)) if row.id not in written])
    return by_group, unwritten


def eaters_of(session: Session, group: FoodGroup) -> Eaters:
    """Return which species eat one food group, and how much of it."""
    by_group, unwritten = _menus(session)
    return Eaters(roles=by_group.get(group, {}), unwritten=unwritten)


# Feeder animals ------------------------------------------------------------


@dataclass(frozen=True)
class FeederSummary:
    """One feeder species in the list of feeder animals."""

    species: FeederSpecies
    stock: feeders.SpeciesStock
    colonies: int

    @property
    def removable(self) -> bool:
        """Whether taking it away would lose nothing."""
        return self.colonies == 0


def feeder_summaries(session: Session, today: date | None = None) -> list[FeederSummary]:
    """Return every feeder species with its stock and how many colonies keep it."""
    counts = dict(
        session.execute(select(Colony.species_id, func.count()).group_by(Colony.species_id)).all()
    )
    rows: list[FeederSpecies] = sorted_by_name(list(session.scalars(select(FeederSpecies))))
    return [
        FeederSummary(
            species=row,
            stock=feeders.stock_of(session, row, None, today),
            colonies=counts.get(row.id, 0),
        )
        for row in rows
    ]


@dataclass(frozen=True)
class FeederShelf:
    """The feeder species of one food group, as the list shows them together."""

    group: FoodGroup | None
    summaries: list[FeederSummary]


def feeder_shelves(summaries: list[FeederSummary]) -> list[FeederShelf]:
    """Group the feeder list by what the feeders are to the animals eating them.

    Rodents first, then the hard-bodied insects, then the larvae and worms, in
    the order the food groups are written; a feeder nobody has placed in a
    group comes last, on a shelf of its own.
    """
    shelves = [
        FeederShelf(
            group=group, summaries=[row for row in summaries if row.species.food_group is group]
        )
        for group in FoodGroup
    ]
    shelves.append(
        FeederShelf(
            group=None, summaries=[row for row in summaries if row.species.food_group is None]
        )
    )
    return [shelf for shelf in shelves if shelf.summaries]


@dataclass(frozen=True)
class NutritionRow:
    """One line of what 100 g of a feeder holds: a key and its range."""

    key: str
    low: float
    high: float


# The order the nutrition table reads in, and the unit of each line.
NUTRITION_UNITS: Final[tuple[tuple[str, str], ...]] = (
    ("moisture_pct", "%"),
    ("protein_pct", "%"),
    ("fat_pct", "%"),
    ("ca_mg", "mg"),
    ("p_mg", "mg"),
)


def nutrition_rows(nutrition: dict[str, Any] | None) -> list[NutritionRow]:
    """Return the ranges of a feeder's nutrition that are written down, in order."""
    rows: list[NutritionRow] = []
    for key, _unit in NUTRITION_UNITS:
        span = (nutrition or {}).get(key)
        if isinstance(span, list) and len(span) == 2:
            rows.append(NutritionRow(key=key, low=float(span[0]), high=float(span[1])))
    return rows


@dataclass(frozen=True)
class FeederCard:
    """Everything the add-on knows about one feeder species."""

    species: FeederSpecies
    stock: feeders.SpeciesStock
    colonies: list[Colony]
    eaters: Eaters
    kept: dict[int, int]
    care: list[tuple[str, str]] = field(default_factory=list)
    tips: list[str] = field(default_factory=list)
    cautions: list[str] = field(default_factory=list)
    nutrition: list[NutritionRow] = field(default_factory=list)

    @property
    def removable(self) -> bool:
        """Whether taking it away would lose nothing."""
        return not self.colonies


def feeder_card(session: Session, species: FeederSpecies, today: date | None = None) -> FeederCard:
    """Gather the card of one feeder species."""
    colonies = list(
        session.scalars(
            select(Colony)
            .where(Colony.species_id == species.id)
            .order_by(Colony.active.desc(), Colony.name)
        )
    )
    return FeederCard(
        species=species,
        stock=feeders.stock_of(session, species, None, today),
        colonies=colonies,
        eaters=eaters_of(session, species.food_group),
        kept=kept_counts(session),
        care=feeder_care_of(species, get_language()),
        tips=feeder_lines_of(species.tips_i18n, get_language()),
        cautions=feeder_lines_of(species.cautions_i18n, get_language()),
        nutrition=nutrition_rows(species.nutrition),
    )


# Substrates ----------------------------------------------------------------


@dataclass(frozen=True)
class SubstrateSummary:
    """One substrate in the list, with how the species rate it."""

    substrate: Substrate
    ratings: dict[SubstrateRating, int]
    used: int

    @property
    def rated(self) -> int:
        """How many species carry a rating of their own for it."""
        return sum(self.ratings.values())

    @property
    def removable(self) -> bool:
        """Whether taking it away would lose nothing a keeper wrote or uses."""
        return self.used == 0


def substrate_summaries(session: Session) -> list[SubstrateSummary]:
    """Return every substrate with its ratings counted and where it lies."""
    counted: dict[int, Counter[SubstrateRating]] = {}
    for substrate_id, rating in session.execute(
        select(SpeciesSubstrate.substrate_id, SpeciesSubstrate.rating)
    ).all():
        counted.setdefault(substrate_id, Counter())[rating] += 1
    used = dict(
        session.execute(
            select(MaintenanceItem.substrate_id, func.count())
            .where(MaintenanceItem.substrate_id.is_not(None))
            .group_by(MaintenanceItem.substrate_id)
        ).all()
    )
    rows = sorted(
        session.scalars(select(Substrate)),
        key=lambda row: collation_key(local_text(row.name_i18n)),
    )
    return [
        SubstrateSummary(
            substrate=row,
            ratings={rating: counted.get(row.id, Counter())[rating] for rating in RATINGS},
            used=used.get(row.id, 0),
        )
        for row in rows
    ]


@dataclass(frozen=True)
class RatedSpecies:
    """What one species makes of a substrate."""

    species: Species
    rating: SubstrateRating
    note_i18n: dict[str, str] | None
    # Taken from the substrate's own verdict for every species, not written
    # for this one.
    general: bool


@dataclass(frozen=True)
class PlaceUse:
    """A place a substrate lies in, and the page that shows it."""

    name: str
    route: str
    params: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class SubstrateCard:
    """Everything the add-on knows about one substrate."""

    substrate: Substrate
    rated: dict[SubstrateRating, list[RatedSpecies]]
    unrated: list[Species]
    places: list[PlaceUse]
    # Parts made of it, which is what keeps it from being taken away.
    used: int

    @property
    def removable(self) -> bool:
        """Whether taking it away would leave a part pointing at nothing."""
        return self.used == 0

    def of(self, rating: SubstrateRating) -> list[RatedSpecies]:
        """Return the species that rate it so, by name."""
        return self.rated.get(rating, [])


def _place_of(session: Session, item: MaintenanceItem) -> PlaceUse | None:
    """Return the place a part belongs to, as a name and a page."""
    if item.enclosure_id is not None:
        enclosure = session.get(Enclosure, item.enclosure_id)
        if enclosure is not None:
            return PlaceUse(enclosure.name, "housing_enclosure", {"enclosure_id": enclosure.id})
    if item.compartment_id is not None:
        compartment = session.get(Compartment, item.compartment_id)
        if compartment is not None:
            if compartment.enclosure_id is not None:
                enclosure = session.get(Enclosure, compartment.enclosure_id)
                if enclosure is not None:
                    return PlaceUse(
                        enclosure.name, "housing_enclosure", {"enclosure_id": enclosure.id}
                    )
            cabinet = session.get(Cabinet, compartment.cabinet_id)
            if cabinet is not None:
                name = cabinet.name
                if compartment.label:
                    name = f"{name} · {compartment.label}"
                return PlaceUse(name, "housing_cabinet", {"cabinet_id": cabinet.id})
    if item.cabinet_id is not None:
        cabinet = session.get(Cabinet, item.cabinet_id)
        if cabinet is not None:
            return PlaceUse(cabinet.name, "housing_cabinet", {"cabinet_id": cabinet.id})
    if item.rack_id is not None:
        rack = session.get(Rack, item.rack_id)
        if rack is not None:
            return PlaceUse(rack.name, "housing_rack", {"rack_id": rack.id})
    return None


def substrate_card(session: Session, substrate: Substrate) -> SubstrateCard:
    """Gather the card of one substrate: who rates it how, and where it lies."""
    lines = {
        line.species_id: line
        for line in session.scalars(
            select(SpeciesSubstrate).where(SpeciesSubstrate.substrate_id == substrate.id)
        )
    }
    rated: dict[SubstrateRating, list[RatedSpecies]] = {}
    unrated: list[Species] = []
    for species in _by_name(list(session.scalars(select(Species)))):
        line = lines.get(species.id)
        if line is not None:
            rated.setdefault(line.rating, []).append(
                RatedSpecies(species, line.rating, line.note_i18n, general=False)
            )
        elif substrate.default_rating is not None:
            rated.setdefault(substrate.default_rating, []).append(
                RatedSpecies(species, substrate.default_rating, None, general=True)
            )
        else:
            unrated.append(species)

    items = list(
        session.scalars(
            select(MaintenanceItem)
            .where(MaintenanceItem.substrate_id == substrate.id)
            .order_by(MaintenanceItem.id)
        )
    )
    places: list[PlaceUse] = []
    for item in items:
        place = _place_of(session, item)
        if place is not None and place not in places:
            places.append(place)
    places.sort(key=lambda place: collation_key(place.name))
    return SubstrateCard(
        substrate=substrate, rated=rated, unrated=unrated, places=places, used=len(items)
    )


# Food ----------------------------------------------------------------------


@dataclass(frozen=True)
class FoodShelf:
    """One food group: who eats it, and what of it the add-on knows."""

    group: FoodGroup
    roles: dict[DietRole, list[Species]]
    feeders: list[FeederSpecies]
    plants: int

    @property
    def eaten(self) -> bool:
        """Whether any menu has it as food, at any amount but never."""
        return any(self.roles.get(role) for role in ROLES if role is not DietRole.NEVER)

    def of(self, role: DietRole) -> list[Species]:
        """Return the species that eat the group this much, by name."""
        return self.roles.get(role, [])


@dataclass(frozen=True)
class FoodOverview:
    """Every food group, and the species no menu has been written for."""

    shelves: list[FoodShelf]
    unwritten: list[Species]


def food_overview(session: Session) -> FoodOverview:
    """Return every food group with who eats it, its feeders and its plants."""
    by_group, unwritten = _menus(session)
    feeder_rows: list[FeederSpecies] = sorted_by_name(list(session.scalars(select(FeederSpecies))))
    plant_counts = Counter(
        plant.food_group for plant in session.scalars(select(Plant)) if not plant.toxic
    )
    return FoodOverview(
        shelves=[
            FoodShelf(
                group=group,
                roles=by_group.get(group, {}),
                feeders=[row for row in feeder_rows if row.food_group is group],
                plants=plant_counts.get(group, 0),
            )
            for group in FoodGroup
        ],
        unwritten=unwritten,
    )


def plant_groups() -> frozenset[FoodGroup]:
    """Return the food groups the plants page has a shelf for."""
    return frozenset(plants.PLANT_GROUPS)


__all__ = [
    "NUTRITION_UNITS",
    "RATINGS",
    "ROLES",
    "Eaters",
    "FeederCard",
    "FeederShelf",
    "FeederSummary",
    "FoodOverview",
    "FoodShelf",
    "NutritionRow",
    "PlaceUse",
    "RatedSpecies",
    "SubstrateCard",
    "SubstrateSummary",
    "eaters_of",
    "feeder_card",
    "feeder_shelves",
    "feeder_summaries",
    "food_overview",
    "plant_groups",
    "substrate_card",
    "substrate_summaries",
]
