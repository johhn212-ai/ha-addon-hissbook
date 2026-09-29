"""Substrate mixes: recipes for the floor of an enclosure, and how much to buy.

A keeper building a desert floor asks two things the substrate ratings do not
answer: how much soil to how much sand, and how many bags. This is where both
are answered.

*A share is a range.* The sources give a desert mix as anything from a third
to seven tenths topsoil, so a recipe keeps the range and the calculator starts
from the middle of each, scaled to a hundred. A keeper's own share is taken as
typed and flagged when it leaves the range, never refused: the range is what
the sources did, not a rule.

*The layer belongs to the species.* How deep the floor has to be depends on
who lives on it - a hatchling tortoise and an adult sulcata share a mix but
not a depth - so a species carries its own layer: the mix, the depth and a
note where the sources agree on the kind of floor but not on a recipe.

*The calculator counts the layer, nothing more.* Floor times depth is the
volume of the layer as it lies. It does not guess how much a bag of dry coir
swells or how far damp soil settles, because no two sources agree on either.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import RecordSource
from app.i18n import N_, collation_key, format_decimal, gettext, local_text
from app.models import (
    Enclosure,
    Species,
    SpeciesBedding,
    SubstrateComponent,
    SubstrateMix,
    SubstrateMixPart,
)
from app.placement import floor_of
from app.seeding import (
    DISMISSED_BEDDING,
    DISMISSED_MIX,
    MAX_DEPTH_CM,
    MIX_TEXTS,
    dismiss,
    write_recipe,
)
from app.species_forms import (
    CODE_PATTERN,
    ERROR_ABOVE_MAXIMUM,
    ERROR_CODE_SHAPE,
    ERROR_NAME_NEEDED,
    ERROR_NOT_A_CHOICE,
    ERROR_NOT_A_DECIMAL,
    ERROR_REQUIRED,
    ERROR_TOO_LONG,
    MAX_NAME_LENGTH,
    parse_sources,
)

# The longest side of a floor the calculator takes, in centimetres: ten metres
# is an outdoor pen, not a typing slip.
MAX_SIDE_CM: Final[float] = 1000.0
# The largest pack anyone buys by the litre.
MAX_PACK_L: Final[float] = 1000.0
MAX_TEXT: Final[int] = 1000

ERROR_CODE_TAKEN: Final[str] = N_("A mix with this code already exists.")
ERROR_SHARE: Final[str] = N_("Enter a share from 0 to 100.")
ERROR_SHARE_PAIR: Final[str] = N_("Give the lowest and the highest share, or leave both empty.")
ERROR_NO_PARTS: Final[str] = N_("Give at least one component a share.")
ERROR_CANNOT_ADD_UP: Final[str] = N_(
    "The shares cannot add up to a hundred: the lowest together make {low} %, the highest {high} %."
)
ERROR_NO_FLOOR: Final[str] = N_("This place has no floor size written down.")
ERROR_NOTHING_SHARED: Final[str] = N_("Give at least one component a share above zero.")

# What the middle of a range is rounded to when it becomes the depth the
# calculator starts from: half a centimetre is as fine as anybody measures.
_DEPTH_STEP: Final[float] = 0.5


def _plain(value: float | None) -> str:
    """Write a number for a form field in the reader's notation, without grouping."""
    return "" if value is None else format_decimal(value, "0.##")


def _parse_decimal(raw: str, low: float, high: float) -> float | None:
    """Read a number a keeper typed, with a decimal point or a comma.

    Returns None for anything that is not a finite number between the bounds,
    which is what "nan" and "inf" are not.
    """
    try:
        value = float(raw.replace(",", ".").replace(" ", ""))
    except ValueError:
        return None
    if not math.isfinite(value) or not low <= value <= high:
        return None
    return value


def _field(data: Mapping[str, Any], key: str) -> str:
    raw = data.get(key)
    return raw.strip() if isinstance(raw, str) else ""


# The catalogue


