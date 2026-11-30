"""The data model described in the specification, section 5."""

from __future__ import annotations

from datetime import UTC, datetime
from datetime import date as DateValue  # noqa: N812
from decimal import Decimal
from typing import Any, Final

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    Enum,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.catalogue_keys import MAX_KEY_LENGTH, SYNC_ID_LENGTH, new_sync_id
from app.columns import Money, UtcDateTime
from app.enums import (
    Activity,
    AnimalStatus,
    AxisLabelling,
    Brumation,
    CircuitKind,
    CitesAppendix,
    ColonyChoreKind,
    ColonyKind,
    CompartmentKind,
    Confidence,
    DietRole,
    DocumentKind,
    EnclosureKind,
    EntityRole,
    EntityScope,
    EuAnnex,
    EventType,
    ExpenseCategory,
    Experience,
    FeederKind,
    FoodGroup,
    GenotypeIssue,
    HatchPrecision,
    Inheritance,
    IssueZygosity,
    MaintenanceAction,
    MaintenanceKind,
    Origin,
    PairingEventType,
    PairingStatus,
    PlacementReason,
    PlantVerdict,
    RecordSource,
    ReminderKind,
    SaleChannel,
    Season,
    Sex,
    SpeciesGroup,
    StockReason,
    SubstrateRating,
    SupplementAdvice,
    SupplementTopic,
    TemplateKind,
    TemplateSource,
    UvbNeed,
    WishKind,
    WishNoteKind,
    WishOfferStatus,
    WishPriority,
    WishStatus,
    Zygosity,
)

# One invariant instead of one branch per scope: exactly one target is set,
# a shelf or a column only ever comes with a rack, and the scope has to name
# the target that is actually set. Spelled out branch by branch this was sixty
# clauses nobody could read, and a wrong one would have let a binding point at
# two places at once.
BINDING_TARGET_SQL: Final[str] = """
(
  (room_id IS NOT NULL) + (cabinet_id IS NOT NULL) + (compartment_id IS NOT NULL)
  + (circuit_id IS NOT NULL) + (rack_id IS NOT NULL) + (enclosure_id IS NOT NULL)
) = 1
AND (shelf IS NULL OR rack_id IS NOT NULL)
AND ("column" IS NULL OR rack_id IS NOT NULL)
AND (shelf IS NULL OR "column" IS NULL)
AND scope = CASE
  WHEN enclosure_id IS NOT NULL THEN 'enclosure'
  WHEN rack_id IS NOT NULL AND shelf IS NOT NULL THEN 'shelf'
  WHEN rack_id IS NOT NULL AND "column" IS NOT NULL THEN 'column'
  WHEN rack_id IS NOT NULL THEN 'rack'
  WHEN compartment_id IS NOT NULL THEN 'compartment'
  WHEN cabinet_id IS NOT NULL THEN 'cabinet'
  WHEN circuit_id IS NOT NULL THEN 'circuit'
  ELSE 'room'
END
"""


def enum_column(enum: type, **kwargs: Any) -> Any:  # noqa: ANN401
    """Return a column storing an enumeration by value, checked by the database."""
    return mapped_column(
        Enum(enum, native_enum=False, values_callable=lambda e: [member.value for member in e]),
        **kwargs,
    )


