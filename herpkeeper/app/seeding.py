"""Loading the shipped reference data into the database, idempotently."""

from __future__ import annotations

import logging
from copy import deepcopy
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Final

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalogue_source import ASSETS_DIR, DATA_DIR, CatalogueError, manifest
from app.enums import (
    PLANT_GROUPS,
    Activity,
    Brumation,
    CitesAppendix,
    Confidence,
    DietRole,
    EntityRole,
    EuAnnex,
    Experience,
    FeederKind,
    FoodGroup,
    Inheritance,
    PlantVerdict,
    RecordSource,
    Season,
    SpeciesGroup,
    SubstrateRating,
    SupplementAdvice,
    SupplementTopic,
    UvbNeed,
)
from app.models import (
    ClimateTarget,
    FeederItem,
    FeederSpecies,
    Gene,
    GeneLine,
    GeneLineCompatible,
    HousingRule,
    NamedCombo,
    Plant,
    Reference,
    SeedDismissal,
    Species,
    SpeciesBedding,
    SpeciesDiet,
    SpeciesPlant,
    SpeciesSubstrate,
    SpeciesSupplement,
    Substrate,
    SubstrateComponent,
    SubstrateMix,
    SubstrateMixPart,
    SupplementProduct,
)

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

# The data of the catalogue, which lives in a folder of its own (see
# app/catalogue_source.py) so that other apps can take it without the add-on.
SEED_DIR: Final[Path] = DATA_DIR
SPECIES_FILE: Final[str] = "species.yaml"
GENES_FILE: Final[str] = "genes.yaml"
NAMED_COMBOS_FILE: Final[str] = "named_combos.yaml"
GENE_LINES_FILE: Final[str] = "gene_lines.yaml"
HOUSING_RULES_FILE: Final[str] = "housing_rules.yaml"
FEEDER_SPECIES_FILE: Final[str] = "feeder_species.yaml"
FEEDER_ITEMS_FILE: Final[str] = "feeder_items.yaml"
CLIMATE_FILE: Final[str] = "climate_targets.yaml"
DIET_FILE: Final[str] = "species_diet.yaml"
SUBSTRATES_FILE: Final[str] = "substrates.yaml"
SPECIES_SUBSTRATE_FILE: Final[str] = "species_substrate.yaml"
PLANTS_FILE: Final[str] = "plants.yaml"
SPECIES_PLANT_FILE: Final[str] = "species_plant.yaml"
SUPPLEMENT_FILE: Final[str] = "species_supplement.yaml"
SPECIES_PHOTOS_FILE: Final[str] = "species_photos.yaml"
PLANT_PHOTOS_FILE: Final[str] = "plant_photos.yaml"
FEEDER_PHOTOS_FILE: Final[str] = "feeder_photos.yaml"
COMPONENTS_FILE: Final[str] = "substrate_components.yaml"
MIXES_FILE: Final[str] = "substrate_mixes.yaml"
BEDDING_FILE: Final[str] = "species_bedding.yaml"
PRODUCTS_FILE: Final[str] = "supplement_products.yaml"
# The pictures the photo seeds name, in the catalogue's assets and served
# from there (the catalogue_asset mount).
PHOTOS_DIR: Final[Path] = ASSETS_DIR / "species"
PLANT_PHOTOS_DIR: Final[Path] = ASSETS_DIR / "plants"
FEEDER_PHOTOS_DIR: Final[Path] = ASSETS_DIR / "feeders"
PICTURES_DIR: Final[Path] = ASSETS_DIR / "substrates"
PRODUCT_PICTURES_DIR: Final[Path] = ASSETS_DIR / "supplements"
# The deepest layer a seed row may ask for. A sulcata burrows in 60 cm.
MAX_DEPTH_CM: Final[float] = 100.0
# The sections of a feeder's card, in the order it reads them.
FEEDER_CARE_SECTIONS: Final[tuple[str, ...]] = ("about", "keeping", "breeding", "gut_load", "suits")
NUTRITION_RANGES: Final[tuple[str, ...]] = (
    "moisture_pct",
    "protein_pct",
    "fat_pct",
    "ca_mg",
    "p_mg",
)
NUTRITION_BASES: Final[frozenset[str]] = frozenset({"as_fed", "dry_matter"})

# What a dismissal can be of. A species takes everything the files say about it
# with it - genes, housing, climate, diet - and a feeder species its sizes. A
# substrate or a plant takes every species' verdict on it.
DISMISSED_SPECIES: Final[str] = "species"
DISMISSED_FEEDER: Final[str] = "feeder_species"
DISMISSED_DIET: Final[str] = "species_diet"
DISMISSED_SUBSTRATE: Final[str] = "substrate"
DISMISSED_SPECIES_SUBSTRATE: Final[str] = "species_substrate"
DISMISSED_PLANT: Final[str] = "plant"
DISMISSED_SPECIES_PLANT: Final[str] = "species_plant"
DISMISSED_SUPPLEMENT: Final[str] = "species_supplement"
DISMISSED_MIX: Final[str] = "substrate_mix"
DISMISSED_BEDDING: Final[str] = "species_bedding"
DISMISSED_PRODUCT: Final[str] = "supplement_product"

type Dismissed = set[tuple[str, str]]


class SeedError(RuntimeError):
    """The shipped reference data could not be applied."""


def diet_key(species_code: str, group: FoodGroup) -> str:
    """Spell a diet line the way a dismissal of it is stored."""
    return f"{species_code}:{group.value}"


def substrate_key(species_code: str, substrate_code: str) -> str:
    """Spell a species' verdict on a substrate the way a dismissal of it is stored."""
    return f"{species_code}:{substrate_code}"


def plant_key(species_code: str, plant_code: str) -> str:
    """Spell a species' verdict on a plant the way a dismissal of it is stored."""
    return f"{species_code}:{plant_code}"


def supplement_key(species_code: str, topic: SupplementTopic) -> str:
    """Spell a species' advice on a supplement the way a dismissal of it is stored."""
    return f"{species_code}:{topic.value}"


def dismiss(session: Session, kind: str, key: str) -> None:
    """Remember that the keeper took a shipped row away, so it stays away."""
    present = session.scalar(
        select(SeedDismissal.id).where(SeedDismissal.kind == kind, SeedDismissal.key == key)
    )
    if present is None:
        session.add(SeedDismissal(kind=kind, key=key))
        session.flush()


def _dismissed(session: Session) -> Dismissed:
    return {(row.kind, row.key) for row in session.scalars(select(SeedDismissal))}


def _species_for(session: Session, code: str, dismissed: Dismissed, what: str) -> Species | None:
    """Return the species a seed file names, or None if the keeper took it away.

    A dismissed species is skipped whole, even when the keeper has since written
    a species of their own under the same code: the shipped genes and diet of a
    species they removed are not theirs to receive.
    """
    if (DISMISSED_SPECIES, code) in dismissed:
        return None
    species = session.scalar(select(Species).where(Species.code == code))
    if species is None:
        message = f"The {what} seed names an unknown species: {code}"
        raise SeedError(message)
    return species


