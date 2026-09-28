"""Loading the shipped reference data into the database, idempotently."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import FeederKind, Inheritance
from app.models import FeederItem, FeederSpecies, Gene, HousingRule, NamedCombo, Species

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

SEED_DIR: Final[Path] = Path(__file__).parent / "seed"
SPECIES_FILE: Final[str] = "species.yaml"
GENES_FILE: Final[str] = "genes.yaml"
NAMED_COMBOS_FILE: Final[str] = "named_combos.yaml"
HOUSING_RULES_FILE: Final[str] = "housing_rules.yaml"
FEEDER_SPECIES_FILE: Final[str] = "feeder_species.yaml"
FEEDER_ITEMS_FILE: Final[str] = "feeder_items.yaml"


class SeedError(RuntimeError):
    """The shipped reference data could not be applied."""


@dataclass(frozen=True)
class SeedReport:
    """What the seed changed, so a second run can be shown to change nothing."""

    species_added: int = 0
    species_updated: int = 0
    genes_added: int = 0
    genes_updated: int = 0
    combos_added: int = 0
    rules_added: int = 0
    rules_updated: int = 0
    feeder_species_added: int = 0
    feeder_species_updated: int = 0
    feeder_items_added: int = 0
    feeder_items_updated: int = 0

    @property
    def changed(self) -> bool:
        """Whether anything at all was written."""
        return bool(
            self.species_added
            or self.species_updated
            or self.genes_added
            or self.genes_updated
            or self.combos_added
            or self.rules_added
            or self.rules_updated
            or self.feeder_species_added
            or self.feeder_species_updated
            or self.feeder_items_added
            or self.feeder_items_updated
        )


def _read(name: str, directory: Path) -> Any:  # noqa: ANN401
    path = directory / name
    try:
        with path.open(encoding="utf-8") as handle:
            return yaml.safe_load(handle)
    except (OSError, yaml.YAMLError) as error:
        message = f"Could not read the seed file {name}: {error}"
        raise SeedError(message) from error


def _apply_species(session: Session, rows: list[dict[str, Any]]) -> tuple[int, int]:
    added = updated = 0
    for row in rows:
        species = session.scalar(select(Species).where(Species.code == row["code"]))
        values = {
            "latin": row["latin"],
            "uid_prefix": row["uid_prefix"],
            "name_i18n": row["name"],
            "feed_interval_juvenile_days": row["feed_interval_juvenile_days"],
            "feed_interval_adult_days": row["feed_interval_adult_days"],
            "incubation_temp_c": row.get("incubation_temp_c"),
            "incubation_days_min": row.get("incubation_days_min"),
            "incubation_days_max": row.get("incubation_days_max"),
        }
        if species is None:
            session.add(Species(code=row["code"], **values))
            added += 1
            continue
        if any(getattr(species, key) != value for key, value in values.items()):
            for key, value in values.items():
                setattr(species, key, value)
            updated += 1
    session.flush()
    return added, updated


def _apply_genes(session: Session, data: dict[str, list[dict[str, Any]]]) -> tuple[int, int]:
    added = updated = 0
    for species_code, rows in data.items():
        species = session.scalar(select(Species).where(Species.code == species_code))
        if species is None:
            message = f"The gene seed names an unknown species: {species_code}"
            raise SeedError(message)
        for row in rows:
            gene = session.scalar(
                select(Gene).where(Gene.species_id == species.id, Gene.name == row["name"])
            )
            values = {
                "abbrev": row.get("abbrev"),
                "inheritance": Inheritance(row["inheritance"]),
                "complex": row.get("complex"),
                "wobble": bool(row.get("wobble", False)),
                "super_wobble": bool(row.get("super_wobble", False)),
                "warning_i18n": row.get("warning"),
            }
            if gene is None:
                session.add(Gene(species_id=species.id, name=row["name"], **values))
                added += 1
                continue
            if any(getattr(gene, key) != value for key, value in values.items()):
                for key, value in values.items():
                    setattr(gene, key, value)
                updated += 1
    session.flush()
    return added, updated


def _apply_named_combos(session: Session, data: dict[str, list[dict[str, Any]]]) -> int:
    added = 0
    for species_code, rows in data.items():
        species = session.scalar(select(Species).where(Species.code == species_code))
        if species is None:
            message = f"The named combo seed names an unknown species: {species_code}"
            raise SeedError(message)
        genes = {
            gene.name: gene
            for gene in session.scalars(select(Gene).where(Gene.species_id == species.id))
        }
        for row in rows:
            first, second = row["genes"]
            if first not in genes or second not in genes:
                message = f"The named combo {row['name']} names an unknown gene"
                raise SeedError(message)
            gene_a, gene_b = sorted((genes[first].id, genes[second].id))
            existing = session.scalar(
                select(NamedCombo).where(
                    NamedCombo.gene_a_id == gene_a, NamedCombo.gene_b_id == gene_b
                )
            )
            if existing is None:
                session.add(NamedCombo(gene_a_id=gene_a, gene_b_id=gene_b, name=row["name"]))
                added += 1
            elif existing.name != row["name"]:
                existing.name = row["name"]
    session.flush()
    return added


# Written out rather than taken from the row, so a key the seed file does not
# name is cleared on an animal a previous edition of the seed gave it to.
RULE_FIELDS: Final[tuple[str, ...]] = (
    "weight_from_g",
    "weight_to_g",
    "length_from_mm",
    "length_to_mm",
    "min_width_mm",
    "min_depth_mm",
    "length_factor_tenths",
    "width_factor_tenths",
    "min_floor_area_cm2",
    "notes",
)


def _apply_housing_rules(
    session: Session, data: dict[str, list[dict[str, Any]]]
) -> tuple[int, int]:
    added = updated = 0
    for species_code, rows in data.items():
        species = session.scalar(select(Species).where(Species.code == species_code))
        if species is None:
            message = f"The housing rule seed names an unknown species: {species_code}"
            raise SeedError(message)
        for row in rows:
            rule = session.scalar(
                select(HousingRule).where(
                    HousingRule.species_id == species.id, HousingRule.code == row["code"]
                )
            )
            values: dict[str, Any] = {field: row.get(field) for field in RULE_FIELDS}
            values["name_i18n"] = row["name"]
            values["strict"] = bool(row.get("strict", False))
            if rule is None:
                session.add(HousingRule(species_id=species.id, code=row["code"], **values))
                added += 1
                continue
            if any(getattr(rule, key) != value for key, value in values.items()):
                for key, value in values.items():
                    setattr(rule, key, value)
                updated += 1
    session.flush()
    return added, updated


def _apply_feeder_species(session: Session, rows: list[dict[str, Any]]) -> tuple[int, int]:
    added = updated = 0
    for row in rows:
        species = session.scalar(select(FeederSpecies).where(FeederSpecies.code == row["code"]))
        values = {
            "kind": FeederKind(row["kind"]),
            "name_i18n": row["name"],
            "latin": row.get("latin"),
        }
        if species is None:
            session.add(FeederSpecies(code=row["code"], **values))
            added += 1
            continue
        if any(getattr(species, key) != value for key, value in values.items()):
            for key, value in values.items():
                setattr(species, key, value)
            updated += 1
    session.flush()
    return added, updated


# Written out rather than taken from the row, so a value an earlier edition of
# the seed set is cleared when a later one stops naming it.
ITEM_FIELDS: Final[tuple[str, ...]] = (
    "age_from_days",
    "age_to_days",
    "unit_weight_g",
)


def _apply_feeder_items(session: Session, data: dict[str, list[dict[str, Any]]]) -> tuple[int, int]:
    added = updated = 0
    for species_code, rows in data.items():
        species = session.scalar(select(FeederSpecies).where(FeederSpecies.code == species_code))
        if species is None:
            message = f"The feeder item seed names an unknown feeder species: {species_code}"
            raise SeedError(message)
        for row in rows:
            item = session.scalar(
                select(FeederItem).where(
                    FeederItem.species_id == species.id,
                    FeederItem.size_code == row["size_code"],
                )
            )
            values: dict[str, Any] = {field: row.get(field) for field in ITEM_FIELDS}
            values["name_i18n"] = row["name"]
            values["sort_order"] = int(row["sort_order"])
            if item is None:
                # min_stock is the keeper's threshold, not ours: the seed sets it
                # once and never touches it again, or every restart would undo
                # the number they typed in.
                session.add(
                    FeederItem(
                        species_id=species.id,
                        size_code=row["size_code"],
                        min_stock=int(row.get("min_stock", 0)),
                        **values,
                    )
                )
                added += 1
                continue
            if any(getattr(item, key) != value for key, value in values.items()):
                for key, value in values.items():
                    setattr(item, key, value)
                updated += 1
    session.flush()
    return added, updated


def load_seed(session: Session, directory: Path | None = None) -> SeedReport:
    """Apply the shipped reference data; running it twice changes nothing."""
    source = directory or SEED_DIR
    species_added, species_updated = _apply_species(session, _read(SPECIES_FILE, source))
    genes_added, genes_updated = _apply_genes(session, _read(GENES_FILE, source))
    combos_added = _apply_named_combos(session, _read(NAMED_COMBOS_FILE, source))
    rules_added, rules_updated = _apply_housing_rules(session, _read(HOUSING_RULES_FILE, source))
    feeders_added, feeders_updated = _apply_feeder_species(
        session, _read(FEEDER_SPECIES_FILE, source)
    )
    items_added, items_updated = _apply_feeder_items(session, _read(FEEDER_ITEMS_FILE, source))

    report = SeedReport(
        species_added=species_added,
        species_updated=species_updated,
        genes_added=genes_added,
        genes_updated=genes_updated,
        combos_added=combos_added,
        rules_added=rules_added,
        rules_updated=rules_updated,
        feeder_species_added=feeders_added,
        feeder_species_updated=feeders_updated,
        feeder_items_added=items_added,
        feeder_items_updated=items_updated,
    )
    if report.changed:
        _LOGGER.info(
            "Seed applied",
            extra={
                "species_added": species_added,
                "species_updated": species_updated,
                "genes_added": genes_added,
                "genes_updated": genes_updated,
                "combos_added": combos_added,
                "rules_added": rules_added,
                "rules_updated": rules_updated,
                "feeder_species_added": feeders_added,
                "feeder_species_updated": feeders_updated,
                "feeder_items_added": items_added,
                "feeder_items_updated": items_updated,
            },
        )
    return report
