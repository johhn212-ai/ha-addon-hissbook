"""Translated labels for the closed sets the forms and lists show."""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from app.enums import (
    Activity,
    AnimalStatus,
    Brumation,
    CircuitKind,
    CitesAppendix,
    ColonyChoreKind,
    ColonyKind,
    CompartmentKind,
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
    FeedPhase,
    FoodGroup,
    HatchPrecision,
    LengthMeasure,
    MaintenanceAction,
    MaintenanceKind,
    Origin,
    PairingEventType,
    PairingStatus,
    PlacementReason,
    PlantVerdict,
    PreyState,
    RecordSource,
    SaleChannel,
    Season,
    Sex,
    SpeciesGroup,
    StockReason,
    SubstrateRating,
    SupplementAdvice,
    SupplementKind,
    SupplementTopic,
    UvbNeed,
    WishKind,
    WishNoteKind,
    WishOfferStatus,
    WishPriority,
    WishStatus,
    Zygosity,
)
from app.i18n import N_, gettext

_STATUS: Final[dict[AnimalStatus, str]] = {
    AnimalStatus.BREEDING: N_("Breeding"),
    AnimalStatus.HOLDBACK: N_("Holdback"),
    AnimalStatus.JUVENILE: N_("Juvenile"),
    AnimalStatus.FOR_SALE: N_("For sale"),
    AnimalStatus.RESERVED: N_("Reserved"),
    AnimalStatus.SOLD: N_("Sold"),
    AnimalStatus.DECEASED: N_("Deceased"),
}

_SEX: Final[dict[Sex, str]] = {
    Sex.MALE: N_("Male"),
    Sex.FEMALE: N_("Female"),
    Sex.UNKNOWN: N_("Unsexed"),
}

_ORIGIN: Final[dict[Origin, str]] = {
    Origin.OWN: N_("Bred here"),
    Origin.BOUGHT: N_("Bought"),
}

_PRECISION: Final[dict[HatchPrecision, str]] = {
    HatchPrecision.DAY: N_("Exact day"),
    HatchPrecision.MONTH: N_("Month only"),
    HatchPrecision.YEAR: N_("Year only"),
    HatchPrecision.UNKNOWN: N_("Not known"),
}

_ZYGOSITY: Final[dict[Zygosity, str]] = {
    Zygosity.VISUAL: N_("visual"),
    Zygosity.HET: N_("het"),
    Zygosity.POSSIBLE_HET: N_("possible het"),
    Zygosity.SINGLE: N_("single"),
    Zygosity.SUPER: N_("super"),
}

_ENCLOSURE_KIND: Final[dict[EnclosureKind, str]] = {
    EnclosureKind.RACK_BOX: N_("Rack box"),
    EnclosureKind.TERRARIUM: N_("Terrarium"),
    EnclosureKind.INCUBATOR: N_("Incubator"),
    EnclosureKind.QUARANTINE: N_("Quarantine"),
    EnclosureKind.RODENT_RACK: N_("Rodent rack"),
    EnclosureKind.ROACH_BIN: N_("Roach bin"),
    EnclosureKind.CRICKET_BIN: N_("Cricket bin"),
}


def status_label(status: AnimalStatus) -> str:
    """Return the translated name of an animal status."""
    return gettext(_STATUS[status])


def sex_label(sex: Sex) -> str:
    """Return the translated name of a sex."""
    return gettext(_SEX[sex])


def origin_label(origin: Origin) -> str:
    """Return the translated name of an origin."""
    return gettext(_ORIGIN[origin])


def precision_label(precision: HatchPrecision) -> str:
    """Return the translated name of a hatch date precision."""
    return gettext(_PRECISION[precision])


def zygosity_label(zygosity: Zygosity) -> str:
    """Return the translated name of a zygosity."""
    return gettext(_ZYGOSITY[zygosity])


def enclosure_kind_label(kind: EnclosureKind) -> str:
    """Return the translated name of an enclosure kind."""
    return gettext(_ENCLOSURE_KIND[kind])


