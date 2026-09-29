"""Summaries: a species on one sheet, and the care of one animal on its page.

The species' card is long because it carries everything with its sources. A
keeper standing at the terrarium wants a sheet: how warm, how big a floor,
what it eats and how often, what goes on the food, what the floor is made of
and what never to give it. The summary is that sheet, made from the same
rows as the card and nothing else, so the two never disagree.

*An animal's summary is the species' sheet read for that animal.* A juvenile
is fed on the juvenile interval and dusted as the sources say for the
young; a breeding female gets the advice for breeding females where the
sources give one. Its place is judged the way the place's own page judges
it: big enough or not, and what its substrate is to this species.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import diet, mixes, placement, substrates, supplement_cards
from app.enums import (
    AnimalStatus,
    DietRole,
    FoodGroup,
    MaintenanceKind,
    Sex,
    SubstrateRating,
    SupplementAdvice,
    SupplementTopic,
)
from app.models import (
    Animal,
    ClimateTarget,
    Enclosure,
    HousingRule,
    MaintenanceItem,
    Species,
    SpeciesDiet,
    SpeciesSupplement,
    Substrate,
    SupplementProduct,
)
from app.overview import YOUNG, interval_for
from app.species import climate_of, rules_of

# The advice a keeper acts on: "not needed" is left off an animal's sheet.
ACTED_ON: Final[frozenset[SupplementAdvice]] = frozenset(
    {SupplementAdvice.GIVE, SupplementAdvice.DEPENDS}
)


@dataclass(frozen=True)
class DietRow:
    """The food groups one role holds, with their notes."""

    role: DietRole
    lines: list[SpeciesDiet]

    @property
    def groups(self) -> list[FoodGroup]:
        """The groups in the row, in the order of the menu."""
        return [line.food_group for line in self.lines]


def _diet_rows(session: Session, species: Species) -> list[DietRow]:
    lines = diet.diet_of(session, species)
    return [
        DietRow(role, [line for line in lines if line.role is role])
        for role in DietRole
        if any(line.role is role for line in lines)
    ]


@dataclass(frozen=True)
class Floor:
    """What a species' floor is: the layer as a whole and the single substrates."""

    layer: mixes.SpeciesLayer | None
    recommended: list[Substrate]
    never: list[Substrate]


def _floor(session: Session, species: Species) -> Floor:
    verdicts = substrates.verdicts(session, species)
    return Floor(
        layer=mixes.layer_of(session, species),
        recommended=[v.substrate for v in verdicts if v.rating is SubstrateRating.RECOMMENDED],
        never=[v.substrate for v in verdicts if v.rating is SubstrateRating.NEVER],
    )


@dataclass(frozen=True)
class SpeciesSummary:
    """A species on one sheet."""

    species: Species
    climate: list[ClimateTarget]
    rules: list[HousingRule]
    diet: list[DietRow]
    supplements: list[SpeciesSupplement]
    products: dict[SupplementTopic, list[SupplementProduct]]
    floor: Floor

    @property
    def never_fed(self) -> list[SpeciesDiet]:
        """The food a keeper might reach for that the species must not have."""
        return [line for row in self.diet if row.role is DietRole.NEVER for line in row.lines]


def species_summary(session: Session, species: Species) -> SpeciesSummary:
    """Gather the sheet of one species from the rows its card shows."""
    return SpeciesSummary(
        species=species,
        climate=climate_of(session, species),
        rules=rules_of(session, species),
        diet=_diet_rows(session, species),
        supplements=list(
            session.scalars(
                select(SpeciesSupplement).where(SpeciesSupplement.species_id == species.id)
            )
        ),
        products=supplement_cards.for_species(session, species),
        floor=_floor(session, species),
    )


# One animal


@dataclass(frozen=True)
class Dose:
    """What one animal is given of one supplement, for its stage of life."""

    line: SpeciesSupplement
    # How often, in the reader's languages, for this animal's stage: the
    # young's for a juvenile, the breeding female's for one, the adult's
    # otherwise - or the adult's where the sources give nothing more exact.
    often_i18n: dict[str, str] | None
    products: list[SupplementProduct]


@dataclass(frozen=True)
class Target:
    """A climate target and whether it is the place's own rather than the species'."""

    target: ClimateTarget
    own: bool


