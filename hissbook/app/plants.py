"""Plants a keeper picks for an animal, and plants to keep out of its pen.

The menu says a Hermann's tortoise lives on weeds and flowers. It does not say
that the buttercup flowering in its pen is one of the weeds to pull up, or that
the hibiscus over the fence is one to pick. This is the catalogue that does.

*A verdict belongs to the pair.* Fruit is a rare treat for a Hermann's tortoise
and not food at all for a sulcata, so a plant is judged species by species, on
the scale the plant databases keepers use: feed freely, in moderation,
sparingly, never. How large a part of the diet the plant's food group is, is
the menu's business, not this.

*Poisonous is a property of the plant.* A foxglove harms whatever eats it; a
head of iceberg lettuce is only a poor food for a tortoise. `toxic` marks the
first kind, and those are the list an outdoor pen is checked against.

*Not known is not suitable.* The feed form suggests only what the species is
rated for. A species nobody has rated any plant for - one the keeper wrote down
themselves - is offered every plant that is not poisonous, as a species with
no menu is offered every food.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.diet import ERROR_NOTE_TOO_LONG, ERROR_NOTE_WITHOUT_ROLE, MAX_NOTE
from app.enums import PLANT_GROUPS, FoodGroup, PlantVerdict, RecordSource
from app.i18n import N_, collation_key, gettext, local_text
from app.models import Plant, Species, SpeciesPlant
from app.seeding import dismiss
from app.species_forms import (
    CODE_PATTERN,
    ERROR_CODE_SHAPE,
    ERROR_NAME_NEEDED,
    ERROR_NOT_A_CHOICE,
    ERROR_REQUIRED,
    MAX_NAME_LENGTH,
    parse_sources,
)

VERDICTS: Final[tuple[PlantVerdict, ...]] = tuple(PlantVerdict)
MAX_LATIN: Final[int] = 96
MAX_PARTS: Final[int] = 200

ERROR_NOT_A_VERDICT: Final[str] = N_("Choose one of the offered verdicts.")
ERROR_PLANT_TAKEN: Final[str] = N_("A plant with this code already exists.")
ERROR_LATIN_TOO_LONG: Final[str] = N_("Use at most {count} characters.")


def by_name(rows: Iterable[Plant]) -> list[Plant]:
    """Return plants in the order the reader's language sorts their names."""
    return sorted(rows, key=lambda row: collation_key(local_text(row.name_i18n)))


def every(session: Session) -> list[Plant]:
    """Return the whole catalogue, by name."""
    return by_name(session.scalars(select(Plant)))


def poisonous(session: Session) -> list[Plant]:
    """Return the plants that harm whatever eats them, by name."""
    return by_name(session.scalars(select(Plant).where(Plant.toxic.is_(True))))


def _lines(session: Session, species_id: int) -> dict[int, SpeciesPlant]:
    return {
        line.plant_id: line
        for line in session.scalars(
            select(SpeciesPlant).where(SpeciesPlant.species_id == species_id)
        )
    }


@dataclass(frozen=True)
class Verdict:
    """What one species makes of one plant."""

    plant: Plant
    verdict: PlantVerdict
    note_i18n: dict[str, str] | None


@dataclass(frozen=True)
class VerdictGroup:
    """The plants a species has one verdict on, for the card."""

    verdict: PlantVerdict
    lines: list[Verdict]


def verdicts(session: Session, species: Species) -> list[Verdict]:
    """Return every plant the species has a verdict on, freest first."""
    lines = _lines(session, species.id)
    found = [
        Verdict(plant, lines[plant.id].verdict, lines[plant.id].note_i18n)
        for plant in every(session)
        if plant.id in lines
    ]
    return sorted(found, key=lambda line: VERDICTS.index(line.verdict))


def grouped(session: Session, species: Species) -> list[VerdictGroup]:
    """Return the species' verdicts in one group per verdict, the empty ones left out."""
    found = verdicts(session, species)
    return [
        VerdictGroup(verdict, [line for line in found if line.verdict is verdict])
        for verdict in VERDICTS
        if any(line.verdict is verdict for line in found)
    ]