_COMPARTMENT_KIND: Final[dict[CompartmentKind, str]] = {
    CompartmentKind.TERRARIUM: N_("Terrarium"),
    CompartmentKind.RACK: N_("Rack"),
    CompartmentKind.INCUBATOR: N_("Incubator"),
    CompartmentKind.TECHNICAL: N_("Technical"),
    CompartmentKind.STORAGE: N_("Storage"),
    CompartmentKind.WARDROBE: N_("Wardrobe"),
    CompartmentKind.DRAWERS: N_("Drawers"),
    CompartmentKind.APPLIANCE: N_("Appliance"),
    CompartmentKind.EMPTY: N_("Empty space"),
}

_ENTITY_ROLE: Final[dict[EntityRole, str]] = {
    EntityRole.TEMP_WARM: N_("Warm side"),
    EntityRole.TEMP_COOL: N_("Cool side"),
    EntityRole.TEMP_AMBIENT: N_("Ambient temperature"),
    EntityRole.HUMIDITY: N_("Humidity"),
    EntityRole.THERMOSTAT: N_("Thermostat"),
    EntityRole.HEATING: N_("Heating"),
    EntityRole.LIGHT: N_("Light"),
    EntityRole.UVB: N_("UVB"),
    EntityRole.CAMERA: N_("Camera"),
    EntityRole.OTHER: N_("Other"),
}

_ENTITY_SCOPE: Final[dict[EntityScope, str]] = {
    EntityScope.ENCLOSURE: N_("this place"),
    EntityScope.SHELF: N_("the shelf"),
    EntityScope.COLUMN: N_("the column"),
    EntityScope.RACK: N_("the rack"),
    EntityScope.COMPARTMENT: N_("the compartment"),
    EntityScope.CABINET: N_("the cabinet"),
    EntityScope.CIRCUIT: N_("the circuit"),
    EntityScope.ROOM: N_("the room"),
}

_CIRCUIT_KIND: Final[dict[CircuitKind, str]] = {
    CircuitKind.HEATING: N_("Heating"),
    CircuitKind.LIGHTING: N_("Lighting"),
    CircuitKind.UVB: N_("UVB"),
    CircuitKind.POWER: N_("Power"),
    CircuitKind.OTHER: N_("Other"),
}

_MAINTENANCE_KIND: Final[dict[MaintenanceKind, str]] = {
    MaintenanceKind.UVB_TUBE: N_("UVB tube"),
    MaintenanceKind.HEAT_MAT: N_("Heat mat"),
    MaintenanceKind.HEAT_CABLE: N_("Heat cable"),
    MaintenanceKind.THERMOSTAT: N_("Thermostat"),
    MaintenanceKind.LAMP: N_("Lamp"),
    MaintenanceKind.SUBSTRATE: N_("Substrate"),
    MaintenanceKind.FILTER: N_("Filter unit"),
    MaintenanceKind.CLEANING: N_("Thorough cleaning"),
    MaintenanceKind.OTHER: N_("Other"),
}

_PLACEMENT_REASON: Final[dict[PlacementReason, str]] = {
    PlacementReason.ARRIVAL: N_("Arrived"),
    PlacementReason.MOVE: N_("Moved"),
    PlacementReason.QUARANTINE: N_("Quarantine"),
    PlacementReason.PAIRING: N_("Pairing"),
    PlacementReason.GROWOUT: N_("Grow out"),
    PlacementReason.SALE: N_("Sold"),
    PlacementReason.DEATH: N_("Died"),
    PlacementReason.OTHER: N_("Other"),
}

_SEASON: Final[dict[Season, str]] = {
    Season.YEAR_ROUND: N_("All year"),
    Season.COOLING: N_("Cooling"),
    Season.BREEDING: N_("Breeding season"),
    Season.INCUBATION: N_("Incubation"),
}

NO_RANGE: Final[str] = N_("not set")


def compartment_kind_label(kind: CompartmentKind) -> str:
    """Return the translated name of a compartment kind."""
    return gettext(_COMPARTMENT_KIND[kind])


