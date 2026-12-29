"""Enumerations shared by the data model, the forms and the seed files."""

from __future__ import annotations

from enum import StrEnum
from typing import Final


class Inheritance(StrEnum):
    """How a gene is passed on."""

    RECESSIVE = "recessive"
    INCOMPLETE_DOMINANT = "incdom"
    DOMINANT = "dom"
    # A colour or a pattern bred up over generations (Red, Citrus, Tiger): many
    # genes, no Punnett square. An animal shows it or not; the calculator does
    # not cross it.
    POLYGENIC = "poly"


class Zygosity(StrEnum):
    """What an animal carries at a locus."""

    SINGLE = "single"
    SUPER = "super"
    VISUAL = "visual"
    HET = "het"
    POSSIBLE_HET = "poss_het"


class GenotypeIssue(StrEnum):
    """What the hobby reports about a genotype.

    Nothing of it removes an outcome from a cross: a keeper is told what is
    reported, how firmly and where, and decides. `lethal` means reported as not
    hatching or not surviving, which the sources rarely prove.
    """

    LETHAL = "lethal"
    DEFECT = "defect"
    WOBBLE = "wobble"
    FERTILITY = "fertility"
    NOTE = "note"


class IssueZygosity(StrEnum):
    """Which copies of a gene a reported issue needs.

    `single` is one copy of a dominant or incomplete dominant gene, `super`
    two of them, `visual` two copies of a recessive, and `any` whatever makes
    the gene show.
    """

    SINGLE = "single"
    SUPER = "super"
    VISUAL = "visual"
    ANY = "any"


class Confidence(StrEnum):
    """How firmly a shipped statement of the hobby is backed.

    A line of Desert Ghost or a pair of axanthic lines is written down by
    breeders, not measured by a laboratory, and the three levels say which
    kind of evidence the statement stands on: crosses a breeder proved, a
    statement several breeders agree on, or a single report.
    """

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class SpeciesGroup(StrEnum):
    """What kind of animal a kept species is.

    The group is not decoration. It decides which questions a screen asks: a
    tortoise is never offered a shed to record, a snake is never measured by its
    carapace, and an invertebrate has no incubation window worth a field.
    Mammals are the small ones kept in a cage or a tank - gerbils, hamsters,
    degus, chinchillas, guinea pigs, hedgehogs - never dogs, cats or birds.
    """

    SNAKE = "snake"
    LIZARD = "lizard"
    TORTOISE = "tortoise"
    TURTLE = "turtle"
    AMPHIBIAN = "amphibian"
    INVERTEBRATE = "invertebrate"
    MAMMAL = "mammal"
    OTHER = "other"


class RecordSource(StrEnum):
    """Whether a row of reference data was shipped or written by the keeper.

    A shipped row is kept up to date by the seed. A row the keeper wrote, or a
    shipped row they have edited, is theirs: the seed reads it and leaves it
    alone, because a default that undoes what somebody typed is worse than no
    default at all.
    """

    BUILTIN = "builtin"
    OWN = "own"


class Activity(StrEnum):
    """When a species is awake."""

    DIURNAL = "diurnal"
    CREPUSCULAR = "crepuscular"
    NOCTURNAL = "nocturnal"


class UvbNeed(StrEnum):
    """How much a species needs ultraviolet light."""

    NONE = "none"
    BENEFICIAL = "beneficial"
    REQUIRED = "required"


class Brumation(StrEnum):
    """Whether a species is cooled over winter."""

    NONE = "none"
    OPTIONAL = "optional"
    RECOMMENDED = "recommended"


class Experience(StrEnum):
    """How much keeping a species asks of the keeper."""

    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


class CitesAppendix(StrEnum):
    """Which CITES appendix a species is listed in."""

    NONE = "none"
    ONE = "i"
    TWO = "ii"
    THREE = "iii"


class EuAnnex(StrEnum):
    """Which annex of Council Regulation (EC) No 338/97 a species falls under."""

    NONE = "none"
    A = "a"
    B = "b"
    C = "c"
    D = "d"


