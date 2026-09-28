"""Translated labels for the closed sets the forms and lists show."""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from app.enums import (
    AnimalStatus,
    CircuitKind,
    ColonyKind,
    CompartmentKind,
    DocumentKind,
    EnclosureKind,
    EntityRole,
    EntityScope,
    EventType,
    HatchPrecision,
    LengthMeasure,
    MaintenanceAction,
    MaintenanceKind,
    Origin,
    PairingEventType,
    PairingStatus,
    PlacementReason,
    PreyState,
    Season,
    Sex,
    StockReason,
    SupplementKind,
    Zygosity,
)
from app.i18n import DEFAULT_LANGUAGE, N_, get_language, gettext
from app.models import Gene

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


def length_measure_label(measure: LengthMeasure | str) -> str:
    """Return the translated name of a length measurement."""
    return _from_value(_LENGTH_MEASURE, LengthMeasure, measure)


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


WOBBLE_WARNING: Final[str] = N_("This gene is linked to a neurological wobble.")
SUPER_WOBBLE_WARNING: Final[str] = N_(
    "The super form of this gene is linked to a neurological wobble."
)


def gene_warning(gene: Gene) -> str:
    """Return everything worth warning about for one gene, as one line."""
    parts: list[str] = []
    if gene.warning_i18n:
        own = gene.warning_i18n.get(get_language()) or gene.warning_i18n.get(DEFAULT_LANGUAGE)
        if own:
            parts.append(own)
    if gene.wobble:
        parts.append(gettext(WOBBLE_WARNING))
    if gene.super_wobble:
        parts.append(gettext(SUPER_WOBBLE_WARNING))
    return " ".join(parts)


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
}


def colony_kind_label(kind: ColonyKind | str) -> str:
    """Return the translated name of a kind of feeder colony."""
    return _from_value(_COLONY_KIND, ColonyKind, kind)


def stock_reason_label(reason: StockReason | str) -> str:
    """Return the translated name of why the stock changed."""
    return _from_value(_STOCK_REASON, StockReason, reason)
