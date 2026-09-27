"""Translated labels for the closed sets the forms and lists show."""

from __future__ import annotations

from typing import Final

from app.enums import AnimalStatus, EnclosureKind, HatchPrecision, Origin, Sex, Zygosity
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