def entity_role_label(role: EntityRole) -> str:
    """Return the translated name of what an entity measures."""
    return gettext(_ENTITY_ROLE[role])


def entity_scope_label(scope: EntityScope) -> str:
    """Return the translated name of where an entity is attached."""
    return gettext(_ENTITY_SCOPE[scope])


def circuit_kind_label(kind: CircuitKind) -> str:
    """Return the translated name of a circuit kind."""
    return gettext(_CIRCUIT_KIND[kind])


def maintenance_kind_label(kind: MaintenanceKind) -> str:
    """Return the translated name of a part that wears out."""
    return gettext(_MAINTENANCE_KIND[kind])


def placement_reason_label(reason: PlacementReason) -> str:
    """Return the translated reason an animal moved."""
    return gettext(_PLACEMENT_REASON[reason])


def season_label(season: Season) -> str:
    """Return the translated name of a season."""
    return gettext(_SEASON[season])


_EVENT_TYPE: Final[dict[EventType, str]] = {
    EventType.FEED: N_("Feeding"),
    EventType.WEIGHT: N_("Weight"),
    EventType.LENGTH: N_("Length"),
    EventType.SHED: N_("Shed"),
    EventType.DEFECATION: N_("Defecation"),
    EventType.SUPPLEMENT: N_("Supplement"),
    EventType.HEALTH: N_("Health"),
    EventType.UVB_CHANGE: N_("UVB changed"),
    EventType.WATER: N_("Water changed"),
    EventType.CLEANING: N_("Cleaning"),
    EventType.NOTE: N_("Note"),
}

_PREY_STATE: Final[dict[PreyState, str]] = {
    PreyState.LIVE: N_("live"),
    PreyState.PREKILLED: N_("prekilled"),
    PreyState.FROZEN_THAWED: N_("frozen and thawed"),
}

_LENGTH_MEASURE: Final[dict[LengthMeasure, str]] = {
    LengthMeasure.TOTAL: N_("total length"),
    LengthMeasure.STRAIGHT_CARAPACE: N_("straight carapace length"),
    LengthMeasure.SNOUT_VENT: N_("snout-vent length"),
    LengthMeasure.OTHER: N_("other length"),
}

_FEED_PHASE: Final[dict[FeedPhase, str]] = {
    FeedPhase.MORNING: N_("Morning"),
    FeedPhase.AFTERNOON: N_("Afternoon"),
    FeedPhase.EVENING: N_("Evening"),
}

_SUPPLEMENT_KIND: Final[dict[SupplementKind, str]] = {
    SupplementKind.CALCIUM: N_("calcium"),
    SupplementKind.D3: N_("calcium with D3"),
    SupplementKind.MULTIVITAMIN: N_("multivitamin"),
}


def _from_value[E: StrEnum](table: dict[E, str], enum: type[E], value: E | str) -> str:
    """Look a label up by its enum member or by the value stored for it."""
    try:
        member = value if isinstance(value, enum) else enum(value)
    except ValueError:
        return str(value)
    return gettext(table[member])


def event_type_label(kind: EventType) -> str:
    """Return the translated name of an event type."""
    return gettext(_EVENT_TYPE[kind])


def prey_state_label(state: PreyState | str) -> str:
    """Return the translated name of how prey was offered.

    A stored payload holds the plain value rather than the enum, so a screen
    reading one back can pass the string straight in. An unknown value, which
    only an old record or a hand-edited database can produce, is shown as it
    stands rather than taking the page down.
    """
    return _from_value(_PREY_STATE, PreyState, state)


def feed_phase_label(phase: FeedPhase | str) -> str:
    """Return the translated name of a part of the day."""
    return _from_value(_FEED_PHASE, FeedPhase, phase)


def length_measure_label(measure: LengthMeasure | str) -> str:
    """Return the translated name of a length measurement."""
    return _from_value(_LENGTH_MEASURE, LengthMeasure, measure)