@dataclass(frozen=True)
class Part:
    """One component of a mix and the range of its share."""

    component: SubstrateComponent
    low: int
    high: int

    @property
    def middle(self) -> float:
        """The middle of the range, which is where the calculator starts."""
        return (self.low + self.high) / 2


def parts_of(session: Session, mix: SubstrateMix) -> list[Part]:
    """Return a mix's components in the order the recipe lists them."""
    rows = session.execute(
        select(SubstrateMixPart, SubstrateComponent)
        .join(SubstrateComponent, SubstrateComponent.id == SubstrateMixPart.component_id)
        .where(SubstrateMixPart.mix_id == mix.id)
        .order_by(SubstrateMixPart.position, SubstrateMixPart.id)
    ).all()
    return [Part(component, part.share_min_pct, part.share_max_pct) for part, component in rows]


def starting_shares(parts: list[Part]) -> list[int]:
    """Return whole shares that add up to a hundred, from the middle of each range.

    The middles are scaled to a hundred and rounded by the largest remainder,
    so the shares a keeper sees add up exactly and each stays as near its
    middle as whole numbers allow.
    """
    total = sum(part.middle for part in parts)
    if not parts or total <= 0:
        return [0 for _ in parts]
    exact = [part.middle * 100 / total for part in parts]
    shares = [math.floor(value) for value in exact]
    order = sorted(range(len(parts)), key=lambda index: exact[index] - shares[index], reverse=True)
    for index in order[: 100 - sum(shares)]:
        shares[index] += 1
    return shares


def components(session: Session) -> list[SubstrateComponent]:
    """Return everything a mix can be made of, by name."""
    rows = session.scalars(select(SubstrateComponent))
    return sorted(rows, key=lambda row: collation_key(local_text(row.name_i18n)))


def every(session: Session) -> list[SubstrateMix]:
    """Return every mix, by name."""
    rows = session.scalars(select(SubstrateMix))
    return sorted(rows, key=lambda row: collation_key(local_text(row.name_i18n)))


@dataclass(frozen=True)
class Layer:
    """A part of a mix as the drawing of it shows it: a band as thick as its share."""

    part: Part
    share: int


@dataclass(frozen=True)
class MixSummary:
    """One mix in the list."""

    mix: SubstrateMix
    parts: list[Part]
    shares: list[int]
    species: int

    @property
    def layers(self) -> list[Layer]:
        """The components with a share, for the drawing."""
        return [
            Layer(part, share) for part, share in zip(self.parts, self.shares, strict=True) if share
        ]


def _users(session: Session) -> dict[int, int]:
    counted: dict[int, int] = {}
    for mix_id in session.scalars(
        select(SpeciesBedding.mix_id).where(SpeciesBedding.mix_id.is_not(None))
    ):
        counted[mix_id] = counted.get(mix_id, 0) + 1
    return counted


def listing(session: Session) -> list[MixSummary]:
    """Return every mix with its parts and how many species are kept on it."""
    users = _users(session)
    found: list[MixSummary] = []
    for mix in every(session):
        parts = parts_of(session, mix)
        found.append(MixSummary(mix, parts, starting_shares(parts), users.get(mix.id, 0)))
    return found


@dataclass(frozen=True)
class Use:
    """A species kept on a mix, with the layer it asks for."""

    species: Species
    bedding: SpeciesBedding


@dataclass(frozen=True)
class MixCard:
    """Everything the add-on knows about one mix."""

    mix: SubstrateMix
    parts: list[Part]
    shares: list[int]
    used_by: list[Use]

    @property
    def layers(self) -> list[Layer]:
        """The components with a share, for the drawing."""
        return [
            Layer(part, share) for part, share in zip(self.parts, self.shares, strict=True) if share
        ]

    @property
    def removable(self) -> bool:
        """Whether taking it away would leave a species' layer pointing at nothing."""
        return not self.used_by