class FoodGroup(StrEnum):
    """What kind of food something is, which is what a diet is written in.

    A diet is kept by group rather than by item on purpose. A new size of
    cricket, a new supplier's roach or a weed a keeper found in the garden
    belongs to a group the species already has a verdict on, so nothing has to
    be written twice and nothing new arrives without one.

    The invertebrates are split by their shell, because the research the
    shipped diets come from splits them that way: larvae and worms on one side,
    crickets, roaches and locusts on the other.
    """

    RODENT = "rodent"
    BIRD = "bird"
    INSECT_SOFT = "insect_soft"
    INSECT_HARD = "insect_hard"
    AQUATIC = "aquatic"
    EGG = "egg"
    GREENS = "greens"
    VEGETABLE = "vegetable"
    FRUIT = "fruit"
    FLOWER = "flower"
    HAY = "hay"
    SEED = "seed"
    PELLET = "pellet"


class DietRole(StrEnum):
    """How much of a species' food a group should be."""

    STAPLE = "staple"
    OCCASIONAL = "occasional"
    TREAT = "treat"
    NEVER = "never"


class Sex(StrEnum):
    """Recorded sex of an animal."""

    MALE = "M"
    FEMALE = "F"
    UNKNOWN = "U"


class HatchPrecision(StrEnum):
    """How precisely the hatch date is known."""

    DAY = "day"
    MONTH = "month"
    YEAR = "year"
    UNKNOWN = "unknown"


class Origin(StrEnum):
    """Where an animal came from."""

    OWN = "own"
    BOUGHT = "bought"


class AnimalStatus(StrEnum):
    """Where an animal stands in the collection."""

    BREEDING = "breeding"
    HOLDBACK = "holdback"
    JUVENILE = "juvenile"
    FOR_SALE = "for_sale"
    RESERVED = "reserved"
    SOLD = "sold"
    DECEASED = "deceased"


class EnclosureKind(StrEnum):
    """What kind of enclosure this is."""

    RACK_BOX = "rack_box"
    TERRARIUM = "terrarium"
    INCUBATOR = "incubator"
    QUARANTINE = "quarantine"
    RODENT_RACK = "rodent_rack"
    ROACH_BIN = "roach_bin"
    CRICKET_BIN = "cricket_bin"


class AxisLabelling(StrEnum):
    """How the shelves or the columns of a rack are labelled."""

    NUMBER = "number"
    LETTER = "letter"
    CUSTOM = "custom"


class CompartmentKind(StrEnum):
    """What one compartment of a cabinet holds.

    Only the first three hold animals. The rest are drawn so the picture is
    the keeper's actual cabinet rather than a diagram of the animal parts, but
    they carry no records of their own.
    """

    TERRARIUM = "terrarium"
    RACK = "rack"
    INCUBATOR = "incubator"
    TECHNICAL = "technical"
    STORAGE = "storage"
    WARDROBE = "wardrobe"
    DRAWERS = "drawers"
    APPLIANCE = "appliance"
    EMPTY = "empty"


class EntityScope(StrEnum):
    """What a Home Assistant entity is attached to.

    The order of the members is the order they are resolved in: the most
    specific attachment wins. A probe in one box beats one on its shelf, which
    beats one on its column, which beats one on the whole rack, and a reading
    for the whole room is the last resort.
    """

    ENCLOSURE = "enclosure"
    SHELF = "shelf"
    COLUMN = "column"
    RACK = "rack"
    COMPARTMENT = "compartment"
    CABINET = "cabinet"
    CIRCUIT = "circuit"
    ROOM = "room"


class TemplateKind(StrEnum):
    """What a stored housing template builds."""

    RACK = "rack"
    CABINET = "cabinet"


class TemplateSource(StrEnum):
    """Where a template came from."""

    BUILTIN = "builtin"
    OWN = "own"


class Season(StrEnum):
    """Which part of the year a climate target applies to."""

    YEAR_ROUND = "year_round"
    COOLING = "cooling"
    BREEDING = "breeding"
    INCUBATION = "incubation"


class PlacementReason(StrEnum):
    """Why an animal moved."""

    ARRIVAL = "arrival"
    MOVE = "move"
    QUARANTINE = "quarantine"
    PAIRING = "pairing"
    GROWOUT = "growout"
    SALE = "sale"
    DEATH = "death"
    OTHER = "other"