def eats_plants(groups: Iterable[FoodGroup]) -> bool:
    """Whether a menu offering these groups has any room for a plant."""
    return any(group in PLANT_GROUPS for group in groups)


def for_feeding(
    session: Session, species: Species, groups: Iterable[FoodGroup] | None
) -> list[Plant]:
    """Return the plants the feed form suggests for one species, by name.

    Only plants in a group the menu offers are suggested, and of those every
    one the species is rated for short of never, and every one nobody has rated
    for it that is not poisonous. A catalogue that has not got round to rating
    lamb's lettuce for a leopard tortoise must not hide it from the keeper who
    feeds it every day. `groups` is None
    for a species without a menu, which is offered every group.
    """
    offered = set(PLANT_GROUPS if groups is None else groups) & set(PLANT_GROUPS)
    if not offered:
        return []
    lines = _lines(session, species.id)
    found: list[Plant] = []
    for plant in every(session):
        if plant.food_group not in offered:
            continue
        line = lines.get(plant.id)
        if line is not None:
            if line.verdict is PlantVerdict.NEVER:
                continue
        elif plant.toxic:
            continue
        found.append(plant)
    return found


@dataclass(frozen=True)
class Rated:
    """A species' verdict on the plant a card is about."""

    species: Species
    verdict: PlantVerdict
    note_i18n: dict[str, str] | None


def recent_first(plants: list[Plant], recent_ids: Iterable[int]) -> list[Plant]:
    """Put the plants of the last bowls first, in the order they were last given.

    A keeper mixes from the same few plants week after week; forty names in
    alphabetical order would put polníček at the bottom of the screen every time.
    """
    order = {plant_id: rank for rank, plant_id in enumerate(dict.fromkeys(recent_ids))}
    return sorted(plants, key=lambda plant: (order.get(plant.id, len(order)),))


def rated_for(session: Session, plant: Plant) -> list[Rated]:
    """Return every species with a verdict on one plant, by name."""
    rows = session.execute(
        select(SpeciesPlant, Species)
        .join(Species, Species.id == SpeciesPlant.species_id)
        .where(SpeciesPlant.plant_id == plant.id)
    ).all()
    found = [Rated(species, line.verdict, line.note_i18n) for line, species in rows]
    return sorted(found, key=lambda entry: collation_key(local_text(entry.species.name_i18n)))


@dataclass(frozen=True)
class Entry:
    """One plant in the catalogue listing, with how many species rate it."""

    plant: Plant
    rated: int


@dataclass(frozen=True)
class Shelf:
    """The plants of one food group that can be fed to something."""

    group: FoodGroup
    entries: list[Entry]


def _counts(session: Session) -> dict[int, int]:
    rows = session.execute(
        select(SpeciesPlant.plant_id, func.count()).group_by(SpeciesPlant.plant_id)
    ).all()
    return {row[0]: row[1] for row in rows}


def shelves(session: Session) -> list[Shelf]:
    """Return the plants that are not poisonous, one shelf per food group."""
    counts = _counts(session)
    plants = [plant for plant in every(session) if not plant.toxic]
    return [
        Shelf(
            group,
            [
                Entry(plant, counts.get(plant.id, 0))
                for plant in plants
                if plant.food_group is group
            ],
        )
        for group in PLANT_GROUPS
        if any(plant.food_group is group for plant in plants)
    ]


def poisonous_entries(session: Session) -> list[Entry]:
    """Return the poisonous plants with how many species rate them."""
    counts = _counts(session)
    return [Entry(plant, counts.get(plant.id, 0)) for plant in poisonous(session)]


def delete(session: Session, plant: Plant) -> None:
    """Take a plant away, and every species' verdict on it.

    Nothing else points at a plant: a feed names what was fed in its own words.
    A shipped plant is remembered as taken away, or the next start would put it
    back.
    """
    for line in session.scalars(select(SpeciesPlant).where(SpeciesPlant.plant_id == plant.id)):
        session.delete(line)
    dismiss(session, plant)
    session.flush()
    session.delete(plant)
    session.flush()


