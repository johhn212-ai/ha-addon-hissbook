"""Reading and writing animals: filters, identifiers, genetics, soft delete."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

from sqlalchemy import Select, delete, func, select
from sqlalchemy.orm import Session

from app.enums import AnimalStatus, Sex, SpeciesGroup
from app.forms import AnimalForm
from app.models import Animal, AnimalGene, Enclosure, Gene, GeneLine, Species
from app.morphs import CarriedGene, compose_morph_name, load_naming

UID_PATTERN: Final[re.Pattern[str]] = re.compile(r"^(?P<prefix>[A-Z]+)-(?P<number>\d+)$")
UID_DIGITS: Final[int] = 4


@dataclass(frozen=True)
class AnimalFilters:
    """What the list is narrowed by."""

    species_id: int | None = None
    status: AnimalStatus | None = None
    sex: Sex | None = None
    enclosure_id: int | None = None
    search: str | None = None
    group: SpeciesGroup | None = None

    @property
    def active(self) -> bool:
        """Whether any filter is set."""
        return any(
            value is not None
            for value in (
                self.species_id,
                self.status,
                self.sex,
                self.enclosure_id,
                self.search,
                self.group,
            )
        )


@dataclass(frozen=True)
class AnimalRow:
    """One animal as the list and the cards show it."""

    animal: Animal
    species: Species
    enclosure: Enclosure | None
    morph: str


def next_uid(session: Session, species: Species) -> str:
    """Return the next free identifier for a species, such as PR-0007."""
    prefix = species.uid_prefix
    highest = 0
    statement = select(Animal.uid).where(Animal.uid.startswith(f"{prefix}-"))
    for uid in session.scalars(statement):
        match = UID_PATTERN.match(uid)
        if match and match.group("prefix") == prefix:
            highest = max(highest, int(match.group("number")))
    return f"{prefix}-{highest + 1:0{UID_DIGITS}d}"


def _visible(statement: Select[tuple[Animal]]) -> Select[tuple[Animal]]:
    return statement.where(Animal.deleted_at.is_(None))


def carried_genes(session: Session, animal_ids: list[int]) -> dict[int, list[CarriedGene]]:
    """Return the genes carried by each of the given animals."""
    if not animal_ids:
        return {}
    statement = (
        select(AnimalGene, Gene, GeneLine)
        .join(Gene, Gene.id == AnimalGene.gene_id)
        .outerjoin(GeneLine, GeneLine.id == AnimalGene.line_id)
        .where(AnimalGene.animal_id.in_(animal_ids))
    )
    carried: dict[int, list[CarriedGene]] = {animal_id: [] for animal_id in animal_ids}
    for animal_gene, gene, line in session.execute(statement):
        carried[animal_gene.animal_id].append(CarriedGene.of(gene, animal_gene, line))
    return carried


def morph_names(session: Session, animal_ids: list[int]) -> dict[int, str]:
    """Return the readable morph name of each of the given animals."""
    naming = load_naming(session)
    return {
        animal_id: compose_morph_name(entries, naming)
        for animal_id, entries in carried_genes(session, animal_ids).items()
    }


def list_animals(session: Session, filters: AnimalFilters) -> list[AnimalRow]:
    """Return the animals matching the filters, newest identifier first."""
    statement = _visible(select(Animal))
    if filters.species_id is not None:
        statement = statement.where(Animal.species_id == filters.species_id)
    if filters.status is not None:
        statement = statement.where(Animal.status == filters.status)
    if filters.sex is not None:
        statement = statement.where(Animal.sex == filters.sex)
    if filters.enclosure_id is not None:
        statement = statement.where(Animal.enclosure_id == filters.enclosure_id)
    if filters.group is not None:
        statement = statement.where(
            Animal.species_id.in_(select(Species.id).where(Species.group == filters.group))
        )
    animals = list(session.scalars(statement.order_by(Animal.uid)))
    if filters.search and filters.search.strip():
        # Matched here rather than with LIKE: SQLite folds the case of ASCII
        # letters only, so "šárka" would miss Šárka, and a % or _ typed into
        # the box would match anything.
        needle = filters.search.strip().casefold()
        animals = [
            animal
            for animal in animals
            if needle in animal.uid.casefold() or needle in (animal.name or "").casefold()
        ]
    morphs = morph_names(session, [animal.id for animal in animals])
    species = {item.id: item for item in session.scalars(select(Species))}
    enclosures = {item.id: item for item in session.scalars(select(Enclosure))}
    return [
        AnimalRow(
            animal=animal,
            species=species[animal.species_id],
            enclosure=enclosures.get(animal.enclosure_id) if animal.enclosure_id else None,
            morph=morphs.get(animal.id, ""),
        )
        for animal in animals
    ]


# The order the list shows its sections in: the animals most keepers keep
# first, the catch-all last.
GROUP_ORDER: Final[tuple[SpeciesGroup, ...]] = tuple(SpeciesGroup)


@dataclass(frozen=True)
class GroupSection:
    """The animals of one kind - snakes, lizards, tortoises - as the list shows them."""

    group: SpeciesGroup
    rows: list[AnimalRow]


def sections(rows: list[AnimalRow]) -> list[GroupSection]:
    """Split the list into one section per kind of animal, keeping each one's order.

    A kind with no animal in the list has no section: an empty "Amphibians"
    heading over nothing is noise, not information.
    """
    found: dict[SpeciesGroup, list[AnimalRow]] = {}
    for row in rows:
        found.setdefault(row.species.group or SpeciesGroup.OTHER, []).append(row)
    return [GroupSection(group=group, rows=found[group]) for group in GROUP_ORDER if group in found]


def groups_kept(session: Session) -> dict[SpeciesGroup, int]:
    """Return how many animals of each kind there are, in the order of the list."""
    rows = session.execute(
        _visible(
            select(Species.group, func.count(Animal.id))
            .join(Species, Species.id == Animal.species_id)
            .group_by(Species.group)
        )
    ).all()
    counts = {SpeciesGroup(group): count for group, count in rows if group is not None}
    return {group: counts[group] for group in GROUP_ORDER if counts.get(group)}


def count_animals(session: Session) -> int:
    """Return how many animals are not deleted."""
    return session.scalar(_visible(select(func.count(Animal.id)))) or 0


def get_animal(session: Session, animal_id: int) -> Animal | None:
    """Return one animal that has not been deleted."""
    return session.scalar(_visible(select(Animal)).where(Animal.id == animal_id))


def _apply_form(animal: Animal, form: AnimalForm) -> None:
    animal.species_id = form.species_id
    animal.name = form.name
    animal.sex = form.sex
    animal.hatch_date = form.hatch_date
    animal.hatch_precision = form.hatch_precision
    animal.acquired_date = form.acquired_date
    animal.origin = form.origin
    animal.breeder = form.breeder
    animal.purchase_price = form.purchase_price
    animal.status = form.status
    animal.enclosure_id = form.enclosure_id
    animal.sire_id = form.sire_id
    animal.dam_id = form.dam_id
    animal.notes = form.notes


def _replace_genes(session: Session, animal: Animal, form: AnimalForm) -> None:
    session.execute(delete(AnimalGene).where(AnimalGene.animal_id == animal.id))
    for entry in form.genes:
        session.add(
            AnimalGene(
                animal_id=animal.id,
                gene_id=entry.gene_id,
                zygosity=entry.zygosity,
                probability=entry.probability,
                line_id=entry.line_id,
                line_verified=entry.line_verified,
            )
        )


def create_animal(session: Session, form: AnimalForm) -> Animal:
    """Create an animal, giving it the next identifier of its species."""
    species = session.get(Species, form.species_id)
    if species is None:
        message = f"Unknown species {form.species_id}"
        raise ValueError(message)
    animal = Animal(uid=next_uid(session, species))
    _apply_form(animal, form)
    session.add(animal)
    session.flush()
    _replace_genes(session, animal, form)
    session.flush()
    return animal


def update_animal(session: Session, animal: Animal, form: AnimalForm) -> Animal:
    """Apply the form to an existing animal; a stale version raises."""
    _apply_form(animal, form)
    _replace_genes(session, animal, form)
    session.flush()
    return animal


def soft_delete_animal(session: Session, animal: Animal) -> None:
    """Mark an animal as deleted without touching its events or offspring."""
    animal.deleted_at = datetime.now(UTC)
    session.flush()