class MaintenanceKind(StrEnum):
    """What wears out and has to be looked after."""

    UVB_TUBE = "uvb_tube"
    HEAT_MAT = "heat_mat"
    HEAT_CABLE = "heat_cable"
    THERMOSTAT = "thermostat"
    LAMP = "lamp"
    SUBSTRATE = "substrate"
    FILTER = "filter"
    # The whole place taken apart and cleaned: not a part, but it falls due
    # on a cycle all the same.
    CLEANING = "cleaning"
    OTHER = "other"


class MaintenanceAction(StrEnum):
    """What was done to a part."""

    INSTALLED = "installed"
    REPLACED = "replaced"
    CLEANED = "cleaned"
    CHECKED = "checked"
    REMOVED = "removed"


class CircuitKind(StrEnum):
    """What an electrical circuit feeds."""

    HEATING = "heating"
    LIGHTING = "lighting"
    UVB = "uvb"
    POWER = "power"
    OTHER = "other"


class EntityRole(StrEnum):
    """What the attached entity measures or controls."""

    TEMP_WARM = "temp_warm"
    TEMP_COOL = "temp_cool"
    TEMP_AMBIENT = "temp_ambient"
    HUMIDITY = "humidity"
    THERMOSTAT = "thermostat"
    HEATING = "heating"
    LIGHT = "light"
    UVB = "uvb"
    CAMERA = "camera"
    OTHER = "other"


class EventType(StrEnum):
    """What happened."""

    FEED = "feed"
    WEIGHT = "weight"
    LENGTH = "length"
    SHED = "shed"
    DEFECATION = "defecation"
    SUPPLEMENT = "supplement"
    HEALTH = "health"
    UVB_CHANGE = "uvb_change"
    # Done to a place, not to an animal: whoever lives there shares it.
    WATER = "water"
    CLEANING = "cleaning"
    NOTE = "note"


class PreyState(StrEnum):
    """How the prey was offered."""

    LIVE = "live"
    PREKILLED = "prekilled"
    FROZEN_THAWED = "frozen_thawed"


class FeedPhase(StrEnum):
    """The part of the day a feed was given in, worked out from its time."""

    MORNING = "morning"
    AFTERNOON = "afternoon"
    EVENING = "evening"


class LengthMeasure(StrEnum):
    """Which length was measured."""

    TOTAL = "total"
    STRAIGHT_CARAPACE = "scl"
    # Snout to vent: what a lizard is measured by, because a tail can be lost
    # and grows back shorter.
    SNOUT_VENT = "svl"
    OTHER = "other"


class SupplementKind(StrEnum):
    """Which supplement was dusted or given."""

    CALCIUM = "calcium"
    D3 = "d3"
    MULTIVITAMIN = "multivit"


class SupplementTopic(StrEnum):
    """What a species' supplement advice is about.

    The first three are what is dusted or sprinkled, and share their values
    with SupplementKind, which records one given. Thiamine is for fish-eaters
    and gut-loading is what is done to feeder insects before they go in: both
    are advice on supplements a keeper looks for in the same place. Vitamin C
    is for the guinea pig, which cannot make its own.
    """

    CALCIUM = "calcium"
    D3 = "d3"
    MULTIVITAMIN = "multivit"
    THIAMINE = "thiamine"
    GUT_LOAD = "gut_load"
    VITAMIN_C = "vitamin_c"


class SupplementAdvice(StrEnum):
    """What the sources say to do about one topic for one species."""

    GIVE = "give"
    NOT_NEEDED = "not_needed"
    # Only under some conditions: D3 where there is too little UVB, a
    # multivitamin where insects rather than a complete diet are the food.
    DEPENDS = "depends"


class PairingStatus(StrEnum):
    """Where a pairing stands in the season."""

    PLANNED = "planned"
    ACTIVE = "active"
    DONE = "done"
    FAILED = "failed"


class PairingEventType(StrEnum):
    """Milestones observed during a pairing."""

    INTRODUCTION = "intro"
    LOCK = "lock"
    SEPARATED = "separated"
    OVULATION = "ovulation"
    PRELAY_SHED = "prelay_shed"


class SaleChannel(StrEnum):
    """Where an animal was sold."""

    MARKETPLACE = "marketplace"
    SOCIAL = "social"
    EXPO = "expo"
    DIRECT = "direct"
    OTHER = "other"


class DocumentKind(StrEnum):
    """What an uploaded file is."""

    PHOTO = "photo"
    ORIGIN = "origin"
    INVOICE = "invoice"
    OTHER = "other"