@dataclass(frozen=True)
class SeedReport:
    """What the seed changed, so a second run can be shown to change nothing."""

    species_added: int = 0
    species_updated: int = 0
    genes_added: int = 0
    genes_updated: int = 0
    combos_added: int = 0
    gene_lines_added: int = 0
    gene_lines_updated: int = 0
    line_pairs_added: int = 0
    line_pairs_updated: int = 0
    rules_added: int = 0
    rules_updated: int = 0
    feeder_species_added: int = 0
    feeder_species_updated: int = 0
    feeder_items_added: int = 0
    feeder_items_updated: int = 0
    climate_targets_added: int = 0
    diet_added: int = 0
    diet_updated: int = 0
    substrates_added: int = 0
    substrates_updated: int = 0
    ratings_added: int = 0
    ratings_updated: int = 0
    plants_added: int = 0
    plants_updated: int = 0
    plant_verdicts_added: int = 0
    plant_verdicts_updated: int = 0
    supplements_added: int = 0
    supplements_updated: int = 0
    components_added: int = 0
    components_updated: int = 0
    mixes_added: int = 0
    mixes_updated: int = 0
    bedding_added: int = 0
    bedding_updated: int = 0
    products_added: int = 0
    products_updated: int = 0
    photos_updated: int = 0

    @property
    def changed(self) -> bool:
        """Whether anything at all was written."""
        return bool(
            self.photos_updated
            or self.products_added
            or self.products_updated
            or self.components_added
            or self.components_updated
            or self.mixes_added
            or self.mixes_updated
            or self.bedding_added
            or self.bedding_updated
            or self.supplements_added
            or self.supplements_updated
            or self.plants_added
            or self.plants_updated
            or self.plant_verdicts_added
            or self.plant_verdicts_updated
            or self.substrates_added
            or self.substrates_updated
            or self.ratings_added
            or self.ratings_updated
            or self.diet_added
            or self.diet_updated
            or self.climate_targets_added
            or self.species_added
            or self.species_updated
            or self.genes_added
            or self.genes_updated
            or self.combos_added
            or self.gene_lines_added
            or self.gene_lines_updated
            or self.line_pairs_added
            or self.line_pairs_updated
            or self.rules_added
            or self.rules_updated
            or self.feeder_species_added
            or self.feeder_species_updated
            or self.feeder_items_added
            or self.feeder_items_updated
        )


# The C loader is a drop-in for the safe one and several times faster, which
# matters since the species file carries a care sheet for every species in two
# languages. Where libyaml is missing the pure one is used, and nothing changes
# but the time it takes.
_LOADER: Final[type[yaml.SafeLoader]] = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


@lru_cache(maxsize=32)
def _parsed(path: str, modified_ns: int) -> Any:  # noqa: ANN401
    """Parse a seed file once per version of it, however often the seed runs.

    The modification time is part of the key, so an edited file is read again.
    `yaml.load` is given a safe loader, the C one or the pure one, never the
    full one - which is what the rule it silences is about.
    """
    with Path(path).open(encoding="utf-8") as handle:
        return yaml.load(handle, Loader=_LOADER)  # noqa: S506


def _read(name: str, directory: Path) -> Any:  # noqa: ANN401
    """Return a fresh copy of a seed file's content.

    A copy, because the parsed document is shared between runs and a care sheet
    taken from it ends up on a row: a caller that changed one in place would
    otherwise change it for every later seed in the process.
    """
    path = directory / name
    try:
        return deepcopy(_parsed(str(path), path.stat().st_mtime_ns))
    except (OSError, yaml.YAMLError) as error:
        message = f"Could not read the seed file {name}: {error}"
        raise SeedError(message) from error


def theirs(row: Reference) -> bool:
    """Whether a row belongs to the keeper rather than to the seed.

    A row the keeper wrote, or a shipped row they have edited, is theirs. The
    seed reads it and moves on, because a default that undoes what somebody
    typed is worse than no default at all. The seed files say in as many words
    to adjust the numbers to your own practice, and until this existed the next
    restart put them all back.
    """
    return row.source is not RecordSource.BUILTIN or row.customised


def _shipped(values: dict[str, Any]) -> dict[str, Any]:
    return {**values, "source": RecordSource.BUILTIN, "customised": False}


def _apply(row: Reference, values: dict[str, Any]) -> bool:
    """Bring a shipped row back in line with the file, if it is still the seed's."""
    if theirs(row):
        return False
    if all(getattr(row, key) == value for key, value in values.items()):
        return False
    for key, value in values.items():
        setattr(row, key, value)
    return True


def _tenths(value: Any) -> int | None:  # noqa: ANN401
    """Turn an index written as 2.9 into the 29 the column holds."""
    return None if value is None else round(float(value) * 10)


def _enum[EnumType](kind: type[EnumType], value: Any, code: str, field: str) -> EnumType | None:  # noqa: ANN401
    if value is None:
        return None
    try:
        return kind(value)
    except ValueError as error:
        message = f"The species seed gives {code} a {field} of {value!r}, which is not one it knows"
        raise SeedError(message) from error


# Every profile field the file may name, written out rather than taken from the
# row, so a value an earlier edition of the seed set is cleared when a later one
# stops naming it.
SPECIES_PLAIN: Final[tuple[str, ...]] = (
    "incubation_temp_c",
    "incubation_days_min",
    "incubation_days_max",
    "adult_length_mm_min",
    "adult_length_mm_max",
    "adult_weight_g_min",
    "adult_weight_g_max",
    "lifespan_years_typical",
    "lifespan_years_max",
    "notes",
)

RANGES: Final[tuple[tuple[str, str], ...]] = (
    ("adult_length_mm_min", "adult_length_mm_max"),
    ("adult_weight_g_min", "adult_weight_g_max"),
    ("uvi_min_tenths", "uvi_max_tenths"),
)


def _species_values(row: dict[str, Any]) -> dict[str, Any]:
    code = row["code"]
    values: dict[str, Any] = {field: row.get(field) for field in SPECIES_PLAIN}
    values.update(
        {
            "latin": row["latin"],
            "uid_prefix": row["uid_prefix"],
            "name_i18n": row["name"],
            "group": _enum(SpeciesGroup, row.get("group"), code, "group") or SpeciesGroup.OTHER,
            "feed_interval_juvenile_days": row["feed_interval_juvenile_days"],
            "feed_interval_adult_days": row["feed_interval_adult_days"],
            "activity": _enum(Activity, row.get("activity"), code, "activity"),
            "uvb": _enum(UvbNeed, row.get("uvb"), code, "uvb"),
            "uvi_min_tenths": _tenths(row.get("uvi_min")),
            "uvi_max_tenths": _tenths(row.get("uvi_max")),
            "sheds": bool(row.get("sheds", True)),
            "brumation": _enum(Brumation, row.get("brumation"), code, "brumation"),
            "experience": _enum(Experience, row.get("experience"), code, "experience"),
            "cites": _enum(CitesAppendix, row.get("cites"), code, "cites") or CitesAppendix.NONE,
            "eu_annex": _enum(EuAnnex, row.get("eu_annex"), code, "eu_annex") or EuAnnex.NONE,
            "legal_i18n": row.get("legal"),
            "care_i18n": row.get("care"),
            "sources": row.get("sources"),
        }
    )
    # The table carries no check for this, because adding one would mean
    # rebuilding a table five others point at. It is checked here instead: a
    # range stored the wrong way round reads as a range nothing can satisfy.
    for low, high in RANGES:
        if values[low] is not None and values[high] is not None and values[low] > values[high]:
            message = f"The species seed gives {code} a {low} above its {high}"
            raise SeedError(message)
    return values