def card_of(session: Session, mix: SubstrateMix) -> MixCard:
    """Gather the card of one mix."""
    parts = parts_of(session, mix)
    uses = [
        Use(species, bedding)
        for bedding, species in session.execute(
            select(SpeciesBedding, Species)
            .join(Species, Species.id == SpeciesBedding.species_id)
            .where(SpeciesBedding.mix_id == mix.id)
        ).all()
    ]
    uses.sort(key=lambda use: collation_key(local_text(use.species.name_i18n)))
    return MixCard(mix, parts, starting_shares(parts), uses)


def bedding_of(session: Session, species: Species) -> SpeciesBedding | None:
    """Return the layer written down for a species, if any."""
    return session.scalar(select(SpeciesBedding).where(SpeciesBedding.species_id == species.id))


@dataclass(frozen=True)
class SpeciesLayer:
    """A species' layer as its card shows it."""

    bedding: SpeciesBedding
    mix: SubstrateMix | None


def layer_of(session: Session, species: Species) -> SpeciesLayer | None:
    """Return a species' layer with the mix it names."""
    bedding = bedding_of(session, species)
    if bedding is None:
        return None
    mix = session.get(SubstrateMix, bedding.mix_id) if bedding.mix_id is not None else None
    return SpeciesLayer(bedding, mix)


def delete(session: Session, mix: SubstrateMix) -> bool:
    """Take a mix away, but only while no species' layer names it.

    A shipped one is remembered as taken away, or the next start would put it
    back.
    """
    if not card_of(session, mix).removable:
        return False
    for part in session.scalars(select(SubstrateMixPart).where(SubstrateMixPart.mix_id == mix.id)):
        session.delete(part)
    if mix.source is RecordSource.BUILTIN:
        dismiss(session, DISMISSED_MIX, mix.code)
    session.flush()
    session.delete(mix)
    session.flush()
    return True


# The calculator


@dataclass(frozen=True)
class Place:
    """A place the calculator can take the floor from."""

    enclosure: Enclosure
    length_cm: float
    width_cm: float


def places(session: Session) -> list[Place]:
    """Return every place whose floor is known, by name, longer side first."""
    found: list[Place] = []
    for enclosure in session.scalars(select(Enclosure)):
        floor = floor_of(session, enclosure)
        if floor.long_mm is None or floor.short_mm is None:
            continue
        found.append(Place(enclosure, floor.long_mm / 10, floor.short_mm / 10))
    found.sort(key=lambda place: collation_key(place.enclosure.name))
    return found


@dataclass
class Line:
    """One component in the calculator: the share and the pack a keeper gave."""

    part: Part
    share_text: str
    pack_text: str
    share: float | None = None
    pack: float | None = None
    litres: float | None = None
    packs: int | None = None
    error: str = ""

    @property
    def outside(self) -> bool:
        """Whether the share leaves the range the sources give."""
        return self.share is not None and not self.part.low <= self.share <= self.part.high


@dataclass
class Calculation:
    """What the calculator was asked and what it found."""

    length_text: str
    width_text: str
    depth_text: str
    lines: list[Line]
    # The depth the sources give for this layer: the species' own where the
    # calculator was opened from a species, the mix's otherwise.
    depth_low: float | None
    depth_high: float | None
    species: Species | None = None
    place: Enclosure | None = None
    asked: bool = False
    errors: dict[str, str] = field(default_factory=dict)
    length: float | None = None
    width: float | None = None
    depth: float | None = None
    volume: float | None = None
    total_share: float | None = None

    @property
    def done(self) -> bool:
        """Whether there is a result to show."""
        return self.volume is not None

    @property
    def rescaled(self) -> bool:
        """Whether the shares did not add up to a hundred and were scaled to it."""
        return self.total_share is not None and abs(self.total_share - 100) > 0.05

    @property
    def depth_outside(self) -> bool:
        """Whether the depth leaves the range the sources give."""
        if self.depth is None:
            return False
        if self.depth_low is not None and self.depth < self.depth_low:
            return True
        return self.depth_high is not None and self.depth > self.depth_high

    @property
    def outside(self) -> list[Line]:
        """The components whose share leaves the sources' range."""
        return [line for line in self.lines if line.outside]