class ExpenseCategory(StrEnum):
    """What the money was spent on."""

    FOOD = "food"
    ENERGY = "energy"
    EQUIPMENT = "equipment"
    VET = "vet"
    ANIMALS = "animals"
    FEEDERS = "feeders"
    OTHER = "other"


class FeederKind(StrEnum):
    """How a feeder species is kept, which decides how its stock is counted.

    A rodent is counted by the litter, because a litter is what ages from one
    size into the next. A roach bin and a box of bought crickets are counted by
    the movements written against each size, because nothing in them grows into
    a different line on the list.
    """

    RODENT = "rodent"
    ROACH = "roach"
    CRICKET = "cricket"


class ColonyKind(StrEnum):
    """What kind of feeder colony this is."""

    RODENT_BREEDING = "rodent_breeding"
    RODENT_GROWOUT = "rodent_growout"
    ROACH = "roach"
    CRICKET_STORAGE = "cricket_storage"


class ColonyChoreKind(StrEnum):
    """What is done to keep a feeder colony: the bin itself, and the animals in it."""

    FEED = "feed"
    WATER = "water"
    CLEAN = "clean"
    BEDDING = "bedding"
    OTHER = "other"


class SubstrateRating(StrEnum):
    """What a substrate is to a species it lies under.

    A substrate with no rating for a species is not known for it, which is not
    the same as unsuitable, and the card says so rather than guessing.
    """

    RECOMMENDED = "recommended"
    USABLE = "usable"
    NEVER = "never"


class PlantVerdict(StrEnum):
    """What a plant is to a species that eats plants.

    The scale of the plant databases keepers use: feed freely, in moderation,
    sparingly, not at all. It says how far the plant itself can be trusted;
    how large a part of the diet its food group is, is the menu's business.
    """

    FREELY = "freely"
    MODERATION = "moderation"
    SPARINGLY = "sparingly"
    NEVER = "never"


# The food groups a plant can belong to. A plant is never a rodent or an insect,
# and a pellet is made, not grown.
PLANT_GROUPS: Final[tuple[FoodGroup, ...]] = (
    FoodGroup.GREENS,
    FoodGroup.VEGETABLE,
    FoodGroup.FRUIT,
    FoodGroup.FLOWER,
    FoodGroup.HAY,
)


class StockReason(StrEnum):
    """Why the feeder stock changed."""

    BIRTH = "birth"
    PURCHASE = "purchase"
    HARVEST = "harvest"
    FEED = "feed"
    DEATH = "death"
    CULL = "cull"
    CENSUS = "census"
    TRANSFER = "transfer"
    # Live prey offered, refused and taken back out of the box. The column is a
    # plain string with no check, so a new reason needs no migration.
    RETURN = "return"
    # Sold to another keeper: out of the stock, with what it brought in.
    SALE = "sale"


class ReminderKind(StrEnum):
    """What a reminder is about."""

    FEED = "feed"
    WEIGH = "weigh"
    UVB_CHANGE = "uvb_change"
    HATCH = "hatch"
    LOW_STOCK = "low_stock"
    CRICKET_BATCH_AGE = "cricket_batch_age"
    CUSTOM = "custom"


class WishKind(StrEnum):
    """What a plan is: an animal to buy or keep back, a pairing, a passed-over offer, a thing."""

    PURCHASE = "purchase"
    HOLDBACK = "holdback"
    PAIRING_IDEA = "pairing_idea"
    REJECTED_CANDIDATE = "rejected_candidate"
    EQUIPMENT = "equipment"


class WishStatus(StrEnum):
    """Where a plan stands."""

    IDEA = "idea"
    PLANNED = "planned"
    DONE = "done"
    DROPPED = "dropped"


class WishPriority(StrEnum):
    """How much a plan matters against the others when money or room runs short."""

    MUST = "must"
    WANT = "want"
    SOMEDAY = "someday"


class WishNoteKind(StrEnum):
    """What a line in a plan's log records."""

    NOTE = "note"
    CONTACT = "contact"
    OFFER = "offer"
    DECISION = "decision"
    # Written by the add-on itself when the plan moves: never typed.
    STATUS = "status"


class WishOfferStatus(StrEnum):
    """Where one offer under a plan stands."""

    OPEN = "open"
    CHOSEN = "chosen"
    REJECTED = "rejected"