def _apply_species(
    session: Session, rows: list[dict[str, Any]], dismissed: Dismissed
) -> tuple[int, int]:
    added = updated = 0
    for row in rows:
        if (DISMISSED_SPECIES, row["code"]) in dismissed:
            continue
        species = session.scalar(select(Species).where(Species.code == row["code"]))
        values = _species_values(row)
        if species is None:
            holder = session.scalar(
                select(Species.code).where(Species.uid_prefix == values["uid_prefix"])
            )
            if holder is not None:
                # A keeper's own species already answers to the letters a new
                # edition of the seed wants. Their animals' UIDs are built from
                # them, so theirs wins, and the shipped species waits - with
                # everything the files say about it - until the keeper frees
                # the prefix. Refusing to start over it would be worse.
                _LOGGER.warning(
                    "The shipped species %s wants the prefix %s, which %s already has",
                    row["code"],
                    values["uid_prefix"],
                    holder,
                )
                dismissed.add((DISMISSED_SPECIES, row["code"]))
                continue
            session.add(Species(code=row["code"], **_shipped(values)))
            added += 1
            continue
        updated += int(_apply(species, values))
    session.flush()
    return added, updated


def _apply_genes(
    session: Session, data: dict[str, list[dict[str, Any]]], dismissed: Dismissed
) -> tuple[int, int]:
    added = updated = 0
    for species_code, rows in data.items():
        species = _species_for(session, species_code, dismissed, "gene")
        if species is None:
            continue
        for row in rows:
            gene = session.scalar(
                select(Gene).where(Gene.species_id == species.id, Gene.name == row["name"])
            )
            values = {
                "abbrev": row.get("abbrev"),
                "inheritance": Inheritance(row["inheritance"]),
                "complex": row.get("complex"),
                "line_group": row.get("line_group"),
                "wobble": bool(row.get("wobble", False)),
                "super_wobble": bool(row.get("super_wobble", False)),
                "warning_i18n": row.get("warning"),
            }
            if gene is None:
                session.add(Gene(species_id=species.id, name=row["name"], **_shipped(values)))
                added += 1
                continue
            updated += int(_apply(gene, values))
    session.flush()
    return added, updated


def _apply_named_combos(
    session: Session, data: dict[str, list[dict[str, Any]]], dismissed: Dismissed
) -> int:
    added = 0
    for species_code, rows in data.items():
        species = _species_for(session, species_code, dismissed, "named combo")
        if species is None:
            continue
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
                session.add(
                    NamedCombo(
                        gene_a_id=gene_a, gene_b_id=gene_b, **_shipped({"name": row["name"]})
                    )
                )
                added += 1
            else:
                _apply(existing, {"name": row["name"]})
    session.flush()
    return added


def _apply_gene_lines(
    session: Session, data: dict[str, dict[str, list[dict[str, Any]]]], dismissed: Dismissed
) -> tuple[int, int, int, int]:
    """Apply the lines of the genes and the pairs of them that are one locus."""
    lines_added = lines_updated = pairs_added = pairs_updated = 0
    for species_code, parts in data.items():
        species = _species_for(session, species_code, dismissed, "gene line")
        if species is None:
            continue
        genes = {
            gene.name: gene
            for gene in session.scalars(select(Gene).where(Gene.species_id == species.id))
        }
        lines: dict[tuple[str, str], GeneLine] = {}
        for row in parts.get("lines", []):
            gene = genes.get(row["gene"])
            if gene is None:
                message = f"The line {row['name']} names an unknown gene {row['gene']}"
                raise SeedError(message)
            values = {"note_i18n": row.get("note"), "sources": row.get("sources")}
            line = session.scalar(
                select(GeneLine).where(GeneLine.gene_id == gene.id, GeneLine.name == row["name"])
            )
            if line is None:
                line = GeneLine(gene_id=gene.id, name=row["name"], **_shipped(values))
                session.add(line)
                lines_added += 1
            else:
                lines_updated += int(_apply(line, values))
            lines[(row["gene"], row["name"])] = line
        session.flush()

        for row in parts.get("compatible", []):
            names = row["lines"]
            if len(names) != 2 or names[0] == names[1]:
                message = f"A compatible pair of {row['gene']} lines must name two different lines"
                raise SeedError(message)
            try:
                first, second = (lines[(row["gene"], name)] for name in names)
            except KeyError as error:
                message = (
                    f"A compatible pair names a line {error.args[0][1]} that {row['gene']} lacks"
                )
                raise SeedError(message) from error
            line_a, line_b = sorted((first.id, second.id))
            values = {
                "confidence": _enum(
                    Confidence, row.get("confidence", "medium"), row["gene"], "confidence"
                ),
                "sources": row.get("sources"),
            }
            pair = session.scalar(
                select(GeneLineCompatible).where(
                    GeneLineCompatible.line_a_id == line_a, GeneLineCompatible.line_b_id == line_b
                )
            )
            if pair is None:
                session.add(
                    GeneLineCompatible(line_a_id=line_a, line_b_id=line_b, **_shipped(values))
                )
                pairs_added += 1
            else:
                pairs_updated += int(_apply(pair, values))
    session.flush()
    return lines_added, lines_updated, pairs_added, pairs_updated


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
    session: Session, data: dict[str, list[dict[str, Any]]], dismissed: Dismissed
) -> tuple[int, int]:
    added = updated = 0
    for species_code, rows in data.items():
        species = _species_for(session, species_code, dismissed, "housing rule")
        if species is None:
            continue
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
                session.add(
                    HousingRule(species_id=species.id, code=row["code"], **_shipped(values))
                )
                added += 1
                continue
            updated += int(_apply(rule, values))
    session.flush()
    return added, updated


def _feeder_care(code: str, row: dict[str, Any]) -> dict[str, dict[str, str]] | None:
    care = row.get("care")
    if not care:
        return None
    for language, sections in care.items():
        unknown = set(sections) - set(FEEDER_CARE_SECTIONS)
        if unknown:
            message = f"The feeder seed gives {code} card sections it does not know: {unknown}"
            raise SeedError(message)
        if not all(isinstance(text, str) and text for text in sections.values()):
            message = f"The feeder seed gives {code} an empty section in {language}"
            raise SeedError(message)
    return {language: dict(sections) for language, sections in care.items()}


def _feeder_lines(code: str, row: dict[str, Any], key: str) -> dict[str, list[str]] | None:
    lines = row.get(key)
    if not lines:
        return None
    if not all(
        isinstance(texts, list) and all(isinstance(text, str) and text for text in texts)
        for texts in lines.values()
    ):
        message = f"The feeder seed gives {code} {key} that are not lists of lines"
        raise SeedError(message)
    return {language: list(texts) for language, texts in lines.items()}