def _depth_range(
    mix: SubstrateMix, bedding: SpeciesBedding | None
) -> tuple[float | None, float | None]:
    if bedding is not None and bedding.depth_min_cm is not None:
        return bedding.depth_min_cm, bedding.depth_max_cm
    return mix.depth_min_cm, mix.depth_max_cm


def _starting_depth(low: float | None, high: float | None) -> float | None:
    if low is None or high is None:
        return None
    middle = (low + high) / 2
    return max(_DEPTH_STEP, round(middle / _DEPTH_STEP) * _DEPTH_STEP)


def calculate(
    session: Session,
    mix: SubstrateMix,
    data: Mapping[str, Any],
    *,
    species: Species | None = None,
    place: Enclosure | None = None,
) -> Calculation:
    """Read the calculator's query and work out the layer and each component.

    With nothing asked the form comes back filled with where to start: the
    middle of each share's range and of the depth. A place, when given, sets
    the floor; the depth and the shares still come from the query.
    """
    parts = parts_of(session, mix)
    shares = starting_shares(parts)
    bedding = bedding_of(session, species) if species is not None else None
    low, high = _depth_range(mix, bedding)
    asked = any(_field(data, key) for key in ("length", "width", "depth")) or place is not None

    # A query that names no share at all - a link from a species' card, a
    # place picked - starts from the middle too. One that names some takes
    # an empty share as none of that component.
    given = any(f"share_{part.component.code}" in data for part in parts)
    lines = [
        Line(
            part=part,
            share_text=_field(data, f"share_{part.component.code}") if given else _plain(share),
            pack_text=_field(data, f"pack_{part.component.code}"),
        )
        for part, share in zip(parts, shares, strict=True)
    ]
    found = Calculation(
        length_text=_field(data, "length"),
        width_text=_field(data, "width"),
        depth_text=_field(data, "depth") or _plain(_starting_depth(low, high)),
        lines=lines,
        depth_low=low,
        depth_high=high,
        species=species,
        place=place,
        asked=asked,
    )
    if place is not None:
        floor = floor_of(session, place)
        if floor.long_mm is None or floor.short_mm is None:
            found.errors["place"] = gettext(ERROR_NO_FLOOR)
        else:
            found.length_text = _plain(floor.long_mm / 10)
            found.width_text = _plain(floor.short_mm / 10)
    if not asked:
        return found
    _read_numbers(found)
    if found.errors:
        return found
    _work_out(found)
    return found


def _read_numbers(found: Calculation) -> None:
    errors = found.errors
    for key, text, top in (
        ("length", found.length_text, MAX_SIDE_CM),
        ("width", found.width_text, MAX_SIDE_CM),
        ("depth", found.depth_text, MAX_DEPTH_CM),
    ):
        if not text:
            errors.setdefault(key, gettext(ERROR_REQUIRED))
            continue
        value = _parse_decimal(text, _DEPTH_STEP if key == "depth" else 1.0, top)
        if value is None:
            errors[key] = gettext(ERROR_NOT_A_DECIMAL)
        setattr(found, key, value)
    for line in found.lines:
        if line.share_text:
            line.share = _parse_decimal(line.share_text, 0.0, 100.0)
            if line.share is None:
                line.error = gettext(ERROR_SHARE)
                errors[f"share_{line.part.component.code}"] = line.error
        else:
            line.share = 0.0
        if line.pack_text:
            line.pack = _parse_decimal(line.pack_text, 0.1, MAX_PACK_L)
            if line.pack is None:
                line.error = gettext(ERROR_NOT_A_DECIMAL)
                errors[f"pack_{line.part.component.code}"] = line.error
    if not errors and not any(line.share for line in found.lines):
        errors["shares"] = gettext(ERROR_NOTHING_SHARED)