@dataclass(frozen=True)
class SubstrateHere:
    """A substrate lying in the animal's place and what its species makes of it."""

    substrate: Substrate
    rating: SubstrateRating | None


@dataclass(frozen=True)
class AnimalSummary:
    """The care of one animal, read from its species for its stage and its place."""

    animal: Animal
    species: Species
    stage: str
    interval_days: int
    diet: list[DietRow]
    doses: list[Dose]
    climate: list[Target]
    place: Enclosure | None
    fit: placement.Verdict | None
    substrates_here: list[SubstrateHere]
    floor: Floor

    @property
    def young(self) -> bool:
        """Whether it is fed and dusted as a juvenile."""
        return self.stage == STAGE_YOUNG

    @property
    def wrong_floor(self) -> list[SubstrateHere]:
        """The substrates in its place its species must never be kept on."""
        return [here for here in self.substrates_here if here.rating is SubstrateRating.NEVER]


STAGE_YOUNG: Final[str] = "young"
STAGE_ADULT: Final[str] = "adult"
STAGE_BREEDING: Final[str] = "breeding"


def stage_of(animal: Animal) -> str:
    """Return the stage the sources' advice is read for: young, breeding female, adult."""
    if animal.status in YOUNG:
        return STAGE_YOUNG
    if animal.status is AnimalStatus.BREEDING and animal.sex is Sex.FEMALE:
        return STAGE_BREEDING
    return STAGE_ADULT


def _often(line: SpeciesSupplement, stage: str) -> dict[str, str] | None:
    if stage == STAGE_YOUNG:
        return line.young_i18n or line.adult_i18n
    if stage == STAGE_BREEDING:
        return line.breeding_i18n or line.adult_i18n
    return line.adult_i18n


def _climate(session: Session, species: Species, place: Enclosure | None) -> list[Target]:
    """The species' targets, with the place's own in place of those of the same role."""
    own = (
        list(session.scalars(select(ClimateTarget).where(ClimateTarget.enclosure_id == place.id)))
        if place is not None
        else []
    )
    replaced = {target.role for target in own}
    found = [
        Target(target, own=False)
        for target in climate_of(session, species)
        if target.role not in replaced
    ]
    found.extend(Target(target, own=True) for target in own)
    return found


def _substrates_here(
    session: Session, species: Species, place: Enclosure | None
) -> list[SubstrateHere]:
    if place is None:
        return []
    found: list[SubstrateHere] = []
    for item in session.scalars(
        select(MaintenanceItem).where(
            MaintenanceItem.enclosure_id == place.id,
            MaintenanceItem.kind == MaintenanceKind.SUBSTRATE,
            MaintenanceItem.substrate_id.is_not(None),
        )
    ):
        substrate = session.get(Substrate, item.substrate_id)
        if substrate is not None:
            verdict = substrates.verdict_on(session, species.id, substrate)
            found.append(SubstrateHere(substrate, verdict.rating))
    return found


def animal_summary(session: Session, animal: Animal, species: Species) -> AnimalSummary:
    """Read the species' sheet for one animal: its stage, its place, its floor."""
    stage = stage_of(animal)
    place = session.get(Enclosure, animal.enclosure_id) if animal.enclosure_id else None
    products = supplement_cards.for_species(session, species)
    doses = [
        Dose(line, _often(line, stage), products.get(line.topic, []))
        for line in session.scalars(
            select(SpeciesSupplement).where(SpeciesSupplement.species_id == species.id)
        )
        if line.advice in ACTED_ON
    ]
    doses.sort(key=lambda dose: list(SupplementTopic).index(dose.line.topic))
    return AnimalSummary(
        animal=animal,
        species=species,
        stage=stage,
        interval_days=interval_for(animal, species),
        diet=_diet_rows(session, species),
        doses=doses,
        climate=_climate(session, species, place),
        place=place,
        fit=placement.judge(session, animal, place) if place is not None else None,
        substrates_here=_substrates_here(session, species, place),
        floor=_floor(session, species),
    )


__all__ = [
    "ACTED_ON",
    "STAGE_ADULT",
    "STAGE_BREEDING",
    "STAGE_YOUNG",
    "AnimalSummary",
    "DietRow",
    "Dose",
    "Floor",
    "SpeciesSummary",
    "SubstrateHere",
    "Target",
    "animal_summary",
    "species_summary",
    "stage_of",
]