def _nutrition(code: str, row: dict[str, Any]) -> dict[str, Any] | None:
    nutrition = row.get("nutrition")
    if not nutrition:
        return None
    if nutrition.get("basis") not in NUTRITION_BASES:
        message = f"The feeder seed gives {code} a nutrition basis it does not know"
        raise SeedError(message)
    for key in NUTRITION_RANGES:
        span = nutrition.get(key)
        if span is None:
            continue
        if not (
            isinstance(span, list)
            and len(span) == 2
            and all(isinstance(value, int | float) for value in span)
            and span[0] <= span[1]
        ):
            message = f"The feeder seed gives {code} a {key} that is not a range"
            raise SeedError(message)
    return dict(nutrition)


def _apply_feeder_species(
    session: Session, rows: list[dict[str, Any]], dismissed: Dismissed
) -> tuple[int, int]:
    added = updated = 0
    for row in rows:
        if (DISMISSED_FEEDER, row["code"]) in dismissed:
            continue
        species = session.scalar(select(FeederSpecies).where(FeederSpecies.code == row["code"]))
        values = {
            "kind": FeederKind(row["kind"]),
            "name_i18n": row["name"],
            "latin": row.get("latin"),
            "food_group": FoodGroup(row["food_group"]) if row.get("food_group") else None,
            "care_i18n": _feeder_care(row["code"], row),
            "tips_i18n": _feeder_lines(row["code"], row, "tips"),
            "cautions_i18n": _feeder_lines(row["code"], row, "cautions"),
            "nutrition": _nutrition(row["code"], row),
            "sources": row.get("sources"),
        }
        if species is None:
            session.add(FeederSpecies(code=row["code"], **_shipped(values)))
            added += 1
            continue
        updated += int(_apply(species, values))
    session.flush()
    return added, updated


# Written out rather than taken from the row, so a value an earlier edition of
# the seed set is cleared when a later one stops naming it.
ITEM_FIELDS: Final[tuple[str, ...]] = (
    "age_from_days",
    "age_to_days",
    "unit_weight_g",
)


def _span(where: str, raw: Any) -> tuple[float | None, float | None]:  # noqa: ANN401
    if raw is None:
        return None, None
    if not (
        isinstance(raw, list)
        and len(raw) == 2
        and all(isinstance(value, int | float) for value in raw)
        and 0 <= raw[0] <= raw[1]
    ):
        message = f"The feeder item seed gives {where} a range it cannot read: {raw!r}"
        raise SeedError(message)
    return float(raw[0]), float(raw[1])


def _spans(species_code: str, row: dict[str, Any]) -> dict[str, float | None]:
    where = f"{species_code}/{row['size_code']}"
    length_from, length_to = _span(where, row.get("length_mm"))
    weight_from, weight_to = _span(where, row.get("weight_g"))
    return {
        "length_from_mm": length_from,
        "length_to_mm": length_to,
        "weight_from_g": weight_from,
        "weight_to_g": weight_to,
    }


def _apply_feeder_items(
    session: Session, data: dict[str, list[dict[str, Any]]], dismissed: Dismissed
) -> tuple[int, int]:
    added = updated = 0
    for species_code, rows in data.items():
        if (DISMISSED_FEEDER, species_code) in dismissed:
            continue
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
            values.update(_spans(species_code, row))
            values["name_i18n"] = row["name"]
            values["sort_order"] = int(row["sort_order"])
            if item is None:
                # min_stock is the keeper's threshold, not ours: the seed sets it
                # once and never touches it again, or every restart would undo
                # the number they typed in. Since 0.0.26 that is true of every
                # column here, and `theirs` is where it is decided.
                session.add(
                    FeederItem(
                        species_id=species.id,
                        size_code=row["size_code"],
                        min_stock=int(row.get("min_stock", 0)),
                        **_shipped(values),
                    )
                )
                added += 1
                continue
            updated += int(_apply(item, values))
    session.flush()
    return added, updated


def _climate_values(code: str, row: dict[str, Any]) -> dict[str, int | None]:
    values = {
        "day_min_tenths": _tenths(row.get("day_min")),
        "day_max_tenths": _tenths(row.get("day_max")),
        "night_min_tenths": _tenths(row.get("night_min")),
        "night_max_tenths": _tenths(row.get("night_max")),
    }
    for part in ("day", "night"):
        low, high = values[f"{part}_min_tenths"], values[f"{part}_max_tenths"]
        if low is not None and high is not None and low > high:
            message = f"The climate seed gives {code} a {part} range the wrong way round"
            raise SeedError(message)
    return values


def _apply_climate_targets(
    session: Session, data: dict[str, list[dict[str, Any]]] | None, dismissed: Dismissed
) -> int:
    """Add the targets a species is missing, and never touch one that is there.

    A species-wide target is what every box of the species is judged against,
    and a keeper who has written their own knows their room better than any care
    sheet. So the seed only fills gaps: a target for a role and a part of the
    year the species does not have yet. Correcting a shipped range therefore
    reaches a fresh install and not an existing one, which is the right way
    round for a number a keeper may be relying on at three in the morning.
    """
    added = 0
    for species_code, rows in (data or {}).items():
        species = _species_for(session, species_code, dismissed, "climate")
        if species is None:
            continue
        for row in rows:
            try:
                role = EntityRole(row["role"])
                season = Season(row.get("season", Season.YEAR_ROUND.value))
            except (KeyError, ValueError) as error:
                message = f"The climate seed gives {species_code} a target it cannot read: {row}"
                raise SeedError(message) from error
            values = _climate_values(species_code, row)
            present = session.scalar(
                select(ClimateTarget).where(
                    ClimateTarget.species_id == species.id,
                    ClimateTarget.enclosure_id.is_(None),
                    ClimateTarget.role == role,
                    ClimateTarget.season == season,
                )
            )
            if present is not None:
                continue
            session.add(ClimateTarget(species_id=species.id, role=role, season=season, **values))
            added += 1
    session.flush()
    return added


def _apply_species_diet(
    session: Session, data: dict[str, list[dict[str, Any]]] | None, dismissed: Dismissed
) -> tuple[int, int]:
    """Write each species' verdict on each group of food.

    Reference data like the species itself: a missing line is added, a shipped
    line nobody has touched is kept in step with the file, a line the keeper
    has saved is theirs, and a line they took away stays away.
    """
    added = updated = 0
    for species_code, rows in (data or {}).items():
        species = _species_for(session, species_code, dismissed, "diet")
        if species is None:
            continue
        seen: set[FoodGroup] = set()
        for row in rows:
            try:
                group = FoodGroup(row["group"])
                role = DietRole(row["role"])
            except (KeyError, ValueError) as error:
                message = f"The diet seed gives {species_code} a line it cannot read: {row}"
                raise SeedError(message) from error
            if group in seen:
                message = f"The diet seed gives {species_code} two verdicts on {group.value}"
                raise SeedError(message)
            seen.add(group)
            if (DISMISSED_DIET, diet_key(species_code, group)) in dismissed:
                continue
            values = {"role": role, "note_i18n": row.get("note")}
            line = session.scalar(
                select(SpeciesDiet).where(
                    SpeciesDiet.species_id == species.id, SpeciesDiet.food_group == group
                )
            )
            if line is None:
                session.add(
                    SpeciesDiet(species_id=species.id, food_group=group, **_shipped(values))
                )
                added += 1
                continue
            updated += int(_apply(line, values))
    session.flush()
    return added, updated