def _work_out(found: Calculation) -> None:
    if found.length is None or found.width is None or found.depth is None:  # pragma: no cover
        return
    found.volume = found.length * found.width * found.depth / 1000
    found.total_share = sum(line.share or 0.0 for line in found.lines)
    for line in found.lines:
        if not line.share:
            continue
        line.litres = found.volume * line.share / found.total_share
        if line.pack:
            # A hair below a whole number of packs is that number, not one more.
            line.packs = math.ceil(line.litres / line.pack - 1e-9)


# The mix form


@dataclass
class PartLine:
    """One component in the mix form, with the range the keeper typed."""

    component: SubstrateComponent
    low_text: str = ""
    high_text: str = ""
    low: int | None = None
    high: int | None = None
    error: str = ""


@dataclass
class MixForm:
    """What the mix form holds. The texts are in the panel's language."""

    lines: list[PartLine]
    code: str = ""
    name_cs: str = ""
    name_en: str = ""
    depth_min_text: str = ""
    depth_max_text: str = ""
    depth_min: float | None = None
    depth_max: float | None = None
    texts: dict[str, str] = field(default_factory=dict)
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
    def recipe(self) -> list[tuple[str, int, int]]:
        """The components with a share, in the order of the form."""
        return [
            (line.component.code, line.low, line.high)
            for line in self.lines
            if line.low is not None and line.high is not None
        ]


def _sources_text(sources: list[dict[str, str]] | None) -> str:
    return "\n".join(
        f"{source.get('title', '')} | {source['url']}" if source.get("url") else source["title"]
        for source in sources or []
    )


def empty_form(session: Session) -> MixForm:
    """Return the form for a new mix, one empty line per component."""
    return MixForm(lines=[PartLine(component) for component in components(session)])


def form_of(session: Session, mix: SubstrateMix, language: str) -> MixForm:
    """Fill the mix form from one already written down, its parts first."""
    parts = {part.component.id: part for part in parts_of(session, mix)}
    ordered = [part.component for part in parts_of(session, mix)]
    rest = [component for component in components(session) if component.id not in parts]
    lines = [
        PartLine(
            component,
            low_text=str(parts[component.id].low) if component.id in parts else "",
            high_text=str(parts[component.id].high) if component.id in parts else "",
        )
        for component in ordered + rest
    ]
    names = mix.name_i18n or {}
    return MixForm(
        lines=lines,
        code=mix.code,
        name_cs=names.get("cs", ""),
        name_en=names.get("en", ""),
        depth_min_text=_plain(mix.depth_min_cm),
        depth_max_text=_plain(mix.depth_max_cm),
        texts={name: (getattr(mix, f"{name}_i18n") or {}).get(language, "") for name in MIX_TEXTS},
        sources_text=_sources_text(mix.sources),
    )


def _share(text: str) -> int | None:
    if not (text.isascii() and text.isdigit()):
        return None
    value = int(text)
    return value if 0 <= value <= 100 else None


def _read_depth(
    data: Mapping[str, Any], errors: dict[str, str]
) -> tuple[str, str, float | None, float | None]:
    low_text, high_text = _field(data, "depth_min"), _field(data, "depth_max")
    low = _parse_decimal(low_text, 0.0, MAX_DEPTH_CM) if low_text else None
    high = _parse_decimal(high_text, 0.0, MAX_DEPTH_CM) if high_text else None
    if low_text and low is None:
        errors["depth_min"] = gettext(ERROR_NOT_A_DECIMAL)
    if high_text and high is None:
        errors["depth_max"] = gettext(ERROR_NOT_A_DECIMAL)
    if low is not None and high is None and not high_text:
        high = low
    if high is not None and low is None and not low_text:
        low = high
    if low is not None and high is not None and low > high:
        errors["depth_min"] = gettext(ERROR_ABOVE_MAXIMUM)
    return low_text, high_text, low, high