_SHED_PART: Final[dict[str, str]] = {
    "eyecaps": N_("eye caps"),
    "tail": N_("tail tip"),
    "patches": N_("patches on the body"),
}


def shed_part_label(part: str) -> str:
    """Return the translated name of where a shed stayed on."""
    label = _SHED_PART.get(part)
    return gettext(label) if label else part


def supplement_kind_label(kind: SupplementKind | str) -> str:
    """Return the translated name of a supplement."""
    return _from_value(_SUPPLEMENT_KIND, SupplementKind, kind)


_PAIRING_STATUS: Final[dict[PairingStatus, str]] = {
    PairingStatus.PLANNED: N_("Planned"),
    PairingStatus.ACTIVE: N_("Running"),
    PairingStatus.DONE: N_("Finished"),
    PairingStatus.FAILED: N_("Did not take"),
}

_PAIRING_EVENT: Final[dict[PairingEventType, str]] = {
    PairingEventType.INTRODUCTION: N_("Introduced"),
    PairingEventType.LOCK: N_("Locked"),
    PairingEventType.SEPARATED: N_("Separated"),
    PairingEventType.OVULATION: N_("Ovulation"),
    PairingEventType.PRELAY_SHED: N_("Pre-lay shed"),
}


def pairing_status_label(status: PairingStatus) -> str:
    """Return the translated name of where a pairing stands."""
    return gettext(_PAIRING_STATUS[status])


def pairing_event_label(kind: PairingEventType) -> str:
    """Return the translated name of a milestone seen during a pairing."""
    return gettext(_PAIRING_EVENT[kind])


_DOCUMENT_KIND: Final[dict[DocumentKind, str]] = {
    DocumentKind.PHOTO: N_("Photo"),
    DocumentKind.ORIGIN: N_("Proof of origin"),
    DocumentKind.INVOICE: N_("Invoice"),
    DocumentKind.OTHER: N_("Other"),
}


def document_kind_label(kind: DocumentKind | str) -> str:
    """Return the translated name of what an uploaded file is."""
    return _from_value(_DOCUMENT_KIND, DocumentKind, kind)


_MAINTENANCE_ACTION: Final[dict[MaintenanceAction, str]] = {
    MaintenanceAction.INSTALLED: N_("Fitted"),
    MaintenanceAction.REPLACED: N_("Replaced"),
    MaintenanceAction.CLEANED: N_("Cleaned"),
    MaintenanceAction.CHECKED: N_("Checked"),
    MaintenanceAction.REMOVED: N_("Taken out"),
}


def maintenance_action_label(action: MaintenanceAction | str) -> str:
    """Return the translated name of what was done to a part."""
    return _from_value(_MAINTENANCE_ACTION, MaintenanceAction, action)


_COLONY_KIND: Final[dict[ColonyKind, str]] = {
    ColonyKind.RODENT_BREEDING: N_("Breeding group"),
    ColonyKind.RODENT_GROWOUT: N_("Grow-out box"),
    ColonyKind.ROACH: N_("Roach bin"),
    ColonyKind.CRICKET_STORAGE: N_("Cricket store"),
}

# Written as what happened rather than as a noun, because every one of them is
# read in a line of history: "12 fed off", "40 bought in". A noun would leave
# the line reading like a column heading.
_STOCK_REASON: Final[dict[StockReason, str]] = {
    StockReason.BIRTH: N_("born"),
    StockReason.PURCHASE: N_("bought in"),
    StockReason.HARVEST: N_("harvested"),
    StockReason.FEED: N_("fed off"),
    StockReason.DEATH: N_("died"),
    StockReason.CULL: N_("culled"),
    StockReason.CENSUS: N_("counted"),
    StockReason.TRANSFER: N_("moved"),
    StockReason.RETURN: N_("put back"),
    StockReason.SALE: N_("sold"),
}


def colony_kind_label(kind: ColonyKind | str) -> str:
    """Return the translated name of a kind of feeder colony."""
    return _from_value(_COLONY_KIND, ColonyKind, kind)