def _rating(value: Any, where: str) -> SubstrateRating | None:  # noqa: ANN401
    if value is None:
        return None
    try:
        return SubstrateRating(value)
    except ValueError as error:
        message = f"The substrate seed gives {where} a rating it does not know: {value!r}"
        raise SeedError(message) from error


def _picture(value: Any, where: str, pictures: Path) -> str | None:  # noqa: ANN401
    """Return the name of a shipped drawing, refusing one that is not shipped."""
    if value is None:
        return None
    name = str(value)
    if "/" in name or "\\" in name or not (pictures / name).is_file():
        message = f"The seed names a drawing for {where} that is not shipped: {name}"
        raise SeedError(message)
    return name


def _apply_substrates(
    session: Session, rows: list[dict[str, Any]] | None, dismissed: Dismissed, pictures: Path
) -> tuple[int, int]:
    """Write the substrate catalogue, leaving what the keeper owns alone.

    The drawing is not something the keeper edits, so like a species' photo it
    follows the file even on a substrate whose texts the keeper made their own.
    """
    added = updated = 0
    for row in rows or []:
        code = row["code"]
        if (DISMISSED_SUBSTRATE, code) in dismissed:
            continue
        values = {
            "name_i18n": row["name"],
            "default_rating": _rating(row.get("default_rating"), code),
            "note_i18n": row.get("note"),
        }
        picture = _picture(row.get("picture"), code, pictures)
        substrate = session.scalar(select(Substrate).where(Substrate.code == code))
        if substrate is None:
            session.add(Substrate(code=code, picture=picture, **_shipped(values)))
            added += 1
            continue
        changed = _apply(substrate, values)
        if substrate.source is RecordSource.BUILTIN and substrate.picture != picture:
            substrate.picture = picture
            changed = True
        updated += int(changed)
    session.flush()
    return added, updated


def _apply_components(
    session: Session, rows: list[dict[str, Any]] | None, pictures: Path
) -> tuple[int, int]:
    """Write what the mixes are made of."""
    added = updated = 0
    for row in rows or []:
        code = row["code"]
        values = {
            "name_i18n": row["name"],
            "picture": _picture(row.get("picture"), code, pictures),
        }
        component = session.scalar(
            select(SubstrateComponent).where(SubstrateComponent.code == code)
        )
        if component is None:
            session.add(SubstrateComponent(code=code, **_shipped(values)))
            added += 1
            continue
        updated += int(_apply(component, values))
    session.flush()
    return added, updated


def _sources(value: Any, where: str) -> list[dict[str, str]]:  # noqa: ANN401
    """Return the sources of a seed row, refusing a row that rests on one voice."""
    sources = value or []
    if len(sources) < 2 or not all(
        isinstance(source, dict) and source.get("title") and source.get("url") for source in sources
    ):
        message = f"The seed gives {where} fewer than two sources with a title and url"
        raise SeedError(message)
    return [{"title": str(source["title"]), "url": str(source["url"])} for source in sources]


def _depth(value: Any, where: str) -> tuple[float | None, float | None]:  # noqa: ANN401
    """Return a layer's depth range in centimetres, refusing one that makes no sense."""
    if value is None:
        return None, None
    try:
        low, high = (float(number) for number in value)
    except (TypeError, ValueError) as error:
        message = f"The seed gives {where} a depth that is not two numbers: {value!r}"
        raise SeedError(message) from error
    if not 0 <= low <= high <= MAX_DEPTH_CM:
        message = f"The seed gives {where} a depth that makes no sense: {value!r}"
        raise SeedError(message)
    return low, high


type Recipe = list[tuple[str, int, int]]


def _recipe(session: Session, code: str, rows: Any) -> Recipe:  # noqa: ANN401
    """Return a mix's parts as (component, lowest share, highest share), in order.

    The ranges have to leave room for a mix that adds up to a hundred: the
    lowest shares together at most that, the highest at least.
    """
    recipe: Recipe = []
    seen: set[str] = set()
    for row in rows or []:
        component = str(row.get("component"))
        if component in seen:
            message = f"The mix seed names {component} twice in {code}"
            raise SeedError(message)
        seen.add(component)
        if (
            session.scalar(
                select(SubstrateComponent.id).where(SubstrateComponent.code == component)
            )
            is None
        ):
            message = f"The mix seed names an unknown component in {code}: {component}"
            raise SeedError(message)
        try:
            low, high = (int(number) for number in row["share"])
        except (KeyError, TypeError, ValueError) as error:
            message = f"The mix seed gives {code}/{component} a share that is not two numbers"
            raise SeedError(message) from error
        if not 0 <= low <= high <= 100:
            message = f"The mix seed gives {code}/{component} a share that makes no sense"
            raise SeedError(message)
        recipe.append((component, low, high))
    if len(recipe) < 2:
        message = f"The mix seed gives {code} fewer than two components"
        raise SeedError(message)
    if sum(low for _, low, _ in recipe) > 100 or sum(high for _, _, high in recipe) < 100:
        message = f"The shares the mix seed gives {code} cannot add up to a hundred"
        raise SeedError(message)
    return recipe


def recipe_of(session: Session, mix: SubstrateMix) -> Recipe:
    """Return the parts a mix has now, in the shape the seed reads them in."""
    rows = session.execute(
        select(
            SubstrateComponent.code, SubstrateMixPart.share_min_pct, SubstrateMixPart.share_max_pct
        )
        .join(SubstrateComponent, SubstrateComponent.id == SubstrateMixPart.component_id)
        .where(SubstrateMixPart.mix_id == mix.id)
        .order_by(SubstrateMixPart.position, SubstrateMixPart.id)
    ).all()
    return [(code, low, high) for code, low, high in rows]


def write_recipe(session: Session, mix: SubstrateMix, recipe: Recipe) -> None:
    """Replace a mix's parts with the ones given, in their order."""
    for part in session.scalars(select(SubstrateMixPart).where(SubstrateMixPart.mix_id == mix.id)):
        session.delete(part)
    session.flush()
    for position, (code, low, high) in enumerate(recipe):
        component = session.scalar(
            select(SubstrateComponent).where(SubstrateComponent.code == code)
        )
        if component is None:  # pragma: no cover - checked before
            message = f"Unknown component {code}"
            raise SeedError(message)
        session.add(
            SubstrateMixPart(
                mix_id=mix.id,
                component_id=component.id,
                share_min_pct=low,
                share_max_pct=high,
                position=position,
            )
        )
    session.flush()


MIX_TEXTS: Final[tuple[str, ...]] = ("prepare", "drainage", "suits", "avoid")