def _now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Declarative base with the timestamps every table carries."""

    type_annotation_map = {  # noqa: RUF012
        dict[str, str]: JSON,
        Decimal: Money,
        datetime: UtcDateTime,
        DateValue: Date,
    }

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, default=_now, onupdate=_now, nullable=False
    )


class SyncIdentity:
    """The identity a row keeps wherever a copy of it goes.

    The integer `id` is this database's own number for the row and every link
    between tables uses it, but a second device numbers its rows from one as
    well, so two collections could never be put together by it. `sync_id` is a
    random UUID given when the row is written, the same in a backup, an export
    and any device the row is ever copied to. It never changes and is never
    shown: a keeper sees names and codes, and a URL carries the `id`.

    The default is set by SQLAlchemy rather than by the database, so it covers
    the ORM and a Core `insert()` alike; a statement written out as text gets
    no default and is refused by NOT NULL instead of storing a row without one.
    """

    sync_id: Mapped[str] = mapped_column(
        String(SYNC_ID_LENGTH), nullable=False, unique=True, index=True, default=new_sync_id
    )


class CatalogIdentity(SyncIdentity):
    """The key a row of the shipped catalogue is found by, besides its sync identity.

    `catalog_key` is the key of the record in the catalogue files (see
    app/catalogue_keys.py): the seed finds the row by it, whatever its name or
    its place in the file. A row the keeper wrote has none. A row that has one
    has the sync identity derived from it, the same in every install.
    """

    catalog_key: Mapped[str | None] = mapped_column(
        String(MAX_KEY_LENGTH), nullable=True, unique=True, index=True
    )


class Reference(CatalogIdentity):
    """What every table of shipped reference data carries.

    The add-on ships species, genes, housing rules and feeder sizes, and the
    files that carry them say, in as many words, to adjust the numbers to your
    own practice. Until now the seed read those files on every start and put
    each row back the way it shipped, so any such adjustment survived until the
    next restart.

    `source` says who the row belongs to and `customised` says whether the
    keeper has touched a shipped one. The seed writes rows that are missing,
    updates shipped rows nobody has touched, and leaves everything else alone.
    """

    source: Mapped[RecordSource] = enum_column(
        RecordSource,
        nullable=False,
        default=RecordSource.OWN,
        server_default=RecordSource.OWN.value,
    )
    customised: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("0")
    )


class Species(Reference, Base):
    """A kept species: the defaults derived from it, and the care sheet.

    Everything below `incubation_days_max` is the profile, and all of it is
    optional. A keeper adding the species they actually keep should not have to
    know its maximum recorded lifespan to write it down, and a figure nobody
    could corroborate is better left empty than guessed: the card says "not
    known", which is true, rather than a number, which might not be.

    The two feeding intervals are the exception, because they are not a claim
    about the animal but the spacing of a reminder, and a reminder with no
    spacing is not a reminder.
    """

    # No check constraints on this table, for the reason `enclosure` has none:
    # adding one to an existing SQLite table means rebuilding it, and `animal`,
    # `gene`, `housing_rule`, `climate_target` and `named_combo` all point here.
    # That a minimum is not above its maximum is checked where the values are
    # written - the form and the seed loader - and covered by tests.
    __tablename__ = "species"

    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name_i18n: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    latin: Mapped[str] = mapped_column(String(128), nullable=False)
    uid_prefix: Mapped[str] = mapped_column(String(8), unique=True, nullable=False)
    group: Mapped[SpeciesGroup] = enum_column(
        SpeciesGroup, nullable=False, default=SpeciesGroup.OTHER
    )
    feed_interval_juvenile_days: Mapped[int] = mapped_column(Integer, nullable=False)
    feed_interval_adult_days: Mapped[int] = mapped_column(Integer, nullable=False)
    incubation_temp_c: Mapped[float | None] = mapped_column(nullable=True)
    incubation_days_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    incubation_days_max: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # How big it gets and how long it lives, so a card can say whether the
    # animal in the box is grown and what the keeper is signing up for.
    adult_length_mm_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    adult_length_mm_max: Mapped[int | None] = mapped_column(Integer, nullable=True)
    adult_weight_g_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    adult_weight_g_max: Mapped[int | None] = mapped_column(Integer, nullable=True)
    lifespan_years_typical: Mapped[int | None] = mapped_column(Integer, nullable=True)
    lifespan_years_max: Mapped[int | None] = mapped_column(Integer, nullable=True)
    activity: Mapped[Activity | None] = enum_column(Activity, nullable=True)
    # Ultraviolet in tenths of an index, the unit the Ferguson zones are given
    # in, so 2.9 to 7.4 survives being written down.
    uvb: Mapped[UvbNeed | None] = enum_column(UvbNeed, nullable=True)
    uvi_min_tenths: Mapped[int | None] = mapped_column(Integer, nullable=True)
    uvi_max_tenths: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # A tortoise does not shed its skin and a snake has no carapace to measure,
    # so the quick log asks each species only what it can answer.
    sheds: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    brumation: Mapped[Brumation | None] = enum_column(Brumation, nullable=True)
    experience: Mapped[Experience | None] = enum_column(Experience, nullable=True)
    # Recorded as fact, never as advice. What the listing means for a keeper
    # depends on where they live and on the animal's papers, and the card says
    # so rather than pretending to know.
    cites: Mapped[CitesAppendix] = enum_column(
        CitesAppendix, nullable=False, default=CitesAppendix.NONE
    )
    eu_annex: Mapped[EuAnnex] = enum_column(EuAnnex, nullable=False, default=EuAnnex.NONE)
    legal_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    # {"cs": {"overview": ..., "housing": ...}, "en": {...}}. Prose belongs in
    # one document rather than sixteen columns, because which sections a species
    # needs is not the same for a tortoise and a centipede.
    care_i18n: Mapped[dict[str, dict[str, str]] | None] = mapped_column(JSON, nullable=True)
    # [{"title": ..., "url": ...}]. Every figure on the card came from somewhere,
    # and a keeper who disagrees with one is entitled to see where.
    sources: Mapped[list[dict[str, str]] | None] = mapped_column(JSON, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The picture shipped for the species and its credit: `file` in
    # static/species, `author`, `license`, `license_url`, `source`, and an
    # exact `credit_line` where the author asked for one.
    photo: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)


class SpeciesDiet(Reference, Base):
    """What one species makes of one group of food.

    The verdict is on the group, never on a single item, so a feeder added next
    year arrives with an answer: a new roach is `insect_hard`, and whatever the
    bearded dragon thinks of those it thinks of this one. A species' rows are a
    closed list - the feed form offers what they name and nothing else - and a
    species with no rows at all is offered everything, because nobody has said
    what it eats. `never` is for a group a keeper might reach for, with the
    reason in the note.
    """

    __tablename__ = "species_diet"
    __table_args__ = (UniqueConstraint("species_id", "food_group", name="uq_species_diet_group"),)

    species_id: Mapped[int] = mapped_column(ForeignKey("species.id"), nullable=False, index=True)
    food_group: Mapped[FoodGroup] = enum_column(FoodGroup, nullable=False)
    role: Mapped[DietRole] = enum_column(DietRole, nullable=False)
    note_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)


class Substrate(Reference, Base):
    """Something the floor of a box or terrarium is covered with.

    A substrate can carry a verdict of its own that holds for every species
    nobody has said otherwise about. Cedar is the reason: its oils are harmful
    to every animal the add-on keeps, and twenty-one identical lines saying so
    would be twenty-one places for one of them to be forgotten.
    """

    __tablename__ = "substrate"

    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name_i18n: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    default_rating: Mapped[SubstrateRating | None] = enum_column(SubstrateRating, nullable=True)
    note_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    # The drawing on its card, a file in static/substrates. One the keeper
    # wrote down has none and the card shows its initial instead.
    picture: Mapped[str | None] = mapped_column(String(64), nullable=True)


class SpeciesSubstrate(Reference, Base):
    """What one species makes of one substrate, where it differs from nothing.

    A line here overrides the substrate's own verdict for this species. A
    substrate with neither is not known for the species.
    """

    __tablename__ = "species_substrate"
    __table_args__ = (
        UniqueConstraint("species_id", "substrate_id", name="uq_species_substrate_pair"),
    )

    species_id: Mapped[int] = mapped_column(ForeignKey("species.id"), nullable=False, index=True)
    substrate_id: Mapped[int] = mapped_column(
        ForeignKey("substrate.id"), nullable=False, index=True
    )
    rating: Mapped[SubstrateRating] = enum_column(SubstrateRating, nullable=False)
    note_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)


class SubstrateComponent(Reference, Base):
    """One thing a substrate mix is made of: topsoil, washed sand, coco fibre.

    A component is not a substrate a species is rated on. Nobody keeps an
    animal on charcoal alone, yet a planted vivarium mix is a sixth charcoal,
    so the mixes name their parts from a list of their own.
    """

    __tablename__ = "substrate_component"

    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name_i18n: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    picture: Mapped[str | None] = mapped_column(String(64), nullable=True)


class SubstrateMix(Reference, Base):
    """A recipe for the floor: which components, in what share, how deep.

    The shares are ranges, because that is what the sources give: one keeper's
    desert mix is half sand, another's a third. The calculator starts from the
    middle of each range and says when a keeper's own share leaves it.
    """

    __tablename__ = "substrate_mix"

    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name_i18n: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    depth_min_cm: Mapped[float | None] = mapped_column(nullable=True)
    depth_max_cm: Mapped[float | None] = mapped_column(nullable=True)
    prepare_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    drainage_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    suits_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    avoid_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    sources: Mapped[list[dict[str, str]] | None] = mapped_column(JSON, nullable=True)


class SubstrateMixPart(CatalogIdentity, Base):
    """One component of a mix and the share of the volume it takes."""

    __tablename__ = "substrate_mix_part"
    __table_args__ = (
        UniqueConstraint("mix_id", "component_id", name="uq_substrate_mix_part_component"),
    )

    mix_id: Mapped[int] = mapped_column(ForeignKey("substrate_mix.id"), nullable=False, index=True)
    component_id: Mapped[int] = mapped_column(
        ForeignKey("substrate_component.id"), nullable=False, index=True
    )
    share_min_pct: Mapped[int] = mapped_column(Integer, nullable=False)
    share_max_pct: Mapped[int] = mapped_column(Integer, nullable=False)
    # The order the recipe lists them in: the base first.
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class SpeciesBedding(Reference, Base):
    """What the floor of one species' enclosure is made of, and how deep.

    One row per species, and only where the sources say something: the mix it
    is kept on, the depth of the layer, or a note where the sources agree on
    the kind of floor but not on a recipe. The ratings of single substrates
    stay in `species_substrate`; this is the layer as a whole.
    """

    __tablename__ = "species_bedding"

    species_id: Mapped[int] = mapped_column(
        ForeignKey("species.id"), unique=True, nullable=False, index=True
    )
    mix_id: Mapped[int | None] = mapped_column(
        ForeignKey("substrate_mix.id"), nullable=True, index=True
    )
    depth_min_cm: Mapped[float | None] = mapped_column(nullable=True)
    depth_max_cm: Mapped[float | None] = mapped_column(nullable=True)
    note_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    sources: Mapped[list[dict[str, str]] | None] = mapped_column(JSON, nullable=True)


class Plant(Reference, Base):
    """A plant a keeper picks for an animal, or has to keep out of its pen.

    `toxic` marks the plants that harm whatever eats them - a foxglove, a yew -
    as against those that are only a poor food for some species, like iceberg
    lettuce for a tortoise. The poisonous ones are the list a keeper checks an
    outdoor pen against.
    """

    __tablename__ = "plant"

    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    latin: Mapped[str | None] = mapped_column(String(96), nullable=True)
    name_i18n: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    food_group: Mapped[FoodGroup] = enum_column(FoodGroup, nullable=False)
    parts_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    toxic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("0")
    )
    note_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    # A title and a link per source, as on a species.
    sources: Mapped[list[dict[str, str]] | None] = mapped_column(JSON, nullable=True)
    # The picture shipped for the plant and its credit, as on a species.
    photo: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)


class SpeciesPlant(Reference, Base):
    """What one species makes of one plant.

    A plant with no line for a species is not known for it. It is offered in
    the feed form only to a species nobody has rated any plant for.
    """

    __tablename__ = "species_plant"
    __table_args__ = (UniqueConstraint("species_id", "plant_id", name="uq_species_plant_pair"),)

    species_id: Mapped[int] = mapped_column(ForeignKey("species.id"), nullable=False, index=True)
    plant_id: Mapped[int] = mapped_column(ForeignKey("plant.id"), nullable=False, index=True)
    verdict: Mapped[PlantVerdict] = enum_column(PlantVerdict, nullable=False)
    note_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)


class SpeciesSupplement(Reference, Base):
    """What one species is given of one supplement, as the sources say.

    One row per topic: calcium, vitamin D3, a multivitamin, thiamine, and
    gut-loading of feeder insects. How often is written per stage of life,
    because that is how every source puts it - daily for a hatchling, twice a
    week for an adult - and the advice for a gravid female is often the whole
    reason the row exists. A topic with no row is one nobody has written down,
    which is not the same as "not needed"; that is an advice of its own.
    """

    __tablename__ = "species_supplement"
    __table_args__ = (UniqueConstraint("species_id", "topic", name="uq_species_supplement_topic"),)

    species_id: Mapped[int] = mapped_column(ForeignKey("species.id"), nullable=False, index=True)
    topic: Mapped[SupplementTopic] = enum_column(SupplementTopic, nullable=False)
    advice: Mapped[SupplementAdvice] = enum_column(SupplementAdvice, nullable=False)
    how_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    young_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    adult_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    breeding_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    note_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    # The sources the advice was read in, each {"title", "url"}.
    sources: Mapped[list[dict[str, str]] | None] = mapped_column(JSON, nullable=True)


class SupplementProduct(Reference, Base):
    """A supplement as a keeper buys it: a tub of plain calcium, a D3 powder, a cuttlebone.

    The species' advice says calcium, twice a week; this says what a tub of
    calcium is, whom it suits, how it is dusted on, how long it keeps, what to
    read on its label and what to watch out for. `topic` ties it to the advice
    on the same topic, so a species' card can point from "give calcium" to the
    tubs that give it. Water drops and vitamin C have no topic of their own.
    """

    __tablename__ = "supplement_product"

    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name_i18n: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    topic: Mapped[SupplementTopic | None] = enum_column(SupplementTopic, nullable=True)
    about_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    for_whom_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    how_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    storage_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    label_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    # {"cs": [line, ...], "en": [...]}: short lines, one warning each.
    cautions_i18n: Mapped[dict[str, list[str]] | None] = mapped_column(JSON, nullable=True)
    # The groups of species whose card suggests it, as SpeciesGroup values: a
    # limestone block answers calcium for a tortoise, not for a gecko. An
    # empty list is a card no species' card suggests - D3 drops, which the
    # sources keep for a vet.
    groups: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    # The drawing on its card, a file in static/supplements.
    picture: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sources: Mapped[list[dict[str, str]] | None] = mapped_column(JSON, nullable=True)


class SeedDismissal(SyncIdentity, Base):
    """A shipped row the keeper took away, so the next start does not put it back.

    The seed adds whatever the files name and the database lacks, which is how
    a new edition of the catalogue reaches an existing install. Without this a
    keeper who removed the shipped species they will never keep, or a line of a
    diet they disagree with, found it back after every restart. `key` is the
    row's natural key as the seed files spell it: a species code, or a species
    code and a food group joined by a colon.
    """

    __tablename__ = "seed_dismissal"
    __table_args__ = (UniqueConstraint("kind", "key", name="uq_seed_dismissal_kind_key"),)

    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    key: Mapped[str] = mapped_column(String(160), nullable=False)


class GeneComplex(Reference, Base):
    """Genes that are alleles of one another: one locus, two places on it.

    An animal carries at most two genes of a complex, and the calculator
    crosses them as one locus, so Spider Woma with a normal gives Spider or
    Woma and never both or neither. `pair_name` is the name the hobby gives any
    two alleles of the complex (Lesser with Mojave, Mojave with Russo: BEL),
    with or without two copies of one gene; a named combination of the very
    pair still wins.
    """

    __tablename__ = "gene_complex"
    __table_args__ = (UniqueConstraint("species_id", "name", name="uq_gene_complex_name"),)

    species_id: Mapped[int] = mapped_column(ForeignKey("species.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    # The gene of the genome where a paper places it (TYR, EDNRB2), if one does.
    locus: Mapped[str | None] = mapped_column(String(32), nullable=True)
    pair_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pair_includes_super: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("0")
    )
    note_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    # The sources it was read in, each {"title", "url"}.
    sources: Mapped[list[dict[str, str]] | None] = mapped_column(JSON, nullable=True)


class Gene(Reference, Base):
    """One gene of one species."""

    __tablename__ = "gene"
    __table_args__ = (UniqueConstraint("species_id", "name", name="uq_gene_species_name"),)

    species_id: Mapped[int] = mapped_column(ForeignKey("species.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    abbrev: Mapped[str | None] = mapped_column(String(16), nullable=True)
    inheritance: Mapped[Inheritance] = enum_column(Inheritance, nullable=False)
    # The complex the gene is an allele of; none means a locus of its own.
    complex_id: Mapped[int | None] = mapped_column(
        ForeignKey("gene_complex.id"), nullable=True, index=True
    )
    # The hobby name several genes or lines go by, so that the lines of one
    # name can be told apart: every axanthic gene says "axanthic", and Desert
    # Ghost says it too because one gene covers several lines. A gene with no
    # group is one whose origin makes no difference to a pairing.
    line_group: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    # Who first produced it and when, as the sources give it.
    produced_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    produced_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # The sources it was read in, each {"title", "url"}. One source is one
    # voice; the gene is still shipped, and a screen can say so.
    sources: Mapped[list[dict[str, str]] | None] = mapped_column(JSON, nullable=True)
    # Withdrawn from the catalogue: kept for the animals that name it, never
    # offered for a new one.
    deprecated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("0")
    )
    # Where what the gene is, genetically, is itself in doubt (Desert Ghost:
    # one gene or several), and where that was read. Empty when it is not.
    dispute_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    dispute_sources: Mapped[list[dict[str, str]] | None] = mapped_column(JSON, nullable=True)


class GeneAlias(Reference, Base):
    """Another name a gene is sold under: Black Axanthic for Axanthic (TSK).

    The keeper types what the seller wrote, and the picker finds the gene by
    it. `folded` is the name as it is compared - case, accents and punctuation
    left out (app.catalogue_keys.fold) - and a live alias is unique by it
    within its species, so an alias never means two genes. A withdrawn one
    keeps its row and its key, and gives its name up. `line` is the line of
    the gene an alias means, where it names one (Bell Line DG).
    """

    __tablename__ = "gene_alias"
    __table_args__ = (
        Index(
            "uq_gene_alias_folded",
            "species_id",
            "folded",
            unique=True,
            sqlite_where=text("deprecated = 0"),
        ),
    )

    species_id: Mapped[int] = mapped_column(ForeignKey("species.id"), nullable=False, index=True)
    gene_id: Mapped[int] = mapped_column(ForeignKey("gene.id"), nullable=False, index=True)
    line_id: Mapped[int | None] = mapped_column(
        ForeignKey("gene_line.id"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    folded: Mapped[str] = mapped_column(String(64), nullable=False)
    # Where the alias was read, each {"title", "url"}; none means the gene's own sources.
    sources: Mapped[list[dict[str, str]] | None] = mapped_column(JSON, nullable=True)
    deprecated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("0")
    )


class ComboWarning(Reference, Base):
    """What the hobby reports about one genotype: a gene, or two genes together.

    Super Spider, Spider with Champagne, a female Desert. The calculator marks
    the outcomes it matches and removes none: what is reported, how firmly and
    where is the keeper's to weigh. `sex` narrows a warning that only concerns
    one sex, such as the infertility of Desert females.
    """

    __tablename__ = "combo_warning"
    __table_args__ = (
        CheckConstraint(
            "(gene_b_id IS NULL) = (zygosity_b IS NULL)", name="ck_combo_warning_second_gene"
        ),
        CheckConstraint("sex IS NULL OR sex IN ('M', 'F')", name="ck_combo_warning_sex"),
    )

    species_id: Mapped[int] = mapped_column(ForeignKey("species.id"), nullable=False, index=True)
    kind: Mapped[GenotypeIssue] = enum_column(GenotypeIssue, nullable=False)
    gene_a_id: Mapped[int] = mapped_column(ForeignKey("gene.id"), nullable=False, index=True)
    zygosity_a: Mapped[IssueZygosity] = enum_column(IssueZygosity, nullable=False)
    gene_b_id: Mapped[int | None] = mapped_column(ForeignKey("gene.id"), nullable=True, index=True)
    zygosity_b: Mapped[IssueZygosity | None] = enum_column(IssueZygosity, nullable=True)
    sex: Mapped[Sex | None] = enum_column(Sex, nullable=True)
    text_i18n: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    confidence: Mapped[Confidence] = enum_column(
        Confidence,
        nullable=False,
        default=Confidence.MEDIUM,
        server_default=Confidence.MEDIUM.value,
    )
    sources: Mapped[list[dict[str, str]] | None] = mapped_column(JSON, nullable=True)


class GeneLine(Reference, Base):
    """A line of one gene: a strain a breeder built, such as the Bell line of Desert Ghost.

    The hobby sells a gene under one name although it came out of several
    breeding projects, and whether two animals of that name can produce a
    visual depends on whether their lines are the same gene. A line is
    recorded for the genes where that is in doubt.
    """

    __tablename__ = "gene_line"
    __table_args__ = (UniqueConstraint("gene_id", "name", name="uq_gene_line_name"),)

    gene_id: Mapped[int] = mapped_column(ForeignKey("gene.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    note_i18n: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    # The sources the line was read in, each {"title", "url"}.
    sources: Mapped[list[dict[str, str]] | None] = mapped_column(JSON, nullable=True)


class GeneLineCompatible(Reference, Base):
    """Two lines of one gene that are known to be the same locus.

    Stored once, the smaller identifier first. A pair that is not here is not
    known to be compatible, which for a keeper deciding on a purchase is the
    same as incompatible until somebody proves otherwise.
    """

    __tablename__ = "gene_line_compatible"
    __table_args__ = (
        UniqueConstraint("line_a_id", "line_b_id", name="uq_gene_line_compatible_pair"),
        CheckConstraint("line_a_id < line_b_id", name="ck_gene_line_compatible_order"),
    )

    line_a_id: Mapped[int] = mapped_column(ForeignKey("gene_line.id"), nullable=False, index=True)
    line_b_id: Mapped[int] = mapped_column(ForeignKey("gene_line.id"), nullable=False, index=True)
    # How firmly the hobby backs it: a pair crossed and hatched, a statement
    # several breeders agree on, or one breeder's report.
    confidence: Mapped[Confidence] = enum_column(
        Confidence,
        nullable=False,
        default=Confidence.MEDIUM,
        server_default=Confidence.MEDIUM.value,
    )
    # The sources it was read in, each {"title", "url"}.
    sources: Mapped[list[dict[str, str]] | None] = mapped_column(JSON, nullable=True)


class NamedCombo(Reference, Base):
    """A pair of genes that the hobby knows under its own name."""

    __tablename__ = "named_combo"
    __table_args__ = (UniqueConstraint("gene_a_id", "gene_b_id", name="uq_named_combo_pair"),)

    gene_a_id: Mapped[int] = mapped_column(ForeignKey("gene.id"), nullable=False, index=True)
    gene_b_id: Mapped[int] = mapped_column(ForeignKey("gene.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    # The sources the name was read in, each {"title", "url"}.
    sources: Mapped[list[dict[str, str]] | None] = mapped_column(JSON, nullable=True)


class Room(SyncIdentity, Base):
    """A room the housing stands in.

    A room exists so a reading that is true for everything in it — the ambient
    temperature the whole breeding room is cooled to over winter — is recorded
    once instead of on every box.
    """

    __tablename__ = "room"

    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class Cabinet(SyncIdentity, Base):
    """A cabinet, measured in millimetres so it can be drawn as it stands.

    Two of three cabinets in a keeper's flat are not racks: they mix a
    terrarium, an incubator, a column of boxes and a compartment full of
    wiring. The cabinet is only the outer box; what it holds is a compartment.
    """

    __tablename__ = "cabinet"
    __table_args__ = (
        CheckConstraint("width_mm BETWEEN 100 AND 10000", name="ck_cabinet_width"),
        CheckConstraint("height_mm BETWEEN 100 AND 5000", name="ck_cabinet_height"),
        CheckConstraint("panel_mm BETWEEN 0 AND 100", name="ck_cabinet_panel"),
        CheckConstraint("plinth_mm BETWEEN 0 AND 500", name="ck_cabinet_plinth"),
    )

    name: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    room_id: Mapped[int | None] = mapped_column(ForeignKey("room.id"), nullable=True, index=True)
    width_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    height_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    # A recess is rarely square: one keeper's cabinet is 560 deep on the left
    # and 460 on the right. Both are stored; an elevation shows neither.
    depth_front_mm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    depth_back_mm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    panel_mm: Mapped[int] = mapped_column(Integer, nullable=False, default=18)
    plinth_mm: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    location: Mapped[str | None] = mapped_column(String(128), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class Compartment(SyncIdentity, Base):
    """One opening in a cabinet, placed and sized in millimetres.

    The origin is the inner bottom left corner of the cabinet and y grows
    upwards, the way a keeper reads a drawing: the floor of a terrarium sits at
    1000 mm. A drawing flips it, the database does not.
    """

    __tablename__ = "compartment"
    __table_args__ = (
        UniqueConstraint("cabinet_id", "level", "column", name="uq_compartment_place"),
        UniqueConstraint("enclosure_id", name="uq_compartment_enclosure"),
        UniqueConstraint("rack_id", name="uq_compartment_rack"),
        CheckConstraint(
            "enclosure_id IS NULL OR rack_id IS NULL", name="ck_compartment_single_target"
        ),
        CheckConstraint("width_mm > 0 AND height_mm > 0", name="ck_compartment_size"),
        CheckConstraint("x_mm >= 0 AND y_mm >= 0", name="ck_compartment_origin"),
    )

    cabinet_id: Mapped[int] = mapped_column(ForeignKey("cabinet.id"), nullable=False, index=True)
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    column: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    kind: Mapped[CompartmentKind] = enum_column(CompartmentKind, nullable=False)
    label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    x_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    y_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    width_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    height_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    enclosure_id: Mapped[int | None] = mapped_column(ForeignKey("enclosure.id"), nullable=True)
    rack_id: Mapped[int | None] = mapped_column(ForeignKey("rack.id"), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class Rack(SyncIdentity, Base):
    """A grid of boxes: so many shelves, and columns that may differ.

    Every position in the grid is an enclosure of its own, so a box can be
    empty, can carry its own sensors and can be labelled the way the keeper
    labels it. How many columns there are and how wide each one is lives in
    RackColumn, because one rack often mixes two box models side by side.

    The height of a box is the shelf pitch less the shelf itself, so nothing
    derivable is stored: the reserve left at the top of a compartment is the
    compartment's height less the shelves the rack actually uses.
    """

    __tablename__ = "rack"
    __table_args__ = (
        CheckConstraint("shelf_count BETWEEN 1 AND 40", name="ck_rack_shelf_count"),
        CheckConstraint("shelf_pitch_mm BETWEEN 10 AND 1000", name="ck_rack_shelf_pitch"),
        CheckConstraint(
            "shelf_thickness_mm BETWEEN 0 AND 100 AND shelf_thickness_mm < shelf_pitch_mm",
            name="ck_rack_shelf_thickness",
        ),
        CheckConstraint("divider_mm BETWEEN 0 AND 100", name="ck_rack_divider"),
    )

    name: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    room_id: Mapped[int | None] = mapped_column(ForeignKey("room.id"), nullable=True, index=True)
    shelf_count: Mapped[int] = mapped_column(Integer, nullable=False)
    shelf_pitch_mm: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    shelf_thickness_mm: Mapped[int] = mapped_column(Integer, nullable=False, default=18)
    divider_mm: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    shelf_labelling: Mapped[AxisLabelling] = enum_column(
        AxisLabelling, nullable=False, default=AxisLabelling.NUMBER
    )
    column_labelling: Mapped[AxisLabelling] = enum_column(
        AxisLabelling, nullable=False, default=AxisLabelling.LETTER
    )
    shelf_labels: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    position_template: Mapped[str] = mapped_column(
        String(64), nullable=False, default="{rack}-{shelf}{column}"
    )
    location: Mapped[str | None] = mapped_column(String(128), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class RackColumn(SyncIdentity, Base):
    """One column of a rack, with its own width and its own box model.

    A rack of three columns of one tub and a fourth of a narrower one is the
    normal case, not the exception, so the column rather than the rack owns the
    box.
    """

    __tablename__ = "rack_column"
    __table_args__ = (
        UniqueConstraint("rack_id", "index", name="uq_rack_column_index"),
        CheckConstraint('"index" >= 1', name="ck_rack_column_index_positive"),
        CheckConstraint("width_mm > 0", name="ck_rack_column_width"),
    )

    rack_id: Mapped[int] = mapped_column(ForeignKey("rack.id"), nullable=False, index=True)
    index: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str | None] = mapped_column(String(32), nullable=True)
    width_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    # A tub from the catalogue is referenced; one that is not in it is typed in.
    box_model_id: Mapped[int | None] = mapped_column(ForeignKey("box_model.id"), nullable=True)
    box_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    box_width_mm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    box_depth_mm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    box_height_mm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class Enclosure(SyncIdentity, Base):
    """A box, terrarium, incubator or feeder bin.

    A box in a rack carries its rack and its place in the grid; everything
    else, a terrarium included, simply has no rack.
    """

    __tablename__ = "enclosure"
    __table_args__ = (
        Index("uq_enclosure_rack_position", "rack_id", "shelf", "column", unique=True),
        Index("ix_enclosure_rack_id", "rack_id"),
    )

    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    kind: Mapped[EnclosureKind] = enum_column(EnclosureKind, nullable=False)
    # No foreign key and no check constraints on this table. Adding either to an
    # existing SQLite table means rebuilding it, and rebuilding a table that five
    # others point at is how references get lost on a live database. A unique
    # index still keeps two boxes out of one position, deleting a rack deletes
    # its boxes in app.racks, and the rules that tie rack_id, shelf and column
    # together are validated there and covered by tests.
    rack_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    shelf: Mapped[int | None] = mapped_column(Integer, nullable=True)
    column: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Set only on an enclosure that stands on its own, with no rack and no
    # compartment above it. Everything else inherits its room through the rack
    # or the cabinet it belongs to.
    room_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # The clear floor, for the space an animal actually has. A box in a rack
    # derives it from its column, so this is filled in for a terrarium.
    floor_width_mm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    floor_depth_mm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Who the place is meant for: "adult", "young", or not said. Only places
    # meant for adults count in a season's capacity.
    intended_for: Mapped[str | None] = mapped_column(String(8), nullable=True)
    # The species the place is meant for, or not said. Once any place says it,
    # a season's capacity is counted per species: a terrarium for a dragon is no
    # free place for a python. A plain integer for the reason given above.
    intended_species_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class EntityBinding(Base):
    """A Home Assistant entity attached somewhere in the housing.

    The same sensor rarely sits in every box, so a keeper attaches it where it
    actually measures: one box, one shelf, one column, a whole rack, one
    compartment, a whole cabinet, or the room. Reading a box resolves the most
    specific attachment it finds, walking outwards from the box.
    """

    __tablename__ = "entity_binding"
    __table_args__ = (
        UniqueConstraint(
            "scope",
            "room_id",
            "cabinet_id",
            "compartment_id",
            "circuit_id",
            "rack_id",
            "shelf",
            "column",
            "enclosure_id",
            "role",
            name="uq_entity_binding_target_role",
        ),
        CheckConstraint(BINDING_TARGET_SQL, name="ck_entity_binding_scope"),
        Index("ix_entity_binding_rack_place", "rack_id", "shelf", "column"),
    )

    scope: Mapped[EntityScope] = enum_column(EntityScope, nullable=False)
    room_id: Mapped[int | None] = mapped_column(ForeignKey("room.id"), nullable=True)
    cabinet_id: Mapped[int | None] = mapped_column(ForeignKey("cabinet.id"), nullable=True)
    compartment_id: Mapped[int | None] = mapped_column(ForeignKey("compartment.id"), nullable=True)
    circuit_id: Mapped[int | None] = mapped_column(ForeignKey("circuit.id"), nullable=True)
    rack_id: Mapped[int | None] = mapped_column(ForeignKey("rack.id"), nullable=True)
    shelf: Mapped[int | None] = mapped_column(Integer, nullable=True)
    column: Mapped[int | None] = mapped_column(Integer, nullable=True)
    enclosure_id: Mapped[int | None] = mapped_column(
        ForeignKey("enclosure.id"), nullable=True, index=True
    )
    role: Mapped[EntityRole] = enum_column(EntityRole, nullable=False)
    entity_id: Mapped[str] = mapped_column(String(128), nullable=False)
    label: Mapped[str | None] = mapped_column(String(64), nullable=True)


class BoxModel(SyncIdentity, Base):
    """A tub or box a keeper can buy, so its size is looked up rather than typed.

    Written by the keeper, by hand or with a housing document. The catalogue
    ships none, so the row is the keeper's like a rack is.
    """

    __tablename__ = "box_model"

    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    vendor: Mapped[str | None] = mapped_column(String(64), nullable=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    width_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    depth_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    height_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class HousingTemplate(SyncIdentity, Base):
    """A rack or a cabinet somebody has already worked out, ready to build from.

    The shape is kept as a document rather than as tables of its own, because a
    template is only ever read once, to make the real records. payload_version
    says which shape the document is in, so an older one can still be read.
    """

    __tablename__ = "housing_template"
    __table_args__ = (
        CheckConstraint("payload_version >= 1", name="ck_housing_template_payload_version"),
    )

    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    kind: Mapped[TemplateKind] = enum_column(TemplateKind, nullable=False)
    source: Mapped[TemplateSource] = enum_column(
        TemplateSource, nullable=False, default=TemplateSource.OWN
    )
    name_i18n: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    vendor: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    payload: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class Circuit(SyncIdentity, Base):
    """One electrical circuit, with what protects it.

    A keeper who wires their own cabinets knows the breaker, the bimetal and the
    thermal cut-out; recording them turns "the rack is cold" into "the lower
    circuit tripped". Temperatures are whole tenths of a degree, so nothing is
    lost to a binary float.
    """

    __tablename__ = "circuit"
    __table_args__ = (
        CheckConstraint(
            "(room_id IS NOT NULL) + (cabinet_id IS NOT NULL)"
            " + (compartment_id IS NOT NULL) + (rack_id IS NOT NULL) <= 1",
            name="ck_circuit_single_target",
        ),
    )

    name: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    kind: Mapped[CircuitKind] = enum_column(CircuitKind, nullable=False)
    room_id: Mapped[int | None] = mapped_column(ForeignKey("room.id"), nullable=True)
    cabinet_id: Mapped[int | None] = mapped_column(ForeignKey("cabinet.id"), nullable=True)
    compartment_id: Mapped[int | None] = mapped_column(ForeignKey("compartment.id"), nullable=True)
    rack_id: Mapped[int | None] = mapped_column(ForeignKey("rack.id"), nullable=True)
    rated_w: Mapped[int | None] = mapped_column(Integer, nullable=True)
    breaker: Mapped[str | None] = mapped_column(String(32), nullable=True)
    bimetal_tenths_c: Mapped[int | None] = mapped_column(Integer, nullable=True)
    thermal_fuse_tenths_c: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class ClimateTarget(CatalogIdentity, Base):
    """What a place is supposed to read, so "out of range" is a fact.

    A target belongs either to a species, as the default for everything of it,
    or to one enclosure, which then overrides the default. Values are tenths of
    a degree or tenths of a percent: exact, and one unit for every role.
    """

    __tablename__ = "climate_target"
    __table_args__ = (
        UniqueConstraint(
            "species_id", "enclosure_id", "role", "season", name="uq_climate_target_place_role"
        ),
        CheckConstraint(
            "(species_id IS NOT NULL) + (enclosure_id IS NOT NULL) = 1",
            name="ck_climate_target_single_place",
        ),
        CheckConstraint(
            "day_min_tenths IS NULL OR day_max_tenths IS NULL OR day_min_tenths <= day_max_tenths",
            name="ck_climate_target_day_order",
        ),
        CheckConstraint(
            "night_min_tenths IS NULL OR night_max_tenths IS NULL"
            " OR night_min_tenths <= night_max_tenths",
            name="ck_climate_target_night_order",
        ),
    )

    species_id: Mapped[int | None] = mapped_column(ForeignKey("species.id"), nullable=True)
    enclosure_id: Mapped[int | None] = mapped_column(ForeignKey("enclosure.id"), nullable=True)
    role: Mapped[EntityRole] = enum_column(EntityRole, nullable=False)
    season: Mapped[Season] = enum_column(Season, nullable=False, default=Season.YEAR_ROUND)
    day_min_tenths: Mapped[int | None] = mapped_column(Integer, nullable=True)
    day_max_tenths: Mapped[int | None] = mapped_column(Integer, nullable=True)
    night_min_tenths: Mapped[int | None] = mapped_column(Integer, nullable=True)
    night_max_tenths: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class HousingRule(Reference, Base):
    """How much room a species needs at a given size.

    A rule can say it two ways, and a keeper's records decide which one can
    actually be used. A band names the weight or the length it covers and the
    floor that size of animal wants; a factor states the floor as a multiple of
    the animal's own length, the eight by four rule among them, in tenths, so
    six by three is 60 and 30.

    The bands matter more than the factors, because a weight is written down at
    every feed and a length is measured once a year if at all. A rule with
    factors and no band is a rule that answers "not known" for most of the
    collection.
    """

    __tablename__ = "housing_rule"
    __table_args__ = (
        UniqueConstraint("species_id", "code", name="uq_housing_rule_species_code"),
        CheckConstraint(
            "(length_factor_tenths IS NULL OR length_factor_tenths > 0)"
            " AND (width_factor_tenths IS NULL OR width_factor_tenths > 0)",
            name="ck_housing_rule_factors",
        ),
    )

    species_id: Mapped[int] = mapped_column(ForeignKey("species.id"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name_i18n: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    # Which animals this rule is about. Both ends are open: a band with no upper
    # weight is the one the largest animals fall into.
    weight_from_g: Mapped[int | None] = mapped_column(Integer, nullable=True)
    weight_to_g: Mapped[int | None] = mapped_column(Integer, nullable=True)
    length_from_mm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    length_to_mm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # What that size of animal wants under it.
    min_width_mm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    min_depth_mm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    length_factor_tenths: Mapped[int | None] = mapped_column(Integer, nullable=True)
    width_factor_tenths: Mapped[int | None] = mapped_column(Integer, nullable=True)
    min_floor_area_cm2: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # A rule the keeper wants enforced rather than pointed out.
    strict: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class Placement(SyncIdentity, Base):
    """Where an animal was, and since when.

    Animal.enclosure_id is only the current answer. When mites turn up in a box
    the question is who was in it in March, so every move is written down and
    the pointer on the animal is the latest row.
    """

    __tablename__ = "placement"
    __table_args__ = (
        Index("ix_placement_animal_moved", "animal_id", "moved_at"),
        Index("ix_placement_enclosure_moved", "enclosure_id", "moved_at"),
    )

    animal_id: Mapped[int] = mapped_column(ForeignKey("animal.id"), nullable=False)
    enclosure_id: Mapped[int | None] = mapped_column(ForeignKey("enclosure.id"), nullable=True)
    moved_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    reason: Mapped[PlacementReason] = enum_column(
        PlacementReason, nullable=False, default=PlacementReason.MOVE
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class MaintenanceItem(SyncIdentity, Base):
    """A part that wears out, and how often it wants looking at.

    A UVB tube still lights long after it has stopped emitting, which is exactly
    why its age is recorded rather than its state.
    """

    __tablename__ = "maintenance_item"
    __table_args__ = (
        CheckConstraint(
            "(enclosure_id IS NOT NULL) + (compartment_id IS NOT NULL)"
            " + (cabinet_id IS NOT NULL) + (rack_id IS NOT NULL) = 1",
            name="ck_maintenance_item_single_place",
        ),
        CheckConstraint(
            "interval_days IS NULL OR interval_days > 0", name="ck_maintenance_item_interval"
        ),
    )

    kind: Mapped[MaintenanceKind] = enum_column(MaintenanceKind, nullable=False)
    label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    enclosure_id: Mapped[int | None] = mapped_column(ForeignKey("enclosure.id"), nullable=True)
    compartment_id: Mapped[int | None] = mapped_column(ForeignKey("compartment.id"), nullable=True)
    cabinet_id: Mapped[int | None] = mapped_column(ForeignKey("cabinet.id"), nullable=True)
    rack_id: Mapped[int | None] = mapped_column(ForeignKey("rack.id"), nullable=True)
    installed_on: Mapped[DateValue | None] = mapped_column(Date, nullable=True)
    interval_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Which substrate a `substrate` part is, so the place can be judged against
    # the species living on it. Empty for every other kind of part.
    substrate_id: Mapped[int | None] = mapped_column(ForeignKey("substrate.id"), nullable=True)
    # The piece itself: what it is, what it draws, until when the shop has to
    # replace it, and how many of the same wait on the shelf.
    brand: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    power_w: Mapped[int | None] = mapped_column(Integer, nullable=True)
    warranty_until: Mapped[DateValue | None] = mapped_column(Date, nullable=True)
    spare_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )


class MaintenanceLog(SyncIdentity, Base):
    """What was done to a part, and when."""

    __tablename__ = "maintenance_log"
    __table_args__ = (Index("ix_maintenance_log_item_done", "item_id", "done_on"),)

    item_id: Mapped[int] = mapped_column(ForeignKey("maintenance_item.id"), nullable=False)
    done_on: Mapped[DateValue] = mapped_column(Date, nullable=False)
    action: Mapped[MaintenanceAction] = enum_column(MaintenanceAction, nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class Animal(SyncIdentity, Base):
    """One kept animal."""

    __tablename__ = "animal"
    __table_args__ = (Index("ix_animal_status_species", "status", "species_id"),)

    uid: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    species_id: Mapped[int] = mapped_column(ForeignKey("species.id"), nullable=False, index=True)
    name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sex: Mapped[Sex] = enum_column(Sex, nullable=False, default=Sex.UNKNOWN)
    hatch_date: Mapped[DateValue | None] = mapped_column(Date, nullable=True)
    hatch_precision: Mapped[HatchPrecision] = enum_column(
        HatchPrecision, nullable=False, default=HatchPrecision.UNKNOWN
    )
    origin: Mapped[Origin] = enum_column(Origin, nullable=False, default=Origin.OWN)
    # The day the animal came into the collection: bought, swapped, taken in.
    # One hatched here has none; its hatch date is when it arrived.
    acquired_date: Mapped[DateValue | None] = mapped_column(Date, nullable=True)
    breeder: Mapped[str | None] = mapped_column(String(128), nullable=True)
    purchase_price: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    sire_id: Mapped[int | None] = mapped_column(ForeignKey("animal.id"), nullable=True)
    dam_id: Mapped[int | None] = mapped_column(ForeignKey("animal.id"), nullable=True)
    # No foreign key: animal.clutch_id and clutch.female_id would form a cycle
    # that SQLite cannot express, because it has no ALTER TABLE ADD CONSTRAINT.
    # The hatch wizard is the only writer and a test covers the relation.
    clutch_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    status: Mapped[AnimalStatus] = enum_column(
        AnimalStatus, nullable=False, default=AnimalStatus.JUVENILE
    )
    enclosure_id: Mapped[int | None] = mapped_column(ForeignKey("enclosure.id"), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    deleted_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True, index=True)

    __mapper_args__ = {"version_id_col": version}  # noqa: RUF012


class AnimalGene(SyncIdentity, Base):
    """What an animal carries at one locus."""

    __tablename__ = "animal_gene"
    __table_args__ = (
        UniqueConstraint("animal_id", "gene_id", name="uq_animal_gene"),
        CheckConstraint(
            "probability IS NULL OR (probability BETWEEN 1 AND 100)",
            name="ck_animal_gene_probability",
        ),
    )

    animal_id: Mapped[int] = mapped_column(ForeignKey("animal.id"), nullable=False, index=True)
    gene_id: Mapped[int] = mapped_column(ForeignKey("gene.id"), nullable=False, index=True)
    zygosity: Mapped[Zygosity] = enum_column(Zygosity, nullable=False)
    probability: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Which line of the gene the animal is, where the gene has lines, and
    # whether the keeper has it on paper or from a test rather than from a price list.
    line_id: Mapped[int | None] = mapped_column(
        ForeignKey("gene_line.id"), nullable=True, index=True
    )
    line_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("0")
    )


class Event(SyncIdentity, Base):
    """Something recorded about one animal or one enclosure."""

    __tablename__ = "event"
    __table_args__ = (
        CheckConstraint(
            "(animal_id IS NULL) <> (enclosure_id IS NULL)",
            name="ck_event_single_subject",
        ),
        Index("ix_event_animal_ts", "animal_id", "ts"),
    )

    animal_id: Mapped[int | None] = mapped_column(ForeignKey("animal.id"), nullable=True)
    enclosure_id: Mapped[int | None] = mapped_column(ForeignKey("enclosure.id"), nullable=True)
    type: Mapped[EventType] = enum_column(EventType, nullable=False, index=True)
    ts: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=_now, index=True)
    payload: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False, default=dict)
    user: Mapped[str | None] = mapped_column(String(128), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class Pairing(SyncIdentity, Base):
    """A male and a female put together for one season."""

    __tablename__ = "pairing"
    __table_args__ = (UniqueConstraint("male_id", "female_id", "season", name="uq_pairing_season"),)

    male_id: Mapped[int] = mapped_column(ForeignKey("animal.id"), nullable=False, index=True)
    female_id: Mapped[int] = mapped_column(ForeignKey("animal.id"), nullable=False, index=True)
    season: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    status: Mapped[PairingStatus] = enum_column(
        PairingStatus, nullable=False, default=PairingStatus.PLANNED
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class PairingEvent(SyncIdentity, Base):
    """A milestone observed during a pairing."""

    __tablename__ = "pairing_event"

    pairing_id: Mapped[int] = mapped_column(ForeignKey("pairing.id"), nullable=False, index=True)
    ts: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=_now)
    type: Mapped[PairingEventType] = enum_column(PairingEventType, nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class Clutch(SyncIdentity, Base):
    """Eggs laid by one female."""

    __tablename__ = "clutch"
    __table_args__ = (
        CheckConstraint("eggs_fertile <= eggs_total", name="ck_clutch_fertile_not_above_total"),
        CheckConstraint(
            "hatched_count <= eggs_fertile", name="ck_clutch_hatched_not_above_fertile"
        ),
    )

    female_id: Mapped[int] = mapped_column(ForeignKey("animal.id"), nullable=False, index=True)
    pairing_id: Mapped[int | None] = mapped_column(ForeignKey("pairing.id"), nullable=True)
    laid_date: Mapped[DateValue] = mapped_column(Date, nullable=False)
    eggs_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    eggs_fertile: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    eggs_slug: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    incubator_id: Mapped[int | None] = mapped_column(ForeignKey("enclosure.id"), nullable=True)
    incubation_temp_c: Mapped[float | None] = mapped_column(nullable=True)
    hatch_from: Mapped[DateValue | None] = mapped_column(Date, nullable=True)
    hatch_to: Mapped[DateValue | None] = mapped_column(Date, nullable=True)
    hatched_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class EggRemoval(SyncIdentity, Base):
    """Eggs taken out of a clutch before they hatched, how many, when and why.

    A slug or an infertile egg was never going to hatch; a fertile egg that
    went mouldy or died in the shell was. Only the second kind lowers the
    number still to hatch, because the first was never counted in it.
    """

    __tablename__ = "egg_removal"
    __table_args__ = (
        CheckConstraint("count >= 1", name="ck_egg_removal_count"),
        CheckConstraint(
            "reason IN ('infertile', 'slug', 'mould', 'dead', 'other')",
            name="ck_egg_removal_reason",
        ),
    )

    clutch_id: Mapped[int] = mapped_column(ForeignKey("clutch.id"), nullable=False, index=True)
    removed_on: Mapped[DateValue] = mapped_column(Date, nullable=False)
    count: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(16), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class Quarantine(SyncIdentity, Base):
    """A stretch of time an animal is kept apart, and why.

    A new arrival, an animal back from a show, one with mites: it is kept away
    from the rest for weeks, and the question afterwards is both "is it still
    in?" and "how long did it sit out last spring". The planned length is what
    the keeper meant at the start; the end is written when it actually ends.
    """

    __tablename__ = "quarantine"
    __table_args__ = (
        CheckConstraint(
            "ended_on IS NULL OR ended_on >= started_on", name="ck_quarantine_ends_after_start"
        ),
        CheckConstraint(
            "planned_days IS NULL OR planned_days > 0", name="ck_quarantine_planned_days"
        ),
    )

    animal_id: Mapped[int] = mapped_column(ForeignKey("animal.id"), nullable=False, index=True)
    started_on: Mapped[DateValue] = mapped_column(Date, nullable=False)
    planned_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ended_on: Mapped[DateValue | None] = mapped_column(Date, nullable=True)
    reason: Mapped[str | None] = mapped_column(String(128), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class HealthCase(SyncIdentity, Base):
    """Something wrong with one animal, from the first sign to the end of it.

    A single line saying "mouth rot, Baytril" is enough for a note and useless
    for the vet a fortnight later, who wants to know what was seen when, what
    was given for how long, and when it cleared. A case holds that story: it
    is opened, collects entries and medication, and is closed with an outcome.
    """

    __tablename__ = "health_case"
    __table_args__ = (
        CheckConstraint(
            "closed_on IS NULL OR closed_on >= opened_on", name="ck_health_case_closes_after_open"
        ),
    )

    animal_id: Mapped[int] = mapped_column(ForeignKey("animal.id"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    opened_on: Mapped[DateValue] = mapped_column(Date, nullable=False)
    closed_on: Mapped[DateValue | None] = mapped_column(Date, nullable=True)
    outcome: Mapped[str | None] = mapped_column(String(200), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class Medication(SyncIdentity, Base):
    """A course of one medicine within a case: what, how much, how often, until when."""

    __tablename__ = "medication"
    __table_args__ = (
        CheckConstraint("every_days >= 1", name="ck_medication_every_days"),
        CheckConstraint(
            "last_on IS NULL OR last_on >= first_on", name="ck_medication_ends_after_start"
        ),
    )

    case_id: Mapped[int] = mapped_column(ForeignKey("health_case.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    dose: Mapped[str | None] = mapped_column(String(64), nullable=True)
    every_days: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    first_on: Mapped[DateValue] = mapped_column(Date, nullable=False)
    last_on: Mapped[DateValue | None] = mapped_column(Date, nullable=True)
    stopped_on: Mapped[DateValue | None] = mapped_column(Date, nullable=True)


class HealthEntry(SyncIdentity, Base):
    """One step of a case: an observation, a vet visit, a treatment, a dose given."""

    __tablename__ = "health_entry"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('observation', 'vet', 'treatment', 'dose', 'check')",
            name="ck_health_entry_kind",
        ),
        Index("ix_health_entry_case_day", "case_id", "day"),
    )

    case_id: Mapped[int] = mapped_column(ForeignKey("health_case.id"), nullable=False, index=True)
    medication_id: Mapped[int | None] = mapped_column(
        ForeignKey("medication.id"), nullable=True, index=True
    )
    day: Mapped[DateValue] = mapped_column(Date, nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    user: Mapped[str | None] = mapped_column(String(128), nullable=True)


class WishlistItem(SyncIdentity, Base):
    """A plan: an animal to buy or keep back, a pairing to try, an offer passed over, a thing.

    Kept apart from `animal` on purpose: a female hoped for in 2027 is not one
    the collection has, and counting her would put her in the statistics, the
    capacity and the entities sent to Home Assistant. When the plan comes true
    an animal is made from it and the plan points at it.
    """

    __tablename__ = "wishlist_item"
    __table_args__ = (
        CheckConstraint(
            "currency IS NULL OR currency IN ('CZK', 'EUR')", name="ck_wishlist_currency"
        ),
    )

    kind: Mapped[WishKind] = enum_column(WishKind, nullable=False, index=True)
    status: Mapped[WishStatus] = enum_column(
        WishStatus, nullable=False, default=WishStatus.IDEA, index=True
    )
    species_id: Mapped[int | None] = mapped_column(ForeignKey("species.id"), nullable=True)
    sex: Mapped[Sex | None] = enum_column(Sex, nullable=True)
    season_target: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    morph_options: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    requirements: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    budget_czk: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    price: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    pair_with_id: Mapped[int | None] = mapped_column(ForeignKey("animal.id"), nullable=True)
    purpose: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_animal_id: Mapped[int | None] = mapped_column(ForeignKey("animal.id"), nullable=True)
    # Must, want or some day; not said reads as want.
    priority: Mapped[WishPriority | None] = enum_column(WishPriority, nullable=True)
    # The day a decision is due - an offer runs out, a show, the end of a season.
    decide_by: Mapped[DateValue | None] = mapped_column(Date, nullable=True)
    # When and why a plan was closed, whether it came true or was dropped.
    closed_on: Mapped[DateValue | None] = mapped_column(Date, nullable=True)
    close_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The expense written when the plan came true, so it is not written twice.
    # Plain integers: the rows they name may be removed on their own screens.
    expense_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    chosen_offer_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class WishlistNote(SyncIdentity, Base):
    """One dated line in a plan's log: a note, a contact, an offer, a decision, a move."""

    __tablename__ = "wishlist_note"

    item_id: Mapped[int] = mapped_column(ForeignKey("wishlist_item.id"), nullable=False, index=True)
    kind: Mapped[WishNoteKind] = enum_column(WishNoteKind, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)


