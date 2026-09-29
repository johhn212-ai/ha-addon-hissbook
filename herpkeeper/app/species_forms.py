"""Parsing and validating the species form, with errors tied to their field.

Almost every field is optional, and that is the point. A keeper writing down the
species they actually keep knows its name and roughly how often they feed it;
they do not necessarily know its maximum recorded lifespan or the upper end of
its Ferguson zone, and a form that insists on those is a form nobody finishes.

What is checked is that a number is a number, that it is inside the range a real
animal could occupy, and that a minimum is not above its maximum. The table
carries no check for the last of those, because adding one would mean rebuilding
a table five others point at.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Final

from starlette.datastructures import FormData

from app.enums import (
    Activity,
    Brumation,
    CitesAppendix,
    EuAnnex,
    Experience,
    FeederKind,
    FoodGroup,
    SpeciesGroup,
    UvbNeed,
)
from app.i18n import N_, gettext
from app.seeding import FEEDER_CARE_SECTIONS

# What a feeder kept in a box can be to the animal eating it. Greens and hay
# are bought, not bred, and a colony of them is not a thing.
FEEDER_GROUPS: Final[tuple[FoodGroup, ...]] = (
    FoodGroup.RODENT,
    FoodGroup.BIRD,
    FoodGroup.AQUATIC,
    FoodGroup.INSECT_HARD,
    FoodGroup.INSECT_SOFT,
)

CODE_PATTERN: Final[re.Pattern[str]] = re.compile(r"^[a-z][a-z0-9_]{1,31}$")
PREFIX_PATTERN: Final[re.Pattern[str]] = re.compile(r"^[A-Z][A-Z0-9]{0,7}$")

MAX_NAME_LENGTH: Final[int] = 64
MAX_LATIN_LENGTH: Final[int] = 128
MAX_NOTE_LENGTH: Final[int] = 2000
MAX_SECTION_LENGTH: Final[int] = 4000
MAX_SOURCES: Final[int] = 40
# A feeder card's tips and cautions: short lines, and not a page of them.
MAX_FEEDER_LINES: Final[int] = 12
MAX_FEEDER_LINE_LENGTH: Final[int] = 400

ERROR_REQUIRED: Final[str] = N_("This field is required.")
ERROR_NOT_A_NUMBER: Final[str] = N_("Enter a whole number.")
ERROR_NOT_A_DECIMAL: Final[str] = N_("Enter a number, a decimal point is allowed.")
ERROR_NOT_A_CHOICE: Final[str] = N_("Pick one of the offered values.")
ERROR_TOO_LONG: Final[str] = N_("Use at most {count} characters.")
ERROR_CODE_SHAPE: Final[str] = N_(
    "Use lowercase letters, digits and underscores, starting with a letter."
)
ERROR_PREFIX_SHAPE: Final[str] = N_("Use one to eight capital letters or digits.")
ERROR_CODE_TAKEN: Final[str] = N_("A species with this code already exists.")
ERROR_PREFIX_TAKEN: Final[str] = N_("Another species already marks its animals with this.")
ERROR_NAME_NEEDED: Final[str] = N_("Give the name in at least one language.")
ERROR_ABOVE_MAXIMUM: Final[str] = N_("The smallest value cannot be above the largest.")
ERROR_TOO_MANY_SOURCES: Final[str] = N_("List at most {count} sources.")
ERROR_TOO_MANY_LINES: Final[str] = N_("Write at most {count} lines.")
ERROR_LINE_TOO_LONG: Final[str] = N_("Keep each line to at most {count} characters.")

# What a real animal can occupy. Wide on purpose: the smallest kept gecko and
# the largest kept tortoise both have to fit, and a bound that refuses a real
# animal is worse than one that lets a typo through to be noticed on the card.
BOUNDS: Final[dict[str, tuple[int, int]]] = {
    "feed_interval_juvenile_days": (1, 365),
    "feed_interval_adult_days": (1, 365),
    "incubation_days_min": (1, 400),
    "incubation_days_max": (1, 400),
    "adult_length_mm_min": (1, 20_000),
    "adult_length_mm_max": (1, 20_000),
    "adult_weight_g_min": (1, 500_000),
    "adult_weight_g_max": (1, 500_000),
    "lifespan_years_typical": (1, 200),
    "lifespan_years_max": (1, 200),
}

ORDERED: Final[tuple[tuple[str, str], ...]] = (
    ("incubation_days_min", "incubation_days_max"),
    ("adult_length_mm_min", "adult_length_mm_max"),
    ("adult_weight_g_min", "adult_weight_g_max"),
    ("uvi_min_tenths", "uvi_max_tenths"),
)

CHOICES: Final[dict[str, type]] = {
    "group": SpeciesGroup,
    "activity": Activity,
    "uvb": UvbNeed,
    "brumation": Brumation,
    "experience": Experience,
    "cites": CitesAppendix,
    "eu_annex": EuAnnex,
}


@dataclass
class SpeciesForm:
    """What the species form holds, whether or not it is valid."""

    code: str = ""
    name_cs: str = ""
    name_en: str = ""
    latin: str = ""
    uid_prefix: str = ""
    group: SpeciesGroup = SpeciesGroup.OTHER
    feed_interval_juvenile_days: int | None = None
    feed_interval_adult_days: int | None = None
    incubation_temp_c: float | None = None
    incubation_days_min: int | None = None
    incubation_days_max: int | None = None
    adult_length_mm_min: int | None = None
    adult_length_mm_max: int | None = None
    adult_weight_g_min: int | None = None
    adult_weight_g_max: int | None = None
    lifespan_years_typical: int | None = None
    lifespan_years_max: int | None = None
    activity: Activity | None = None
    uvb: UvbNeed | None = None
    uvi_min_tenths: int | None = None
    uvi_max_tenths: int | None = None
    sheds: bool = True
    brumation: Brumation | None = None
    experience: Experience | None = None
    cites: CitesAppendix = CitesAppendix.NONE
    eu_annex: EuAnnex = EuAnnex.NONE
    care: dict[str, str] = field(default_factory=dict)
    sources: list[dict[str, str]] = field(default_factory=list)
    sources_text: str = ""
    notes: str = ""
    errors: dict[str, str] = field(default_factory=dict)

    @property
    def valid(self) -> bool:
        """Whether nothing was refused."""
        return not self.errors

    @property
    def name_i18n(self) -> dict[str, str]:
        """The name in whichever languages were given."""
        return {
            language: value
            for language, value in (("cs", self.name_cs), ("en", self.name_en))
            if value
        }

    def uvi(self, which: str) -> str:
        """Return an index for the form to show, as the keeper wrote it."""
        tenths = getattr(self, f"uvi_{which}_tenths")
        return "" if tenths is None else f"{tenths / 10:g}"


def _text(data: FormData, key: str) -> str:
    raw = data.get(key)
    return raw.strip() if isinstance(raw, str) else ""


def _length(value: str, key: str, limit: int, errors: dict[str, str]) -> str:
    if len(value) > limit:
        errors[key] = gettext(ERROR_TOO_LONG).format(count=limit)
        return value[:limit]
    return value


def _integer(data: FormData, key: str, errors: dict[str, str]) -> int | None:
    raw = _text(data, key)
    if not raw:
        return None
    try:
        value = int(raw)
    except ValueError:
        errors[key] = gettext(ERROR_NOT_A_NUMBER)
        return None
    low, high = BOUNDS[key]
    if not low <= value <= high:
        errors[key] = gettext(ERROR_NOT_A_NUMBER)
        return None
    return value


def _decimal(
    data: FormData, key: str, low: float, high: float, errors: dict[str, str]
) -> float | None:
    raw = _text(data, key).replace(",", ".")
    if not raw:
        return None
    try:
        value = float(raw)
    except ValueError:
        errors[key] = gettext(ERROR_NOT_A_DECIMAL)
        return None
    if not low <= value <= high:
        errors[key] = gettext(ERROR_NOT_A_DECIMAL)
        return None
    return value


def _choice(data: FormData, key: str, errors: dict[str, str], *, required: bool) -> Any:  # noqa: ANN401
    raw = _text(data, key)
    kind = CHOICES[key]
    if not raw:
        if required:
            errors[key] = gettext(ERROR_NOT_A_CHOICE)
        return None
    try:
        return kind(raw)
    except ValueError:
        errors[key] = gettext(ERROR_NOT_A_CHOICE)
        return None


def parse_sources(raw: str, errors: dict[str, str]) -> list[dict[str, str]]:
    """Read one source per line, written as `Title | https://...`.

    A line with no separator is a source with no link, which is what a book is.
    A line that is only a link keeps the link as its own title, because a source
    the reader can open is worth more than a tidy table.
    """
    found: list[dict[str, str]] = []
    for line in raw.splitlines():
        text = line.strip()
        if not text:
            continue
        title, separator, url = text.partition("|")
        title, url = title.strip(), url.strip()
        if not separator and title.startswith(("http://", "https://")):
            title, url = title, title
        entry = {"title": title[:200]}
        if url:
            entry["url"] = url[:500]
        found.append(entry)
    if len(found) > MAX_SOURCES:
        errors["sources_text"] = gettext(ERROR_TOO_MANY_SOURCES).format(count=MAX_SOURCES)
        return found[:MAX_SOURCES]
    return found


def parse_species_form(data: FormData, sections: tuple[str, ...]) -> SpeciesForm:
    """Read the species form, refusing what cannot be true."""
    form = SpeciesForm()
    errors = form.errors

    form.code = _text(data, "code")
    form.name_cs = _length(_text(data, "name_cs"), "name_cs", MAX_NAME_LENGTH, errors)
    form.name_en = _length(_text(data, "name_en"), "name_en", MAX_NAME_LENGTH, errors)
    form.latin = _length(_text(data, "latin"), "latin", MAX_LATIN_LENGTH, errors)
    form.uid_prefix = _text(data, "uid_prefix").upper()
    form.notes = _length(_text(data, "notes"), "notes", MAX_NOTE_LENGTH, errors)

    if not form.code:
        errors["code"] = gettext(ERROR_REQUIRED)
    elif not CODE_PATTERN.match(form.code):
        errors["code"] = gettext(ERROR_CODE_SHAPE)
    if not form.name_cs and not form.name_en:
        errors["name_cs"] = gettext(ERROR_NAME_NEEDED)
    if not form.latin:
        errors["latin"] = gettext(ERROR_REQUIRED)
    if not form.uid_prefix:
        errors["uid_prefix"] = gettext(ERROR_REQUIRED)
    elif not PREFIX_PATTERN.match(form.uid_prefix):
        errors["uid_prefix"] = gettext(ERROR_PREFIX_SHAPE)

    for key in BOUNDS:
        setattr(form, key, _integer(data, key, errors))
    for key in ("feed_interval_juvenile_days", "feed_interval_adult_days"):
        if getattr(form, key) is None and key not in errors:
            errors[key] = gettext(ERROR_REQUIRED)

    form.incubation_temp_c = _decimal(data, "incubation_temp_c", 0, 60, errors)
    for which in ("min", "max"):
        index = _decimal(data, f"uvi_{which}", 0, 20, errors)
        setattr(form, f"uvi_{which}_tenths", None if index is None else round(index * 10))

    form.group = _choice(data, "group", errors, required=True) or SpeciesGroup.OTHER
    form.cites = _choice(data, "cites", errors, required=True) or CitesAppendix.NONE
    form.eu_annex = _choice(data, "eu_annex", errors, required=True) or EuAnnex.NONE
    form.activity = _choice(data, "activity", errors, required=False)
    form.uvb = _choice(data, "uvb", errors, required=False)
    form.brumation = _choice(data, "brumation", errors, required=False)
    form.experience = _choice(data, "experience", errors, required=False)
    form.sheds = _text(data, "sheds") != ""

    for low, high in ORDERED:
        first, second = getattr(form, low), getattr(form, high)
        if first is not None and second is not None and first > second:
            errors.setdefault(low, gettext(ERROR_ABOVE_MAXIMUM))

    form.care = {
        name: _length(_text(data, f"care_{name}"), f"care_{name}", MAX_SECTION_LENGTH, errors)
        for name in sections
        if _text(data, f"care_{name}")
    }
    form.sources_text = _text(data, "sources_text")
    form.sources = parse_sources(form.sources_text, errors)
    return form


@dataclass
class FeederSpeciesForm:
    """What the feeder species form holds.

    Shorter than the kept species by design. A feeder carries no UID prefix, no
    feeding interval and no incubation window, which is why it has a table of
    its own; what it does carry is how its stock is counted, and that cannot
    change once a colony keeps it.
    """

    code: str = ""
    name_cs: str = ""
    name_en: str = ""
    latin: str = ""
    kind: FeederKind = FeederKind.RODENT
    # What it is to the animal eating it. Left empty, it is offered only to a
    # species whose diet nobody has written down, because it cannot be judged
    # against one that has.
    food_group: FoodGroup | None = None
    # The card, in the language the form is read in: a text per section, and
    # the tips and cautions one per line.
    care: dict[str, str] = field(default_factory=dict)
    tips_text: str = ""
    cautions_text: str = ""
    sources_text: str = ""
    sources: list[dict[str, str]] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)

    @property
    def valid(self) -> bool:
        """Whether nothing was refused."""
        return not self.errors

    @property
    def name_i18n(self) -> dict[str, str]:
        """The name in whichever languages were given."""
        return {
            language: value
            for language, value in (("cs", self.name_cs), ("en", self.name_en))
            if value
        }

    @property
    def tips(self) -> list[str]:
        """The tips, one per line, blank lines dropped."""
        return _lines(self.tips_text)

    @property
    def cautions(self) -> list[str]:
        """The cautions, one per line, blank lines dropped."""
        return _lines(self.cautions_text)


def _lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def _feeder_lines(data: FormData, key: str, errors: dict[str, str]) -> str:
    """Read the tips or the cautions, refusing more or longer lines than a card holds."""
    text = _text(data, key)
    lines = _lines(text)
    if len(lines) > MAX_FEEDER_LINES:
        errors[key] = gettext(ERROR_TOO_MANY_LINES).format(count=MAX_FEEDER_LINES)
    elif any(len(line) > MAX_FEEDER_LINE_LENGTH for line in lines):
        errors[key] = gettext(ERROR_LINE_TOO_LONG).format(count=MAX_FEEDER_LINE_LENGTH)
    return text


def parse_feeder_species_form(data: FormData, *, require_kind: bool = True) -> FeederSpeciesForm:
    """Read the feeder species form."""
    form = FeederSpeciesForm()
    errors = form.errors

    form.code = _text(data, "code")
    form.name_cs = _length(_text(data, "name_cs"), "name_cs", MAX_NAME_LENGTH, errors)
    form.name_en = _length(_text(data, "name_en"), "name_en", MAX_NAME_LENGTH, errors)
    form.latin = _length(_text(data, "latin"), "latin", MAX_LATIN_LENGTH, errors)

    if not form.code:
        errors["code"] = gettext(ERROR_REQUIRED)
    elif not CODE_PATTERN.match(form.code):
        errors["code"] = gettext(ERROR_CODE_SHAPE)
    if not form.name_cs and not form.name_en:
        errors["name_cs"] = gettext(ERROR_NAME_NEEDED)

    raw = _text(data, "kind")
    if not raw:
        if require_kind:
            errors["kind"] = gettext(ERROR_NOT_A_CHOICE)
    else:
        try:
            form.kind = FeederKind(raw)
        except ValueError:
            errors["kind"] = gettext(ERROR_NOT_A_CHOICE)

    raw = _text(data, "food_group")
    if raw:
        group = next((one for one in FEEDER_GROUPS if one.value == raw), None)
        if group is None:
            errors["food_group"] = gettext(ERROR_NOT_A_CHOICE)
        form.food_group = group

    form.care = {
        name: _length(_text(data, f"care_{name}"), f"care_{name}", MAX_SECTION_LENGTH, errors)
        for name in FEEDER_CARE_SECTIONS
        if _text(data, f"care_{name}")
    }
    form.tips_text = _feeder_lines(data, "tips_text", errors)
    form.cautions_text = _feeder_lines(data, "cautions_text", errors)
    form.sources_text = _text(data, "sources_text")
    form.sources = parse_sources(form.sources_text, errors)
    return form


__all__ = [
    "BOUNDS",
    "ERROR_ABOVE_MAXIMUM",
    "ERROR_CODE_SHAPE",
    "ERROR_CODE_TAKEN",
    "ERROR_NAME_NEEDED",
    "ERROR_NOT_A_CHOICE",
    "ERROR_PREFIX_SHAPE",
    "ERROR_PREFIX_TAKEN",
    "ERROR_REQUIRED",
    "FEEDER_GROUPS",
    "FeederSpeciesForm",
    "SpeciesForm",
    "parse_feeder_species_form",
    "parse_sources",
    "parse_species_form",
]