def parse_form(session: Session, data: Mapping[str, Any]) -> MixForm:
    """Read the mix form: the names, the depth, the texts and a range per component."""
    form = MixForm(lines=[])
    errors = form.errors
    form.code = _field(data, "code")
    form.name_cs = _field(data, "name_cs")[:MAX_NAME_LENGTH]
    form.name_en = _field(data, "name_en")[:MAX_NAME_LENGTH]
    if not form.code:
        errors["code"] = gettext(ERROR_REQUIRED)
    elif not CODE_PATTERN.match(form.code):
        errors["code"] = gettext(ERROR_CODE_SHAPE)
    if not form.name_cs and not form.name_en:
        errors["name_cs"] = gettext(ERROR_NAME_NEEDED)
    form.depth_min_text, form.depth_max_text, form.depth_min, form.depth_max = _read_depth(
        data, errors
    )
    for name in MIX_TEXTS:
        text = _field(data, name)
        if len(text) > MAX_TEXT:
            errors[name] = gettext(ERROR_TOO_LONG).format(count=MAX_TEXT)
            text = text[:MAX_TEXT]
        form.texts[name] = text
    form.sources_text = _field(data, "sources_text")
    form.sources = parse_sources(form.sources_text, errors)

    for component in components(session):
        code = component.code
        line = PartLine(component, _field(data, f"low_{code}"), _field(data, f"high_{code}"))
        form.lines.append(line)
        if not line.low_text and not line.high_text:
            continue
        if not line.low_text or not line.high_text:
            line.error = gettext(ERROR_SHARE_PAIR)
        else:
            line.low, line.high = _share(line.low_text), _share(line.high_text)
            if line.low is None or line.high is None:
                line.error = gettext(ERROR_SHARE)
            elif line.low > line.high:
                line.error = gettext(ERROR_ABOVE_MAXIMUM)
        if line.error:
            errors[f"part_{code}"] = line.error
            line.low = line.high = None
    # The lines are shown in the order the keeper filled them in: the recipe's
    # components first, as they were posted.
    order = [str(code) for code in (data.get("order") or "").split(",") if code]
    form.lines.sort(
        key=lambda line: (
            order.index(line.component.code) if line.component.code in order else len(order)
        )
    )
    recipe = form.recipe
    if not recipe and not any(key.startswith("part_") for key in errors):
        errors["parts"] = gettext(ERROR_NO_PARTS)
    elif recipe:
        low = sum(part[1] for part in recipe)
        high = sum(part[2] for part in recipe)
        if low > 100 or high < 100:
            errors["parts"] = gettext(ERROR_CANNOT_ADD_UP).format(low=low, high=high)
    return form


def write(session: Session, mix: SubstrateMix, form: MixForm, language: str) -> None:
    """Put the form on a mix, keeping the texts in the other language."""
    mix.code = form.code
    mix.name_i18n = form.name_i18n
    mix.depth_min_cm = form.depth_min
    mix.depth_max_cm = form.depth_max
    for name in MIX_TEXTS:
        texts = dict(getattr(mix, f"{name}_i18n") or {})
        if form.texts.get(name):
            texts[language] = form.texts[name]
        else:
            texts.pop(language, None)
        setattr(mix, f"{name}_i18n", texts or None)
    mix.sources = form.sources or None
    mix.customised = True
    session.flush()
    write_recipe(session, mix, form.recipe)


def code_taken(session: Session, form: MixForm, mix: SubstrateMix | None) -> None:
    """Refuse a code another mix already has."""
    found = session.scalar(select(SubstrateMix).where(SubstrateMix.code == form.code))
    if found is not None and (mix is None or found.id != mix.id):
        form.errors["code"] = gettext(ERROR_CODE_TAKEN)


# A species' layer


