"""The catalogue: what the add-on knows about a species, and who may change it.

Until now a kept species was three shipped rows in a file. Anyone keeping a
corn snake, a leopard gecko or a Hermann's tortoise - which is most keepers -
could not use the add-on at all, because there was no way to add the species
they keep. That is a larger obstacle to publishing this than the container
registry.

So a species is now a record a keeper can write, and the shipped ones are a
starting point rather than the whole list. A row the keeper writes, or a
shipped row they edit, stops being the seed's: `customised` is set the moment
anything is saved from a screen, and `seeding.theirs` reads it.

What the catalogue holds is deliberately split. Numbers that a screen reasons
about - the feeding interval, the size bands, the climate targets - live in
columns and tables of their own. Everything a keeper only reads lives in
`care_i18n`, one document per species, because which sections a tortoise needs
are not the ones a centipede needs and sixteen mostly-empty columns would say
otherwise.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Final

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.enums import (
    AnimalStatus,
    CitesAppendix,
    EntityRole,
    EuAnnex,
    RecordSource,
    Season,
    SpeciesGroup,
)
from app.i18n import collation_key, local_text
from app.models import (
    Animal,
    ClimateTarget,
    Colony,
    FeederItem,
    FeederSpecies,
    Gene,
    HousingRule,
    Species,
    SpeciesBedding,
    SpeciesDiet,
    SpeciesPlant,
    SpeciesSubstrate,
    SpeciesSupplement,
)
from app.seeding import DISMISSED_FEEDER, DISMISSED_SPECIES, FEEDER_CARE_SECTIONS, dismiss

# The order the care sheet reads in: what it is, where it lives, what it needs,
# what it eats, what it stands on, how it is handled, what goes wrong, and how
# it is bred. A section the species has nothing to say about is simply absent.
CARE_SECTIONS: Final[tuple[str, ...]] = (
    "overview",
    "housing",
    "climate",
    "diet",
    "substrate",
    "handling",
    "health",
    "breeding",
)

# A listing that is not on CITES and not in an annex has nothing to say about
# itself, and a line saying so on every card is noise.
UNLISTED: Final[tuple[CitesAppendix, EuAnnex]] = (CitesAppendix.NONE, EuAnnex.NONE)


@dataclass(frozen=True)
class Entry:
    """One species in the catalogue listing, with what it is being used for."""

    species: Species
    animals: int
    genes: int

    @property
    def removable(self) -> bool:
        """Whether taking it away would lose nothing.

        An animal is only ever archived, never deleted, so a species with any
        animal behind it - archived ones included - still has records pointing
        at it. The genes are the keeper's own work as much as the seed's.
        """
        return self.animals == 0 and self.genes == 0


@dataclass(frozen=True)
class FeederEntry:
    """One feeder species in the catalogue listing."""

    species: FeederSpecies
    colonies: int
    sizes: int

    @property
    def removable(self) -> bool:
        """Whether taking it away would lose nothing."""
        return self.colonies == 0


def sorted_by_name(rows: list[Species] | list[FeederSpecies]) -> list:  # type: ignore[type-arg]
    """Return the rows in the order the reader's own language puts them in.

    Sorting in the database would sort by code, which is latin, and a Czech
    keeper looking for the corn snake looks under U for užovka rather than
    under P for Pantherophis - and for the chameleon under Ch, after the boa.
    """
    return sorted(rows, key=lambda row: collation_key(local_text(row.name_i18n)))


def listing(session: Session, group: SpeciesGroup | None = None) -> list[Entry]:
    """Return every kept species with the counts that decide what may be done."""
    statement = select(Species)
    if group is not None:
        statement = statement.where(Species.group == group)
    rows = sorted_by_name(list(session.scalars(statement)))

    animals = dict(
        session.execute(select(Animal.species_id, func.count()).group_by(Animal.species_id)).all()
    )
    genes = dict(
        session.execute(select(Gene.species_id, func.count()).group_by(Gene.species_id)).all()
    )
    return [
        Entry(species=row, animals=animals.get(row.id, 0), genes=genes.get(row.id, 0))
        for row in rows
    ]


def feeder_listing(session: Session) -> list[FeederEntry]:
    """Return every feeder species with the counts that decide what may be done."""
    rows = sorted_by_name(list(session.scalars(select(FeederSpecies))))
    colonies = dict(
        session.execute(select(Colony.species_id, func.count()).group_by(Colony.species_id)).all()
    )
    sizes = dict(
        session.execute(
            select(FeederItem.species_id, func.count()).group_by(FeederItem.species_id)
        ).all()
    )
    return [
        FeederEntry(species=row, colonies=colonies.get(row.id, 0), sizes=sizes.get(row.id, 0))
        for row in rows
    ]


def by_code(session: Session, code: str) -> Species | None:
    """Return one kept species by its code."""
    return session.scalar(select(Species).where(Species.code == code))


def entry_of(session: Session, species: Species) -> Entry:
    """Return one species with its counts, without listing the rest."""
    animals = session.scalar(
        select(func.count()).select_from(Animal).where(Animal.species_id == species.id)
    )
    genes = session.scalar(
        select(func.count()).select_from(Gene).where(Gene.species_id == species.id)
    )
    return Entry(species=species, animals=animals or 0, genes=genes or 0)


def feeder_entry_of(session: Session, species: FeederSpecies) -> FeederEntry:
    """Return one feeder species with its counts."""
    colonies = session.scalar(
        select(func.count()).select_from(Colony).where(Colony.species_id == species.id)
    )
    sizes = session.scalar(
        select(func.count()).select_from(FeederItem).where(FeederItem.species_id == species.id)
    )
    return FeederEntry(species=species, colonies=colonies or 0, sizes=sizes or 0)


def mark_customised(row: Species | FeederSpecies) -> None:
    """Note that the keeper has taken this row over from the seed.

    Called on every save from a screen, including a save that changes nothing,
    because a keeper who opened the form and pressed save has looked at the
    values and decided they are right - and the next restart must not argue.
    """
    row.customised = True


def delete(session: Session, species: Species) -> bool:
    """Take a species away, but only while nothing points at it.

    A shipped species is remembered as taken away, or the seed would put it
    back at the next start along with everything the files say about it.
    """
    if not entry_of(session, species).removable:
        return False
    for target in session.scalars(
        select(ClimateTarget).where(ClimateTarget.species_id == species.id)
    ):
        session.delete(target)
    for rule in session.scalars(select(HousingRule).where(HousingRule.species_id == species.id)):
        session.delete(rule)
    for line in session.scalars(select(SpeciesDiet).where(SpeciesDiet.species_id == species.id)):
        session.delete(line)
    for rating in session.scalars(
        select(SpeciesSubstrate).where(SpeciesSubstrate.species_id == species.id)
    ):
        session.delete(rating)
    for verdict in session.scalars(
        select(SpeciesPlant).where(SpeciesPlant.species_id == species.id)
    ):
        session.delete(verdict)
    for advice in session.scalars(
        select(SpeciesSupplement).where(SpeciesSupplement.species_id == species.id)
    ):
        session.delete(advice)
    for bedding in session.scalars(
        select(SpeciesBedding).where(SpeciesBedding.species_id == species.id)
    ):
        session.delete(bedding)
    # The lines above name the species only by a column, with no relationship
    # for the unit of work to order by, so they go first in a flush of their own.
    session.flush()
    if species.source is RecordSource.BUILTIN:
        dismiss(session, DISMISSED_SPECIES, species.code)
    session.delete(species)
    session.flush()
    return True


def delete_feeder(session: Session, species: FeederSpecies) -> bool:
    """Take a feeder species away, but only while no colony keeps it.

    The sizes go with it. A size with no species is a line on the stock screen
    nothing can ever put a number against. A shipped one is remembered as taken
    away, for the reason a shipped species is.
    """
    if not feeder_entry_of(session, species).removable:
        return False
    for item in session.scalars(select(FeederItem).where(FeederItem.species_id == species.id)):
        session.delete(item)
    if species.source is RecordSource.BUILTIN:
        dismiss(session, DISMISSED_FEEDER, species.code)
    session.delete(species)
    session.flush()
    return True


def climate_of(session: Session, species: Species) -> list[ClimateTarget]:
    """Return what this species is supposed to read, the whole year first.

    Sorted in the order the enumerations are written in rather than by their
    stored values, which are words: alphabetically, `cooling` comes before
    `year_round` and a tortoise's card opened on its winter.
    """
    seasons = list(Season)
    roles = list(EntityRole)
    targets = session.scalars(
        select(ClimateTarget).where(
            ClimateTarget.species_id == species.id, ClimateTarget.enclosure_id.is_(None)
        )
    )
    return sorted(targets, key=lambda one: (seasons.index(one.season), roles.index(one.role)))


def rules_of(session: Session, species: Species) -> list[HousingRule]:
    """Return the floor a species wants, smallest band first."""
    rules = list(session.scalars(select(HousingRule).where(HousingRule.species_id == species.id)))
    # A band with no lower weight is the smallest: it covers everything up to
    # its own upper end, so it sorts before a band that starts at 300 g.
    return sorted(rules, key=lambda rule: (rule.weight_from_g or 0, rule.length_from_mm or 0))


def care_of(species: Species, language: str) -> list[tuple[str, str]]:
    """Return the care sheet in the reader's language, in reading order.

    A species whose sheet was written in one language only is shown in that one
    rather than not at all: a keeper who reads Czech and is handed an English
    paragraph has learned something, and an empty card has told them nothing.
    """
    document = species.care_i18n or {}
    written = document.get(language) or {}
    fallback: dict[str, str] = {}
    for other, sections in document.items():
        if other != language and isinstance(sections, dict):
            fallback = {**sections, **fallback}
    return [
        (name, written.get(name) or fallback.get(name, ""))
        for name in CARE_SECTIONS
        if written.get(name) or fallback.get(name)
    ]


def feeder_care_of(feeder: FeederSpecies, language: str) -> list[tuple[str, str]]:
    """Return a feeder's card texts in the reader's language, in reading order.

    Falls back to the other language section by section, for the reason a
    species' care sheet does.
    """
    document = feeder.care_i18n or {}
    written = document.get(language) or {}
    fallback: dict[str, str] = {}
    for other, sections in document.items():
        if other != language and isinstance(sections, dict):
            fallback = {**sections, **fallback}
    return [
        (name, written.get(name) or fallback.get(name, ""))
        for name in FEEDER_CARE_SECTIONS
        if written.get(name) or fallback.get(name)
    ]


def feeder_lines_of(lines_i18n: dict[str, list[str]] | None, language: str) -> list[str]:
    """Return a feeder's tips or cautions in the reader's language, or in the other one."""
    document = lines_i18n or {}
    if document.get(language):
        return list(document[language])
    return next((list(lines) for lines in document.values() if lines), [])


def listed(species: Species) -> bool:
    """Whether the species is on CITES or in an annex at all."""
    return (species.cites, species.eu_annex) != UNLISTED


def shipped(species: Species | FeederSpecies) -> bool:
    """Whether the row is still the one the add-on ships."""
    return species.source is RecordSource.BUILTIN and not species.customised


def kept_counts(session: Session) -> dict[int, int]:
    """Return how many animals of each species are in the collection now.

    Sold, dead and removed animals are records, not animals kept; a species
    with only those is not one the keeper keeps.
    """
    statement = (
        select(Animal.species_id, func.count())
        .where(
            Animal.deleted_at.is_(None),
            Animal.status.not_in([AnimalStatus.SOLD, AnimalStatus.DECEASED]),
        )
        .group_by(Animal.species_id)
    )
    return dict(session.execute(statement).all())


def _folded(text: str) -> str:
    """Return text without case or accents, so želva is found by typing zelva."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def matches(species: Species, query: str) -> bool:
    """Whether a search finds this species by any of its names or its code."""
    wanted = _folded(query.strip())
    if not wanted:
        return True
    names = [species.latin or "", species.code or "", *(species.name_i18n or {}).values()]
    return any(wanted in _folded(name) for name in names)


__all__ = [
    "CARE_SECTIONS",
    "Entry",
    "FeederEntry",
    "by_code",
    "care_of",
    "climate_of",
    "delete",
    "delete_feeder",
    "entry_of",
    "feeder_care_of",
    "feeder_entry_of",
    "feeder_lines_of",
    "feeder_listing",
    "kept_counts",
    "listed",
    "listing",
    "mark_customised",
    "matches",
    "rules_of",
    "shipped",
    "sorted_by_name",
]