def _verdict_of(raw: str) -> PlantVerdict | None:
    return next((verdict for verdict in VERDICTS if verdict.value == raw), None)


def _group_of(raw: str) -> FoodGroup | None:
    return next((group for group in PLANT_GROUPS if group.value == raw), None)


@dataclass
class PlantForm:
    """What the plant form holds. The parts and the note are in the panel's language."""

    code: str = ""
    latin: str = ""
    name_cs: str = ""
    name_en: str = ""
    food_group: FoodGroup | None = None
    toxic: bool = False
    parts: str = ""
    note: str = ""
    sources: list[dict[str, str]] = field(default_factory=list)
    sources_text: str = ""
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


def form_of_plant(plant: Plant, language: str) -> PlantForm:
    """Fill the plant form from one already written down."""
    names = plant.name_i18n or {}
    lines = [
        f"{entry.get('title', '')} | {entry['url']}" if entry.get("url") else entry.get("title", "")
        for entry in (plant.sources or [])
    ]
    return PlantForm(
        code=plant.code,
        latin=plant.latin or "",
        name_cs=names.get("cs", ""),
        name_en=names.get("en", ""),
        food_group=plant.food_group,
        toxic=plant.toxic,
        parts=(plant.parts_i18n or {}).get(language, ""),
        note=(plant.note_i18n or {}).get(language, ""),
        sources=list(plant.sources or []),
        sources_text="\n".join(lines),
    )


def parse_plant_form(data: Mapping[str, Any]) -> PlantForm:
    """Read the plant form."""
    form = PlantForm()
    errors = form.errors
    form.code = str(data.get("code") or "").strip()
    # The fields carry the same limits, so only a hand-made post is cut short.
    form.name_cs = str(data.get("name_cs") or "").strip()[:MAX_NAME_LENGTH]
    form.name_en = str(data.get("name_en") or "").strip()[:MAX_NAME_LENGTH]
    form.latin = str(data.get("latin") or "").strip()
    form.parts = str(data.get("parts") or "").strip()[:MAX_PARTS]
    form.note = str(data.get("note") or "").strip()
    form.toxic = str(data.get("toxic") or "") in {"1", "on", "true"}
    form.sources_text = str(data.get("sources_text") or "").strip()
    form.sources = parse_sources(form.sources_text, errors)

    if not form.code:
        errors["code"] = gettext(ERROR_REQUIRED)
    elif not CODE_PATTERN.match(form.code):
        errors["code"] = gettext(ERROR_CODE_SHAPE)
    if not form.name_cs and not form.name_en:
        errors["name_cs"] = gettext(ERROR_NAME_NEEDED)
    if len(form.latin) > MAX_LATIN:
        errors["latin"] = gettext(ERROR_LATIN_TOO_LONG).format(count=MAX_LATIN)
    raw = str(data.get("food_group") or "").strip()
    form.food_group = _group_of(raw)
    if form.food_group is None:
        errors["food_group"] = gettext(ERROR_NOT_A_CHOICE)
    if len(form.note) > MAX_NOTE:
        errors["note"] = gettext(ERROR_NOTE_TOO_LONG)
    return form


def _in_language(current: dict[str, str] | None, language: str, text: str) -> dict[str, str] | None:
    """Put one language's text in a translated field, keeping the others."""
    values = dict(current or {})
    if text:
        values[language] = text
    else:
        values.pop(language, None)
    return values or None


def write_plant(plant: Plant, form: PlantForm, language: str) -> None:
    """Put the form on a plant, keeping the parts and the note in the other language."""
    plant.code = form.code
    plant.latin = form.latin or None
    plant.name_i18n = form.name_i18n
    if form.food_group is not None:
        plant.food_group = form.food_group
    plant.toxic = form.toxic
    plant.parts_i18n = _in_language(plant.parts_i18n, language, form.parts)
    plant.note_i18n = _in_language(plant.note_i18n, language, form.note)
    plant.sources = form.sources or None
    plant.customised = True