@dataclass
class BeddingForm:
    """What the layer form of one species holds. The note is in the panel's language."""

    mix_id: int | None = None
    depth_min_text: str = ""
    depth_max_text: str = ""
    depth_min: float | None = None
    depth_max: float | None = None
    note: str = ""
    errors: dict[str, str] = field(default_factory=dict)

    @property
    def valid(self) -> bool:
        """Whether nothing was refused."""
        return not self.errors

    @property
    def empty(self) -> bool:
        """Whether the form says nothing, which takes the layer away."""
        return self.mix_id is None and self.depth_min is None and not self.note


def bedding_form_of(session: Session, species: Species, language: str) -> BeddingForm:
    """Fill the layer form with what the species has."""
    bedding = bedding_of(session, species)
    if bedding is None:
        return BeddingForm()
    return BeddingForm(
        mix_id=bedding.mix_id,
        depth_min_text=_plain(bedding.depth_min_cm),
        depth_max_text=_plain(bedding.depth_max_cm),
        note=(bedding.note_i18n or {}).get(language, ""),
    )


def parse_bedding_form(session: Session, data: Mapping[str, Any]) -> BeddingForm:
    """Read the layer form."""
    form = BeddingForm()
    errors = form.errors
    raw = _field(data, "mix_id")
    if raw:
        if raw.isascii() and raw.isdigit() and session.get(SubstrateMix, int(raw)) is not None:
            form.mix_id = int(raw)
        else:
            errors["mix_id"] = gettext(ERROR_NOT_A_CHOICE)
    form.depth_min_text, form.depth_max_text, form.depth_min, form.depth_max = _read_depth(
        data, errors
    )
    form.note = _field(data, "note")
    if len(form.note) > MAX_TEXT:
        errors["note"] = gettext(ERROR_TOO_LONG).format(count=MAX_TEXT)
        form.note = form.note[:MAX_TEXT]
    return form


def save_bedding(session: Session, species: Species, form: BeddingForm, language: str) -> bool:
    """Write the form over the species' layer and say whether anything changed.

    An empty form takes the layer away, and a shipped one is remembered as
    taken away. The note is edited in the panel's language only, and the
    sources stay with the row: they are what the shipped figures were read in.
    """
    bedding = bedding_of(session, species)
    if form.empty:
        if bedding is None:
            return False
        if bedding.source is RecordSource.BUILTIN:
            dismiss(session, DISMISSED_BEDDING, species.code)
        session.delete(bedding)
        session.flush()
        return True
    notes = dict(bedding.note_i18n or {}) if bedding is not None else {}
    if form.note:
        notes[language] = form.note
    else:
        notes.pop(language, None)
    values = {
        "mix_id": form.mix_id,
        "depth_min_cm": form.depth_min,
        "depth_max_cm": form.depth_max,
        "note_i18n": notes or None,
    }
    if bedding is None:
        session.add(SpeciesBedding(species_id=species.id, source=RecordSource.OWN, **values))
        session.flush()
        return True
    if all(getattr(bedding, key) == value for key, value in values.items()):
        return False
    for key, value in values.items():
        setattr(bedding, key, value)
    bedding.customised = True
    session.flush()
    return True


__all__ = [
    "ERROR_CANNOT_ADD_UP",
    "ERROR_CODE_TAKEN",
    "ERROR_NOTHING_SHARED",
    "ERROR_NO_FLOOR",
    "ERROR_NO_PARTS",
    "ERROR_SHARE",
    "ERROR_SHARE_PAIR",
    "MAX_PACK_L",
    "MAX_SIDE_CM",
    "MAX_TEXT",
    "BeddingForm",
    "Calculation",
    "Layer",
    "Line",
    "MixCard",
    "MixForm",
    "MixSummary",
    "Part",
    "PartLine",
    "Place",
    "SpeciesLayer",
    "Use",
    "bedding_form_of",
    "bedding_of",
    "calculate",
    "card_of",
    "code_taken",
    "components",
    "delete",
    "empty_form",
    "every",
    "form_of",
    "layer_of",
    "listing",
    "parse_bedding_form",
    "parse_form",
    "parts_of",
    "places",
    "save_bedding",
    "starting_shares",
    "write",
]