def _apply_mixes(
    session: Session, rows: list[dict[str, Any]] | None, dismissed: Dismissed
) -> tuple[int, int]:
    """Write the recipes, leaving a mix the keeper made their own alone, parts and all."""
    added = updated = 0
    for row in rows or []:
        code = row["code"]
        if (DISMISSED_MIX, code) in dismissed:
            continue
        low, high = _depth(row.get("depth_cm"), code)
        values: dict[str, Any] = {
            "name_i18n": row["name"],
            "depth_min_cm": low,
            "depth_max_cm": high,
            "sources": _sources(row.get("sources"), f"the mix {code}"),
        }
        values.update({f"{name}_i18n": row.get(name) for name in MIX_TEXTS})
        recipe = _recipe(session, code, row.get("parts"))
        mix = session.scalar(select(SubstrateMix).where(SubstrateMix.code == code))
        if mix is None:
            mix = SubstrateMix(code=code, **_shipped(values))
            session.add(mix)
            session.flush()
            write_recipe(session, mix, recipe)
            added += 1
            continue
        if theirs(mix):
            continue
        changed = _apply(mix, values)
        if recipe_of(session, mix) != recipe:
            write_recipe(session, mix, recipe)
            changed = True
        updated += int(changed)
    session.flush()
    return added, updated


PRODUCT_TEXTS: Final[tuple[str, ...]] = ("about", "for_whom", "how", "storage", "label")
LANGUAGES: Final[frozenset[str]] = frozenset({"cs", "en"})


def _both(value: Any, where: str) -> dict[str, str] | None:  # noqa: ANN401
    """Return a text in both languages, refusing one that is missing either."""
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != LANGUAGES or not all(value.values()):
        message = f"The seed gives {where} a text that is not in both languages"
        raise SeedError(message)
    return {language: str(text) for language, text in value.items()}


def _cautions(value: Any, where: str) -> dict[str, list[str]] | None:  # noqa: ANN401
    """Return warning lines in both languages, as many in one as in the other."""
    if value is None:
        return None
    if (
        not isinstance(value, dict)
        or set(value) != LANGUAGES
        or not all(isinstance(lines, list) and lines for lines in value.values())
        or len(value["cs"]) != len(value["en"])
    ):
        message = f"The seed gives {where} warnings that do not pair up in both languages"
        raise SeedError(message)
    return {language: [str(line) for line in lines] for language, lines in value.items()}


def _apply_products(
    session: Session, rows: list[dict[str, Any]] | None, dismissed: Dismissed, pictures: Path
) -> tuple[int, int]:
    """Write the supplement cards, leaving a card the keeper made their own alone.

    The drawing follows the file on every shipped card, as a species' photo does.
    """
    added = updated = 0
    for row in rows or []:
        code = row["code"]
        if (DISMISSED_PRODUCT, code) in dismissed:
            continue
        where = f"the supplement card {code}"
        topic = row.get("topic")
        groups = row.get("groups")
        if not isinstance(groups, list):
            message = f"The seed gives {where} no list of groups"
            raise SeedError(message)
        values: dict[str, Any] = {
            "name_i18n": _both(row.get("name"), where),
            "topic": None if topic is None else _enum(SupplementTopic, topic, code, "topic"),
            "groups": [
                group.value
                for group in SpeciesGroup
                if group in {_enum(SpeciesGroup, raw, code, "group") for raw in groups}
            ],
            "cautions_i18n": _cautions(row.get("cautions"), where),
            "sources": _sources(row.get("sources"), where),
        }
        if values["name_i18n"] is None:
            message = f"The seed gives {where} no name"
            raise SeedError(message)
        values.update({f"{name}_i18n": _both(row.get(name), where) for name in PRODUCT_TEXTS})
        picture = _picture(row.get("picture"), code, pictures)
        product = session.scalar(select(SupplementProduct).where(SupplementProduct.code == code))
        if product is None:
            session.add(SupplementProduct(code=code, picture=picture, **_shipped(values)))
            added += 1
            continue
        changed = _apply(product, values)
        if product.source is RecordSource.BUILTIN and product.picture != picture:
            product.picture = picture
            changed = True
        updated += int(changed)
    session.flush()
    return added, updated


def _apply_species_bedding(
    session: Session, data: dict[str, dict[str, Any]] | None, dismissed: Dismissed
) -> tuple[int, int]:
    """Write each species' layer: the mix, its depth and the note."""
    added = updated = 0
    for species_code, row in (data or {}).items():
        species = _species_for(session, species_code, dismissed, "species bedding")
        if species is None or (DISMISSED_BEDDING, species_code) in dismissed:
            continue
        mix_id: int | None = None
        mix_code = row.get("mix")
        if mix_code is not None and (DISMISSED_MIX, mix_code) not in dismissed:
            mix_id = session.scalar(select(SubstrateMix.id).where(SubstrateMix.code == mix_code))
            if mix_id is None:
                message = f"The bedding seed names an unknown mix for {species_code}: {mix_code}"
                raise SeedError(message)
        low, high = _depth(row.get("depth_cm"), species_code)
        values = {
            "mix_id": mix_id,
            "depth_min_cm": low,
            "depth_max_cm": high,
            "note_i18n": row.get("note"),
            "sources": _sources(row.get("sources"), f"the bedding of {species_code}"),
        }
        if mix_id is None and low is None and not values["note_i18n"]:
            message = f"The bedding seed says nothing about {species_code}"
            raise SeedError(message)
        line = session.scalar(select(SpeciesBedding).where(SpeciesBedding.species_id == species.id))
        if line is None:
            session.add(SpeciesBedding(species_id=species.id, **_shipped(values)))
            added += 1
            continue
        updated += int(_apply(line, values))
    session.flush()
    return added, updated


def _apply_species_substrates(
    session: Session, data: dict[str, list[dict[str, Any]]] | None, dismissed: Dismissed
) -> tuple[int, int]:
    """Write each species' verdict on each substrate, like its diet."""
    added = updated = 0
    for species_code, rows in (data or {}).items():
        species = _species_for(session, species_code, dismissed, "species substrate")
        if species is None:
            continue
        seen: set[str] = set()
        for row in rows:
            code = row["substrate"]
            if code in seen:
                message = f"The species substrate seed rates {code} twice for {species_code}"
                raise SeedError(message)
            seen.add(code)
            if (DISMISSED_SUBSTRATE, code) in dismissed or (
                DISMISSED_SPECIES_SUBSTRATE,
                substrate_key(species_code, code),
            ) in dismissed:
                continue
            substrate = session.scalar(select(Substrate).where(Substrate.code == code))
            if substrate is None:
                message = f"The species substrate seed names an unknown substrate: {code}"
                raise SeedError(message)
            values = {
                "rating": _rating(row.get("rating"), f"{species_code}/{code}"),
                "note_i18n": row.get("note"),
            }
            if values["rating"] is None:
                message = f"The species substrate seed gives {species_code}/{code} no rating"
                raise SeedError(message)
            line = session.scalar(
                select(SpeciesSubstrate).where(
                    SpeciesSubstrate.species_id == species.id,
                    SpeciesSubstrate.substrate_id == substrate.id,
                )
            )
            if line is None:
                session.add(
                    SpeciesSubstrate(
                        species_id=species.id, substrate_id=substrate.id, **_shipped(values)
                    )
                )
                added += 1
                continue
            updated += int(_apply(line, values))
    session.flush()
    return added, updated


def _verdict(value: Any, where: str) -> PlantVerdict:  # noqa: ANN401
    try:
        return PlantVerdict(value)
    except ValueError as error:
        message = f"The plant seed gives {where} a verdict it does not know: {value!r}"
        raise SeedError(message) from error