_COLONY_CHORE: Final[dict[ColonyChoreKind, str]] = {
    ColonyChoreKind.FEED: N_("Feeding the feeders"),
    ColonyChoreKind.WATER: N_("Water or gel"),
    ColonyChoreKind.CLEAN: N_("Cleaning out"),
    ColonyChoreKind.BEDDING: N_("Fresh bedding"),
    ColonyChoreKind.OTHER: N_("Something else"),
}


def colony_chore_label(kind: ColonyChoreKind | str) -> str:
    """Return the translated name of what is done to a feeder colony."""
    return _from_value(_COLONY_CHORE, ColonyChoreKind, kind)


def stock_reason_label(reason: StockReason | str) -> str:
    """Return the translated name of why the stock changed."""
    return _from_value(_STOCK_REASON, StockReason, reason)


_SPECIES_GROUP: Final[dict[SpeciesGroup, str]] = {
    SpeciesGroup.SNAKE: N_("Snake"),
    SpeciesGroup.LIZARD: N_("Lizard"),
    SpeciesGroup.TORTOISE: N_("Tortoise"),
    SpeciesGroup.TURTLE: N_("Water turtle"),
    SpeciesGroup.AMPHIBIAN: N_("Amphibian"),
    SpeciesGroup.INVERTEBRATE: N_("Invertebrate"),
    SpeciesGroup.MAMMAL: N_("Small mammal"),
    SpeciesGroup.OTHER: N_("Other"),
}

# The same kinds named as a heading over all of them: "Snakes", not "Snake".
_SPECIES_GROUP_PLURAL: Final[dict[SpeciesGroup, str]] = {
    SpeciesGroup.SNAKE: N_("Snakes"),
    SpeciesGroup.LIZARD: N_("Lizards"),
    SpeciesGroup.TORTOISE: N_("Tortoises"),
    SpeciesGroup.TURTLE: N_("Water turtles"),
    SpeciesGroup.AMPHIBIAN: N_("Amphibians"),
    SpeciesGroup.INVERTEBRATE: N_("Invertebrates"),
    SpeciesGroup.MAMMAL: N_("Small mammals"),
    SpeciesGroup.OTHER: N_("Other animals"),
}

_ACTIVITY: Final[dict[Activity, str]] = {
    Activity.DIURNAL: N_("Active by day"),
    Activity.CREPUSCULAR: N_("Active at dusk"),
    Activity.NOCTURNAL: N_("Active by night"),
}

# Read under a heading that already says "ultraviolet", so the Czech is only
# the verdict. The English keeps the letters so each message is one of a kind.
_UVB_NEED: Final[dict[UvbNeed, str]] = {
    UvbNeed.NONE: N_("UV not needed"),
    UvbNeed.BENEFICIAL: N_("UV helps"),
    UvbNeed.REQUIRED: N_("UV needed"),
}

_BRUMATION: Final[dict[Brumation, str]] = {
    Brumation.NONE: N_("Not cooled"),
    Brumation.OPTIONAL: N_("Cooling optional"),
    Brumation.RECOMMENDED: N_("Cooling advised"),
}

_EXPERIENCE: Final[dict[Experience, str]] = {
    Experience.BEGINNER: N_("Beginner"),
    Experience.INTERMEDIATE: N_("Some experience"),
    Experience.ADVANCED: N_("Experienced keepers"),
}

# The appendix and the annex are recorded as fact and shown as fact. What either
# means for one keeper and one animal depends on where they live and on the
# papers the animal came with, which the add-on has no way of knowing.
_CITES: Final[dict[CitesAppendix, str]] = {
    CitesAppendix.NONE: N_("Not on CITES"),
    CitesAppendix.ONE: N_("CITES Appendix I"),
    CitesAppendix.TWO: N_("CITES Appendix II"),
    CitesAppendix.THREE: N_("CITES Appendix III"),
}