@dataclass(frozen=True)
class VerdictLine:
    """One row of the verdicts form: what a species makes of one plant."""

    plant: Plant
    verdict: PlantVerdict | None
    note: str


@dataclass
class VerdictsForm:
    """What the verdicts form of one species holds, one line per plant."""

    lines: list[VerdictLine]
    errors: dict[int, str] = field(default_factory=dict)

    @property
    def valid(self) -> bool:
        """Whether nothing was refused."""
        return not self.errors


def verdicts_form_of(session: Session, species: Species, language: str) -> VerdictsForm:
    """Fill the verdicts form with what the species has, a line per plant."""
    lines = _lines(session, species.id)
    found: list[VerdictLine] = []
    for plant in every(session):
        line = lines.get(plant.id)
        found.append(
            VerdictLine(
                plant=plant,
                verdict=line.verdict if line is not None else None,
                note=(line.note_i18n or {}).get(language, "") if line is not None else "",
            )
        )
    return VerdictsForm(lines=found)


def parse_verdicts_form(data: Mapping[str, Any], plants: list[Plant]) -> VerdictsForm:
    """Read the verdicts form, one verdict and one note per plant.

    An empty verdict means the species has none on that plant.
    """
    form = VerdictsForm(lines=[])
    for plant in plants:
        raw = str(data.get(f"verdict_{plant.id}") or "").strip()
        note = str(data.get(f"note_{plant.id}") or "").strip()
        verdict: PlantVerdict | None = None
        if raw:
            verdict = _verdict_of(raw)
            if verdict is None:
                form.errors[plant.id] = gettext(ERROR_NOT_A_VERDICT)
        if len(note) > MAX_NOTE:
            form.errors[plant.id] = gettext(ERROR_NOTE_TOO_LONG)
        elif note and not raw and plant.id not in form.errors:
            form.errors[plant.id] = gettext(ERROR_NOTE_WITHOUT_ROLE)
        form.lines.append(VerdictLine(plant=plant, verdict=verdict, note=note))
    return form


def save_verdicts(session: Session, species: Species, form: VerdictsForm, language: str) -> int:
    """Write the form over the species' verdicts and return how many lines changed.

    As with the diet and the substrates, only a line that changed becomes the
    keeper's, a shipped line taken away is remembered as taken away, and the
    note is edited in the panel's language only.
    """
    existing = _lines(session, species.id)
    changed = 0
    for entry in form.lines:
        line = existing.get(entry.plant.id)
        if entry.verdict is None:
            if line is None:
                continue
            dismiss(session, line)
            session.delete(line)
            changed += 1
            continue

        notes = _in_language(line.note_i18n if line is not None else None, language, entry.note)
        if line is None:
            session.add(
                SpeciesPlant(
                    species_id=species.id,
                    plant_id=entry.plant.id,
                    verdict=entry.verdict,
                    note_i18n=notes,
                    source=RecordSource.OWN,
                    customised=False,
                )
            )
            changed += 1
            continue
        if line.verdict is entry.verdict and (line.note_i18n or None) == notes:
            continue
        line.verdict = entry.verdict
        line.note_i18n = notes
        line.customised = True
        changed += 1
    session.flush()
    return changed


__all__ = [
    "ERROR_NOT_A_VERDICT",
    "ERROR_PLANT_TAKEN",
    "MAX_LATIN",
    "MAX_PARTS",
    "VERDICTS",
    "Entry",
    "PlantForm",
    "Rated",
    "Shelf",
    "Verdict",
    "VerdictGroup",
    "VerdictLine",
    "VerdictsForm",
    "by_name",
    "delete",
    "eats_plants",
    "every",
    "for_feeding",
    "form_of_plant",
    "grouped",
    "parse_plant_form",
    "parse_verdicts_form",
    "poisonous",
    "poisonous_entries",
    "rated_for",
    "save_verdicts",
    "shelves",
    "verdicts",
    "verdicts_form_of",
    "write_plant",
]