def _plant_values(row: dict[str, Any]) -> dict[str, Any]:
    code = row["code"]
    try:
        group = FoodGroup(row.get("group"))
    except ValueError as error:
        message = f"The plant seed puts {code} in a food group it does not know"
        raise SeedError(message) from error
    if group not in PLANT_GROUPS:
        message = f"The plant seed puts {code} in {group.value}, which no plant belongs to"
        raise SeedError(message)
    return {
        "latin": row.get("latin"),
        "name_i18n": row["name"],
        "food_group": group,
        "parts_i18n": row.get("parts"),
        "toxic": bool(row.get("toxic", False)),
        "note_i18n": row.get("note"),
        "sources": row.get("sources"),
    }


def _apply_plants(
    session: Session, rows: list[dict[str, Any]] | None, dismissed: Dismissed
) -> tuple[int, int]:
    """Write the plant catalogue, leaving what the keeper owns alone."""
    added = updated = 0
    for row in rows or []:
        code = row["code"]
        if (DISMISSED_PLANT, code) in dismissed:
            continue
        values = _plant_values(row)
        plant = session.scalar(select(Plant).where(Plant.code == code))
        if plant is None:
            session.add(Plant(code=code, **_shipped(values)))
            added += 1
            continue
        updated += int(_apply(plant, values))
    session.flush()
    return added, updated


def _apply_species_plants(
    session: Session, data: dict[str, list[dict[str, Any]]] | None, dismissed: Dismissed
) -> tuple[int, int]:
    """Write each species' verdict on each plant, like its substrates."""
    added = updated = 0
    for species_code, rows in (data or {}).items():
        species = _species_for(session, species_code, dismissed, "species plant")
        if species is None:
            continue
        seen: set[str] = set()
        for row in rows:
            code = row["plant"]
            if code in seen:
                message = f"The species plant seed rates {code} twice for {species_code}"
                raise SeedError(message)
            seen.add(code)
            if (DISMISSED_PLANT, code) in dismissed or (
                DISMISSED_SPECIES_PLANT,
                plant_key(species_code, code),
            ) in dismissed:
                continue
            plant = session.scalar(select(Plant).where(Plant.code == code))
            if plant is None:
                message = f"The species plant seed names an unknown plant: {code}"
                raise SeedError(message)
            values = {
                "verdict": _verdict(row.get("verdict"), f"{species_code}/{code}"),
                "note_i18n": row.get("note"),
            }
            line = session.scalar(
                select(SpeciesPlant).where(
                    SpeciesPlant.species_id == species.id, SpeciesPlant.plant_id == plant.id
                )
            )
            if line is None:
                session.add(
                    SpeciesPlant(species_id=species.id, plant_id=plant.id, **_shipped(values))
                )
                added += 1
                continue
            updated += int(_apply(line, values))
    session.flush()
    return added, updated


SUPPLEMENT_TEXTS: Final[tuple[str, ...]] = ("how", "young", "adult", "breeding", "note")


def _supplement_values(species_code: str, row: dict[str, Any]) -> dict[str, Any]:
    where = f"{species_code}/{row.get('topic')}"
    try:
        advice = SupplementAdvice(row["advice"])
    except (KeyError, ValueError) as error:
        message = f"The supplement seed gives {where} an advice it does not know"
        raise SeedError(message) from error
    sources = row.get("sources") or []
    if len(sources) < 2 or not all(
        isinstance(source, dict) and source.get("title") and source.get("url") for source in sources
    ):
        # The whole point of the file is that nothing in it rests on one voice.
        message = f"The supplement seed gives {where} fewer than two sources with a title and url"
        raise SeedError(message)
    values: dict[str, Any] = {f"{field}_i18n": row.get(field) for field in SUPPLEMENT_TEXTS}
    values["advice"] = advice
    values["sources"] = [{"title": str(s["title"]), "url": str(s["url"])} for s in sources]
    return values


def _apply_species_supplements(
    session: Session, data: dict[str, list[dict[str, Any]]] | None, dismissed: Dismissed
) -> tuple[int, int]:
    """Write each species' advice on each supplement, like its diet."""
    added = updated = 0
    for species_code, rows in (data or {}).items():
        species = _species_for(session, species_code, dismissed, "supplement")
        if species is None:
            continue
        seen: set[SupplementTopic] = set()
        for row in rows:
            try:
                topic = SupplementTopic(row["topic"])
            except (KeyError, ValueError) as error:
                message = (
                    f"The supplement seed gives {species_code} a topic it does not know: {row}"
                )
                raise SeedError(message) from error
            if topic in seen:
                message = f"The supplement seed advises {species_code} twice on {topic.value}"
                raise SeedError(message)
            seen.add(topic)
            if (DISMISSED_SUPPLEMENT, supplement_key(species_code, topic)) in dismissed:
                continue
            values = _supplement_values(species_code, row)
            line = session.scalar(
                select(SpeciesSupplement).where(
                    SpeciesSupplement.species_id == species.id, SpeciesSupplement.topic == topic
                )
            )
            if line is None:
                session.add(
                    SpeciesSupplement(species_id=species.id, topic=topic, **_shipped(values))
                )
                added += 1
                continue
            updated += int(_apply(line, values))
    session.flush()
    return added, updated


PHOTO_FIELDS: Final[tuple[str, ...]] = (
    "file",
    "title",
    "author",
    "license",
    "license_url",
    "source",
    "credit_line",
    # Where the picture was found, when it is not Wikimedia Commons.
    "site",
    # What it shows, when it is not the animal as fed: "adult", "preserved".
    "shows",
)
PHOTO_SHOWS: Final[frozenset[str]] = frozenset({"adult", "preserved"})
PHOTO_REQUIRED: Final[tuple[str, ...]] = ("file", "author", "license", "source")


def _photo_values(code: str, row: dict[str, Any], photos: Path) -> dict[str, str]:
    missing = [field for field in PHOTO_REQUIRED if not row.get(field)]
    if missing:
        message = f"The photo seed gives {code} no {', '.join(missing)}"
        raise SeedError(message)
    name = str(row["file"])
    if "/" in name or "\\" in name or not (photos / name).is_file():
        message = f"The photo seed names a picture for {code} that is not shipped: {name}"
        raise SeedError(message)
    return {field: str(row[field]) for field in PHOTO_FIELDS if row.get(field)}


def _apply_species_photos(
    session: Session, data: dict[str, dict[str, Any]] | None, dismissed: Dismissed, photos: Path
) -> int:
    """Put the shipped picture and its credit on each shipped species.

    The picture is not something the keeper edits, so it follows the file even
    on a species whose other fields the keeper has made their own. A species the
    keeper wrote themselves under a code the file names gets nothing.
    """
    updated = 0
    for code, row in (data or {}).items():
        species = _species_for(session, code, dismissed, "species photo")
        if species is None or species.source is not RecordSource.BUILTIN:
            continue
        values = _photo_values(code, row, photos)
        if species.photo != values:
            species.photo = values
            updated += 1
    session.flush()
    return updated