_EU_ANNEX: Final[dict[EuAnnex, str]] = {
    EuAnnex.NONE: N_("In no annex"),
    EuAnnex.A: N_("EU Annex A"),
    EuAnnex.B: N_("EU Annex B"),
    EuAnnex.C: N_("EU Annex C"),
    EuAnnex.D: N_("EU Annex D"),
}

_RECORD_SOURCE: Final[dict[RecordSource, str]] = {
    RecordSource.BUILTIN: N_("Shipped with the add-on"),
    RecordSource.OWN: N_("Written here"),
}

# Headings for the care sheet. None of them is a bare noun the rest of the panel
# already uses: `Housing` is the menu, `Breeding` is a status and a menu, and a
# heading that reuses either reads as a link to somewhere else.
_CARE_SECTION: Final[dict[str, str]] = {
    "overview": N_("About the species"),
    "housing": N_("What it lives in"),
    "climate": N_("Warmth and humidity"),
    "diet": N_("What it eats"),
    "substrate": N_("Ground and bedding"),
    "handling": N_("Handling"),
    "health": N_("Health and what goes wrong"),
    "breeding": N_("Breeding this species"),
}


def species_group_label(group: SpeciesGroup | str) -> str:
    """Return the translated name of a kind of kept animal."""
    return _from_value(_SPECIES_GROUP, SpeciesGroup, group)


def species_groups_label(group: SpeciesGroup | str) -> str:
    """Return the translated heading over all the animals of one kind."""
    return _from_value(_SPECIES_GROUP_PLURAL, SpeciesGroup, group)


def activity_label(activity: Activity | str) -> str:
    """Return the translated name of when a species is awake."""
    return _from_value(_ACTIVITY, Activity, activity)


def uvb_label(need: UvbNeed | str) -> str:
    """Return the translated name of how much ultraviolet a species needs."""
    return _from_value(_UVB_NEED, UvbNeed, need)


def brumation_label(brumation: Brumation | str) -> str:
    """Return the translated name of whether a species is cooled."""
    return _from_value(_BRUMATION, Brumation, brumation)


def experience_label(experience: Experience | str) -> str:
    """Return the translated name of how much a species asks of the keeper."""
    return _from_value(_EXPERIENCE, Experience, experience)


def cites_label(appendix: CitesAppendix | str) -> str:
    """Return the translated name of a CITES appendix."""
    return _from_value(_CITES, CitesAppendix, appendix)


def eu_annex_label(annex: EuAnnex | str) -> str:
    """Return the translated name of an annex of Regulation 338/97."""
    return _from_value(_EU_ANNEX, EuAnnex, annex)


def record_source_label(source: RecordSource | str) -> str:
    """Return the translated name of where a row of reference data came from."""
    return _from_value(_RECORD_SOURCE, RecordSource, source)


# Named by how the stock is counted, which is what the kind decides: a
# mealworm is kept like a roach and a hornworm bought like a cricket, and a
# chip reading "Roach" on either would be wrong.
_FEEDER_KIND: Final[dict[FeederKind, str]] = {
    FeederKind.RODENT: N_("Bred in litters"),
    FeederKind.ROACH: N_("Kept as a colony"),
    FeederKind.CRICKET: N_("Bought in batches"),
}

_FEEDER_CARE_SECTION: Final[dict[str, str]] = {
    "about": N_("About the feeder"),
    "keeping": N_("How it is kept"),
    "breeding": N_("How it is bred"),
    "gut_load": N_("Before it is fed"),
    "suits": N_("Who it suits"),
}


def care_section_label(name: str) -> str:
    """Return the translated heading of one section of the care sheet."""
    return gettext(_CARE_SECTION.get(name, name))


def feeder_care_section_label(name: str) -> str:
    """Return the translated heading of one section of a feeder's card."""
    return gettext(_FEEDER_CARE_SECTION.get(name, name))


def feeder_kind_label(kind: FeederKind | str) -> str:
    """Return the translated name of what a feeder species is."""
    return _from_value(_FEEDER_KIND, FeederKind, kind)