class WishlistOffer(SyncIdentity, Base):
    """One animal or thing offered for a plan: who, what, for how much, and the verdict."""

    __tablename__ = "wishlist_offer"
    __table_args__ = (
        CheckConstraint(
            "currency IS NULL OR currency IN ('CZK', 'EUR')", name="ck_wishlist_offer_currency"
        ),
    )

    # The plan the offer answers, if any. An offer heard of at a show is kept
    # on its own until it is tied to a plan, or a plan is made of it.
    item_id: Mapped[int | None] = mapped_column(
        ForeignKey("wishlist_item.id"), nullable=True, index=True
    )
    species_id: Mapped[int | None] = mapped_column(ForeignKey("species.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    seller: Mapped[str | None] = mapped_column(String(120), nullable=True)
    sex: Mapped[Sex | None] = enum_column(Sex, nullable=True)
    price: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[WishOfferStatus] = enum_column(
        WishOfferStatus, nullable=False, default=WishOfferStatus.OPEN
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class WishlistPhoto(SyncIdentity, Base):
    """A picture of an offer or of a plan, kept on the media share."""

    __tablename__ = "wishlist_photo"
    __table_args__ = (
        CheckConstraint(
            "(item_id IS NOT NULL) + (offer_id IS NOT NULL) = 1",
            name="ck_wishlist_photo_one_owner",
        ),
    )

    item_id: Mapped[int | None] = mapped_column(
        ForeignKey("wishlist_item.id"), nullable=True, index=True
    )
    offer_id: Mapped[int | None] = mapped_column(
        ForeignKey("wishlist_offer.id"), nullable=True, index=True
    )
    path: Mapped[str] = mapped_column(String(512), nullable=False)
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    mime: Mapped[str] = mapped_column(String(64), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)


class WishlistSeason(SyncIdentity, Base):
    """What a season may cost: the budget the open plans are held against."""

    __tablename__ = "wishlist_season"
    __table_args__ = (UniqueConstraint("season", name="uq_wishlist_season_season"),)

    season: Mapped[str] = mapped_column(String(16), nullable=False)
    budget_czk: Mapped[Decimal | None] = mapped_column(Money, nullable=True)


class WishlistGene(SyncIdentity, Base):
    """A gene a planned animal is meant to carry, written as an animal's would be."""

    __tablename__ = "wishlist_gene"
    __table_args__ = (
        UniqueConstraint("item_id", "gene_id", name="uq_wishlist_gene"),
        CheckConstraint(
            "probability IS NULL OR (probability BETWEEN 1 AND 100)",
            name="ck_wishlist_gene_probability",
        ),
    )

    item_id: Mapped[int] = mapped_column(ForeignKey("wishlist_item.id"), nullable=False, index=True)
    gene_id: Mapped[int] = mapped_column(ForeignKey("gene.id"), nullable=False)
    zygosity: Mapped[Zygosity] = enum_column(Zygosity, nullable=False)
    probability: Mapped[int | None] = mapped_column(Integer, nullable=True)


class WishlistPairing(SyncIdentity, Base):
    """Which pairings a holdback may come from; one plan can wait on several."""

    __tablename__ = "wishlist_pairing"
    __table_args__ = (UniqueConstraint("item_id", "pairing_id", name="uq_wishlist_pairing"),)

    item_id: Mapped[int] = mapped_column(ForeignKey("wishlist_item.id"), nullable=False, index=True)
    pairing_id: Mapped[int] = mapped_column(ForeignKey("pairing.id"), nullable=False, index=True)


class Sale(SyncIdentity, Base):
    """The commercial side of one animal leaving the collection."""

    __tablename__ = "sale"

    animal_id: Mapped[int] = mapped_column(ForeignKey("animal.id"), unique=True, nullable=False)
    asking_price: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    price: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    channel: Mapped[SaleChannel | None] = enum_column(SaleChannel, nullable=True)
    channel_note: Mapped[str | None] = mapped_column(String(128), nullable=True)
    buyer_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    buyer_contact: Mapped[str | None] = mapped_column(String(128), nullable=True)
    deposit: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    reserved_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    sold_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


class Document(SyncIdentity, Base):
    """A photo or a document belonging to an animal."""

    __tablename__ = "document"

    animal_id: Mapped[int] = mapped_column(ForeignKey("animal.id"), nullable=False, index=True)
    # A photo of a clutch is kept with its mother and points at the clutch too.
    clutch_id: Mapped[int | None] = mapped_column(
        ForeignKey("clutch.id"), nullable=True, index=True
    )
    kind: Mapped[DocumentKind] = enum_column(DocumentKind, nullable=False)
    path: Mapped[str] = mapped_column(String(512), nullable=False)
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    mime: Mapped[str] = mapped_column(String(64), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)


class Reminder(SyncIdentity, Base):
    """Something the keeper wrote down to be done, once or on a cycle.

    About one animal, one place, or nothing in particular - the vet on
    Thursday is about the whole collection. What the records already imply,
    such as a feed falling due, is worked out and never stored here.
    """

    __tablename__ = "reminder"
    __table_args__ = (
        CheckConstraint(
            "animal_id IS NULL OR enclosure_id IS NULL",
            name="ck_reminder_one_subject_at_most",
        ),
    )

    animal_id: Mapped[int | None] = mapped_column(ForeignKey("animal.id"), nullable=True)
    enclosure_id: Mapped[int | None] = mapped_column(ForeignKey("enclosure.id"), nullable=True)
    kind: Mapped[ReminderKind] = enum_column(ReminderKind, nullable=False)
    due_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, index=True)
    repeat_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    done_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    notified_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class SentNotice(Base):
    """A notification that has gone out, kept so it never goes out twice.

    The key names what the notification was about and when it fell due - an
    animal and the day it was due to be fed, a size that ran low - so the same
    news is never sent again, and a new due date is new news.
    """

    __tablename__ = "sent_notice"
    __table_args__ = (
        UniqueConstraint("key", name="uq_sent_notice_key"),
        Index("ix_sent_notice_sent_at", "sent_at"),
    )

    key: Mapped[str] = mapped_column(String(160), nullable=False)
    sent_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)


class Expense(SyncIdentity, Base):
    """Money spent on the collection."""

    __tablename__ = "expense"

    date: Mapped[DateValue] = mapped_column(Date, nullable=False, index=True)
    category: Mapped[ExpenseCategory] = enum_column(ExpenseCategory, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    # A feeder colony the money went on - food, gel, bedding - so its card can
    # set what it costs against what it brings in.
    colony_id: Mapped[int | None] = mapped_column(
        ForeignKey("colony.id"), nullable=True, index=True
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class FeederSpecies(Reference, Base):
    """A species kept as food rather than as a pet.

    Separate from `species` on purpose. A kept species carries a UID prefix,
    two feeding intervals and an incubation window, none of which a mouse has;
    putting mastomys in the same table would mean inventing values for all
    three and remembering, in every screen that offers a species, to leave the
    food out of the list. One forgotten filter and a cockroach is on offer as
    the species of a new snake.
    """

    __tablename__ = "feeder_species"

    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    kind: Mapped[FeederKind] = enum_column(FeederKind, nullable=False)
    name_i18n: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    latin: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # What the animals it feeds see it as. `kind` says how its stock is counted,
    # which is a different question: a mealworm is counted like a roach and
    # eaten like a larva.
    food_group: Mapped[FoodGroup | None] = enum_column(FoodGroup, nullable=True)
    # What the card says about it, per language: `about`, `keeping`,
    # `breeding`, `gut_load` and `suits`, as a species carries its care sheet.
    care_i18n: Mapped[dict[str, dict[str, str]] | None] = mapped_column(JSON, nullable=True)
    # Short lines per language: what helps, and what to watch out for.
    tips_i18n: Mapped[dict[str, list[str]] | None] = mapped_column(JSON, nullable=True)
    cautions_i18n: Mapped[dict[str, list[str]] | None] = mapped_column(JSON, nullable=True)
    # What 100 g of it holds: `basis` (as_fed or dry_matter) and ranges for
    # `moisture_pct`, `protein_pct`, `fat_pct`, `ca_mg`, `p_mg`, with `ca_p`
    # as the ratio written out. Only what two sources agree on.
    nutrition: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # A title and a link per source, as on a species.
    sources: Mapped[list[dict[str, str]] | None] = mapped_column(JSON, nullable=True)
    # The picture shipped for it and its credit, as on a species, with the
    # `site` it came from and what it `shows` where that is not the feeder
    # itself - the beetle of a larva, a preserved specimen.
    photo: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)


class FeederItem(Reference, Base):
    """One size class of one feeder species."""

    __tablename__ = "feeder_item"
    __table_args__ = (
        UniqueConstraint("species_id", "size_code", name="uq_feeder_item_species_size"),
    )

    species_id: Mapped[int] = mapped_column(
        ForeignKey("feeder_species.id"), nullable=False, index=True
    )
    size_code: Mapped[str] = mapped_column(String(32), nullable=False)
    name_i18n: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    # Pinky, fuzzy, hopper, weaned, adult is not alphabetical order and only
    # the rodents have ages to sort by, so the order the sizes are shown in is
    # written down rather than worked out.
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    age_from_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    age_to_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    unit_weight_g: Mapped[float | None] = mapped_column(nullable=True)
    min_stock: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # How long and how heavy one of this size is, as the sources put it. The
    # unit weight above is a single figure a feed is judged by; these are the
    # range a keeper sorts a box by.
    length_from_mm: Mapped[float | None] = mapped_column(nullable=True)
    length_to_mm: Mapped[float | None] = mapped_column(nullable=True)
    weight_from_g: Mapped[float | None] = mapped_column(nullable=True)
    weight_to_g: Mapped[float | None] = mapped_column(nullable=True)
    # Roughly how many of this size fill a litre. Crickets are bought and
    # judged by the litre, not counted one by one; with this set, a form can
    # take "half a litre" and the stock can say how much of a box is left.
    # The stock itself stays a count, because a feed takes three crickets,
    # not a fraction of a litre. None means the size is only ever counted.
    per_litre: Mapped[int | None] = mapped_column(Integer, nullable=True)


class Colony(SyncIdentity, Base):
    """A feeder breeding group, grow-out box or storage bin."""

    __tablename__ = "colony"

    kind: Mapped[ColonyKind] = enum_column(ColonyKind, nullable=False)
    species_id: Mapped[int] = mapped_column(
        ForeignKey("feeder_species.id"), nullable=False, index=True
    )
    enclosure_id: Mapped[int | None] = mapped_column(ForeignKey("enclosure.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    founded_at: Mapped[DateValue | None] = mapped_column(Date, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class ColonyBreeders(SyncIdentity, Base):
    """The breeding group of a colony from a day on: males, females, unsexed adults.

    Dated entries, the newest of which is the group today. The adults are not
    stock: nobody feeds the breeding male to a snake by mistake because the
    stock screen counted him.
    """

    __tablename__ = "colony_breeders"
    __table_args__ = (
        CheckConstraint(
            "males >= 0 AND females >= 0 AND unsexed >= 0", name="ck_colony_breeders_counts"
        ),
    )

    colony_id: Mapped[int] = mapped_column(ForeignKey("colony.id"), nullable=False, index=True)
    day: Mapped[DateValue] = mapped_column(Date, nullable=False)
    males: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    females: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unsexed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # The litter the new adults were kept back from, when they were.
    litter_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class ColonyChore(SyncIdentity, Base):
    """Something done to a feeder colony again and again: fed, watered, cleaned.

    `every_days` is how often; a chore without one is only written down when
    it is done, and never falls due.
    """

    __tablename__ = "colony_chore"
    __table_args__ = (
        CheckConstraint(
            "every_days IS NULL OR (every_days >= 1 AND every_days <= 365)",
            name="ck_colony_chore_every_days",
        ),
    )

    colony_id: Mapped[int] = mapped_column(ForeignKey("colony.id"), nullable=False, index=True)
    kind: Mapped[ColonyChoreKind] = enum_column(ColonyChoreKind, nullable=False)
    label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    every_days: Mapped[int | None] = mapped_column(Integer, nullable=True)


class ColonyChoreLog(SyncIdentity, Base):
    """One time a chore was done, with what the keeper wants to say about it."""

    __tablename__ = "colony_chore_log"

    chore_id: Mapped[int] = mapped_column(ForeignKey("colony_chore.id"), nullable=False, index=True)
    done_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, index=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    user: Mapped[str | None] = mapped_column(String(128), nullable=True)


class Litter(SyncIdentity, Base):
    """One rodent litter, which ages into the size classes."""

    __tablename__ = "litter"

    colony_id: Mapped[int] = mapped_column(ForeignKey("colony.id"), nullable=False, index=True)
    born_date: Mapped[DateValue] = mapped_column(Date, nullable=False, index=True)
    count_born: Mapped[int] = mapped_column(Integer, nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class StockMovement(SyncIdentity, Base):
    """One change to the feeder stock; the stock is the sum of these."""

    __tablename__ = "stock_movement"
    __table_args__ = (Index("ix_stock_movement_item_ts", "feeder_item_id", "ts"),)

    colony_id: Mapped[int | None] = mapped_column(ForeignKey("colony.id"), nullable=True)
    feeder_item_id: Mapped[int] = mapped_column(
        ForeignKey("feeder_item.id"), nullable=False, index=True
    )
    litter_id: Mapped[int | None] = mapped_column(ForeignKey("litter.id"), nullable=True)
    delta: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[StockReason] = enum_column(StockReason, nullable=False)
    ts: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=_now, index=True)
    event_id: Mapped[int | None] = mapped_column(ForeignKey("event.id"), nullable=True)
    unit_price: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    # What the whole batch cost. A litre of crickets at 395 is 0.395 a cricket,
    # which two decimal places cannot hold: stored as a price each it would come
    # back as 400 for the litre. A total is kept as it was paid; the price each
    # stays for batches written down that way.
    price_total: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    # The volume the keeper wrote down, in millilitres, when the movement was
    # entered by the litre. The delta is the count it was worked out to; this
    # keeps what was actually bought, whatever a litre is reckoned at later.
    volume_ml: Mapped[int | None] = mapped_column(Integer, nullable=True)
    supplier: Mapped[str | None] = mapped_column(String(128), nullable=True)
    user: Mapped[str | None] = mapped_column(String(128), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The sale a movement is part of: one buyer's order can take several sizes
    # out of several litters and bins, and is shown and taken back as one.
    sale_ref: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)


class FeederPrice(SyncIdentity, Base):
    """What a size of feeder sells for, a piece: the keeper's price list."""

    __tablename__ = "feeder_price"
    __table_args__ = (CheckConstraint("price >= 0", name="ck_feeder_price_not_negative"),)

    feeder_item_id: Mapped[int] = mapped_column(
        ForeignKey("feeder_item.id"), nullable=False, unique=True
    )
    price: Mapped[Decimal] = mapped_column(Money, nullable=False)


class BreederProfile(SyncIdentity, Base):
    """Who keeps the collection, as the documents and the panel show it.

    One row. The logo is kept in the database itself, as a PNG with a clear
    background no larger than `branding.MAX_SIDE`, so a backup, an export and
    another device carry it with the records it signs.
    """

    __tablename__ = "breeder_profile"

    name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    tagline: Mapped[str | None] = mapped_column(String(128), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    email: Mapped[str | None] = mapped_column(String(128), nullable=True)
    web: Mapped[str | None] = mapped_column(String(256), nullable=True)
    place: Mapped[str | None] = mapped_column(String(128), nullable=True)
    logo_png: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)


class BackupRun(Base):
    """One attempt at copying the database out, successful or not.

    Kept so the panel can say when the collection was last safe, and so a NAS
    that has been unreachable for a week is visible rather than silent.
    """

    __tablename__ = "backup_run"
    __table_args__ = (Index("ix_backup_run_started", "started_at"),)

    started_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=_now)
    finished_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=_now)
    path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    bytes_written: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    removed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


__all__ = [
    "Animal",
    "AnimalGene",
    "BackupRun",
    "Base",
    "BoxModel",
    "Cabinet",
    "CatalogIdentity",
    "Circuit",
    "ClimateTarget",
    "Clutch",
    "Colony",
    "ColonyBreeders",
    "Compartment",
    "Document",
    "Enclosure",
    "EntityBinding",
    "Event",
    "Expense",
    "FeederItem",
    "FeederSpecies",
    "Gene",
    "HousingRule",
    "HousingTemplate",
    "Litter",
    "MaintenanceItem",
    "MaintenanceLog",
    "NamedCombo",
    "Pairing",
    "PairingEvent",
    "Placement",
    "Plant",
    "Rack",
    "RackColumn",
    "Reference",
    "Reminder",
    "Room",
    "Sale",
    "SeedDismissal",
    "SentNotice",
    "Species",
    "SpeciesDiet",
    "SpeciesPlant",
    "SpeciesSubstrate",
    "StockMovement",
    "Substrate",
    "SyncIdentity",
]