def _apply_plant_photos(
    session: Session, data: dict[str, dict[str, Any]] | None, dismissed: Dismissed, photos: Path
) -> int:
    """Put the shipped picture and its credit on each shipped plant, as on a species."""
    updated = 0
    for code, row in (data or {}).items():
        if (DISMISSED_PLANT, code) in dismissed:
            continue
        plant = session.scalar(select(Plant).where(Plant.code == code))
        if plant is None:
            message = f"The plant photo seed names an unknown plant: {code}"
            raise SeedError(message)
        if plant.source is not RecordSource.BUILTIN:
            continue
        values = _photo_values(code, row, photos)
        if plant.photo != values:
            plant.photo = values
            updated += 1
    session.flush()
    return updated


def _apply_feeder_photos(
    session: Session, data: dict[str, dict[str, Any]] | None, dismissed: Dismissed, photos: Path
) -> int:
    """Put the shipped picture and its credit on each shipped feeder species, as on a species."""
    updated = 0
    for code, row in (data or {}).items():
        if (DISMISSED_FEEDER, code) in dismissed:
            continue
        feeder = session.scalar(select(FeederSpecies).where(FeederSpecies.code == code))
        if feeder is None:
            message = f"The feeder photo seed names an unknown feeder species: {code}"
            raise SeedError(message)
        if feeder.source is not RecordSource.BUILTIN:
            continue
        values = _photo_values(code, row, photos)
        if values.get("shows") not in (None, *PHOTO_SHOWS):
            message = f"The feeder photo seed says the picture of {code} shows {values['shows']!r}"
            raise SeedError(message)
        if feeder.photo != values:
            feeder.photo = values
            updated += 1
    session.flush()
    return updated


def load_seed(session: Session, directory: Path | None = None) -> SeedReport:
    """Apply the shipped reference data; running it twice changes nothing.

    The shipped catalogue is checked against its manifest first: a folder that
    does not hold what the manifest lists is refused before anything is written.
    """
    if directory is None:
        try:
            catalogue = manifest()
        except CatalogueError as error:
            raise SeedError(str(error)) from error
        edition = catalogue.version
    else:
        edition = "local"
    source = directory or SEED_DIR
    gone = _dismissed(session)
    species_added, species_updated = _apply_species(session, _read(SPECIES_FILE, source), gone)
    genes_added, genes_updated = _apply_genes(session, _read(GENES_FILE, source), gone)
    combos_added = _apply_named_combos(session, _read(NAMED_COMBOS_FILE, source), gone)
    rules_added, rules_updated = _apply_housing_rules(
        session, _read(HOUSING_RULES_FILE, source), gone
    )
    feeders_added, feeders_updated = _apply_feeder_species(
        session, _read(FEEDER_SPECIES_FILE, source), gone
    )
    items_added, items_updated = _apply_feeder_items(
        session, _read(FEEDER_ITEMS_FILE, source), gone
    )
    climate_added = _apply_climate_targets(session, _read(CLIMATE_FILE, source), gone)
    diet_added, diet_updated = _apply_species_diet(session, _read(DIET_FILE, source), gone)
    substrates_added, substrates_updated = _apply_substrates(
        session, _read(SUBSTRATES_FILE, source), gone, PICTURES_DIR
    )
    components_added, components_updated = _apply_components(
        session, _read(COMPONENTS_FILE, source), PICTURES_DIR
    )
    mixes_added, mixes_updated = _apply_mixes(session, _read(MIXES_FILE, source), gone)
    bedding_added, bedding_updated = _apply_species_bedding(
        session, _read(BEDDING_FILE, source), gone
    )
    products_added, products_updated = _apply_products(
        session, _read(PRODUCTS_FILE, source), gone, PRODUCT_PICTURES_DIR
    )
    ratings_added, ratings_updated = _apply_species_substrates(
        session, _read(SPECIES_SUBSTRATE_FILE, source), gone
    )
    plants_added, plants_updated = _apply_plants(session, _read(PLANTS_FILE, source), gone)
    verdicts_added, verdicts_updated = _apply_species_plants(
        session, _read(SPECIES_PLANT_FILE, source), gone
    )
    supplements_added, supplements_updated = _apply_species_supplements(
        session, _read(SUPPLEMENT_FILE, source), gone
    )
    photos_updated = _apply_species_photos(
        session, _read(SPECIES_PHOTOS_FILE, source), gone, PHOTOS_DIR
    )
    photos_updated += _apply_plant_photos(
        session, _read(PLANT_PHOTOS_FILE, source), gone, PLANT_PHOTOS_DIR
    )
    photos_updated += _apply_feeder_photos(
        session, _read(FEEDER_PHOTOS_FILE, source), gone, FEEDER_PHOTOS_DIR
    )
    lines_added, lines_updated, pairs_added, pairs_updated = _apply_gene_lines(
        session, _read(GENE_LINES_FILE, source), gone
    )

    report = SeedReport(
        photos_updated=photos_updated,
        components_added=components_added,
        components_updated=components_updated,
        mixes_added=mixes_added,
        mixes_updated=mixes_updated,
        bedding_added=bedding_added,
        bedding_updated=bedding_updated,
        products_added=products_added,
        products_updated=products_updated,
        supplements_added=supplements_added,
        supplements_updated=supplements_updated,
        plants_added=plants_added,
        plants_updated=plants_updated,
        plant_verdicts_added=verdicts_added,
        plant_verdicts_updated=verdicts_updated,
        substrates_added=substrates_added,
        substrates_updated=substrates_updated,
        ratings_added=ratings_added,
        ratings_updated=ratings_updated,
        diet_added=diet_added,
        diet_updated=diet_updated,
        climate_targets_added=climate_added,
        species_added=species_added,
        species_updated=species_updated,
        genes_added=genes_added,
        genes_updated=genes_updated,
        combos_added=combos_added,
        gene_lines_added=lines_added,
        gene_lines_updated=lines_updated,
        line_pairs_added=pairs_added,
        line_pairs_updated=pairs_updated,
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
                "catalogue_version": edition,
                "species_added": species_added,
                "species_updated": species_updated,
                "genes_added": genes_added,
                "genes_updated": genes_updated,
                "combos_added": combos_added,
                "gene_lines_added": lines_added,
                "gene_lines_updated": lines_updated,
                "line_pairs_added": pairs_added,
                "line_pairs_updated": pairs_updated,
                "rules_added": rules_added,
                "rules_updated": rules_updated,
                "feeder_species_added": feeders_added,
                "feeder_species_updated": feeders_updated,
                "feeder_items_added": items_added,
                "feeder_items_updated": items_updated,
                "climate_targets_added": climate_added,
                "diet_added": diet_added,
                "diet_updated": diet_updated,
                "substrates_added": substrates_added,
                "substrates_updated": substrates_updated,
                "ratings_added": ratings_added,
                "ratings_updated": ratings_updated,
                "plants_added": plants_added,
                "plants_updated": plants_updated,
                "plant_verdicts_added": verdicts_added,
                "plant_verdicts_updated": verdicts_updated,
                "supplements_added": supplements_added,
                "supplements_updated": supplements_updated,
                "components_added": components_added,
                "components_updated": components_updated,
                "mixes_added": mixes_added,
                "mixes_updated": mixes_updated,
                "bedding_added": bedding_added,
                "bedding_updated": bedding_updated,
                "products_added": products_added,
                "products_updated": products_updated,
                "photos_updated": photos_updated,
            },
        )
    return report