# Named by what is in the bowl rather than by biology. `insect_soft` holds an
# earthworm, which is no insect, and a keeper looking for where the worms go
# should find them in the label.
_FOOD_GROUP: Final[dict[FoodGroup, str]] = {
    FoodGroup.RODENT: N_("Rodents"),
    FoodGroup.BIRD: N_("Birds"),
    FoodGroup.INSECT_SOFT: N_("Larvae and worms"),
    FoodGroup.INSECT_HARD: N_("Crickets, roaches and locusts"),
    FoodGroup.AQUATIC: N_("Fish and aquatic prey"),
    # Not "Eggs", which is the clutch on the breeding screens.
    FoodGroup.EGG: N_("Eggs as food"),
    FoodGroup.GREENS: N_("Leafy greens and weeds"),
    FoodGroup.VEGETABLE: N_("Other vegetables"),
    FoodGroup.FRUIT: N_("Fruit"),
    FoodGroup.FLOWER: N_("Flowers"),
    FoodGroup.HAY: N_("Hay and dry grass"),
    FoodGroup.SEED: N_("Seeds and grain"),
    FoodGroup.PELLET: N_("Prepared diet"),
}

_DIET_ROLE: Final[dict[DietRole, str]] = {
    DietRole.STAPLE: N_("Staple"),
    DietRole.OCCASIONAL: N_("Now and then"),
    DietRole.TREAT: N_("As a treat"),
    DietRole.NEVER: N_("Never"),
}


def food_group_label(group: FoodGroup | str) -> str:
    """Return the translated name of a group of food."""
    return _from_value(_FOOD_GROUP, FoodGroup, group)


def diet_role_label(role: DietRole | str) -> str:
    """Return the translated name of what a group of food is to a species."""
    return _from_value(_DIET_ROLE, DietRole, role)


_SUBSTRATE_RATING: Final[dict[SubstrateRating, str]] = {
    SubstrateRating.RECOMMENDED: N_("Recommended"),
    SubstrateRating.USABLE: N_("Usable"),
    SubstrateRating.NEVER: N_("Never"),
}


def substrate_rating_label(rating: SubstrateRating | str) -> str:
    """Return the translated name of what a substrate is to a species."""
    return _from_value(_SUBSTRATE_RATING, SubstrateRating, rating)


_PLANT_VERDICT: Final[dict[PlantVerdict, str]] = {
    PlantVerdict.FREELY: N_("Feed freely"),
    PlantVerdict.MODERATION: N_("In moderation"),
    PlantVerdict.SPARINGLY: N_("Sparingly"),
    PlantVerdict.NEVER: N_("Never"),
}


def plant_verdict_label(verdict: PlantVerdict | str) -> str:
    """Return the translated name of what a plant is to a species."""
    return _from_value(_PLANT_VERDICT, PlantVerdict, verdict)


_SUPPLEMENT_TOPIC: Final[dict[SupplementTopic, str]] = {
    SupplementTopic.CALCIUM: N_("Calcium"),
    SupplementTopic.D3: N_("Vitamin D3"),
    SupplementTopic.MULTIVITAMIN: N_("Multivitamin"),
    SupplementTopic.THIAMINE: N_("Vitamin B1 (thiamine)"),
    SupplementTopic.GUT_LOAD: N_("Gut-loading feeders"),
    SupplementTopic.VITAMIN_C: N_("Vitamin C"),
}

_SUPPLEMENT_ADVICE: Final[dict[SupplementAdvice, str]] = {
    SupplementAdvice.GIVE: N_("Give"),
    SupplementAdvice.NOT_NEEDED: N_("Not needed"),
    SupplementAdvice.DEPENDS: N_("Depends"),
}


def supplement_topic_label(topic: SupplementTopic | str) -> str:
    """Return the translated name of what a species' supplement advice is about."""
    return _from_value(_SUPPLEMENT_TOPIC, SupplementTopic, topic)


def supplement_advice_label(advice: SupplementAdvice | str) -> str:
    """Return the translated name of what the sources say to do about a supplement."""
    return _from_value(_SUPPLEMENT_ADVICE, SupplementAdvice, advice)


_SALE_CHANNEL: Final[dict[SaleChannel, str]] = {
    SaleChannel.MARKETPLACE: N_("Marketplace"),
    SaleChannel.SOCIAL: N_("Social network"),
    SaleChannel.EXPO: N_("Expo"),
    SaleChannel.DIRECT: N_("Directly"),
    SaleChannel.OTHER: N_("Elsewhere"),
}


def sale_channel_label(channel: SaleChannel | str) -> str:
    """Return the translated name of where an animal is offered."""
    return _from_value(_SALE_CHANNEL, SaleChannel, channel)


_EXPENSE_CATEGORY: Final[dict[ExpenseCategory, str]] = {
    ExpenseCategory.FOOD: N_("Food and feeders"),
    ExpenseCategory.ENERGY: N_("Energy"),
    ExpenseCategory.EQUIPMENT: N_("Equipment"),
    ExpenseCategory.VET: N_("Vet"),
    ExpenseCategory.ANIMALS: N_("Animals bought"),
    ExpenseCategory.FEEDERS: N_("Keeping the feeders"),
    ExpenseCategory.OTHER: N_("Other"),
}


def expense_category_label(category: ExpenseCategory | str) -> str:
    """Return the translated name of what money was spent on."""
    return _from_value(_EXPENSE_CATEGORY, ExpenseCategory, category)


_WISH_KIND: Final[dict[WishKind, str]] = {
    WishKind.PURCHASE: N_("To buy"),
    WishKind.HOLDBACK: N_("To keep back"),
    WishKind.PAIRING_IDEA: N_("Pairing idea"),
    WishKind.REJECTED_CANDIDATE: N_("Passed over"),
    WishKind.EQUIPMENT: N_("Equipment"),
}

_WISH_STATUS: Final[dict[WishStatus, str]] = {
    WishStatus.IDEA: N_("Idea"),
    WishStatus.PLANNED: N_("Planned"),
    WishStatus.DONE: N_("Came true"),
    WishStatus.DROPPED: N_("Dropped"),
}


def wish_kind_label(kind: WishKind | str) -> str:
    """Return the translated name of a kind of plan."""
    return _from_value(_WISH_KIND, WishKind, kind)


def wish_status_label(status: WishStatus | str) -> str:
    """Return the translated name of where a plan stands."""
    return _from_value(_WISH_STATUS, WishStatus, status)


_WISH_PRIORITY: Final[dict[WishPriority, str]] = {
    WishPriority.MUST: N_("Must have"),
    WishPriority.WANT: N_("Would like"),
    WishPriority.SOMEDAY: N_("Some day"),
}

_WISH_NOTE_KIND: Final[dict[WishNoteKind, str]] = {
    WishNoteKind.NOTE: N_("Plain note"),
    WishNoteKind.CONTACT: N_("Talked to a seller"),
    WishNoteKind.OFFER: N_("Heard of an offer"),
    WishNoteKind.DECISION: N_("Decided"),
    WishNoteKind.STATUS: N_("Moved by the add-on"),
}

_WISH_OFFER_STATUS: Final[dict[WishOfferStatus, str]] = {
    WishOfferStatus.OPEN: N_("Being weighed"),
    WishOfferStatus.CHOSEN: N_("The one chosen"),
    WishOfferStatus.REJECTED: N_("Turned down"),
}


def wish_priority_label(priority: WishPriority | str | None) -> str:
    """Return the translated priority of a plan; a plan with none would like it."""
    return _from_value(_WISH_PRIORITY, WishPriority, priority or WishPriority.WANT)


def wish_note_kind_label(kind: WishNoteKind | str) -> str:
    """Return the translated name of a line in a plan's log."""
    return _from_value(_WISH_NOTE_KIND, WishNoteKind, kind)


def wish_offer_status_label(status: WishOfferStatus | str) -> str:
    """Return the translated verdict on an offer."""
    return _from_value(_WISH_OFFER_STATUS, WishOfferStatus, status)
