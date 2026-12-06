"""What a species eats, and therefore what a feed may say it ate.

A feed used to name its prey in words, and the form that wrote it offered the
same box to a ball python and to a leopard tortoise. This is what stands in
between: every species has a verdict on each group of food, and the feed form
is built from it.

Four decisions shape the module.

*The verdict is on the group, never on an item.* A roach bought from a new
supplier is `insect_hard`, and whatever a leopard gecko makes of those it makes
of this one. A new feeder arrives with an answer instead of a gap.

*A species nobody has written a diet for is not assumed to eat nothing.* It is
offered every group, because the keeper who added it knows what it eats and the
add-on does not.

*A diet that is written is a closed list.* A tortoise's diet names greens,
flowers, hay and the rest of what it eats, and a mouse is not on it, so a mouse
is not offered - whether or not anyone thought to write "rodent: never". The
`never` lines are there to say why a group a keeper might reach for is left
out, not to be the only thing that leaves it out. A keeper whose animal eats
something the list does not name adds it to the diet, and it is offered.

*Only the list refuses; the roles order.* A feed of a group off the list - an
old tab, a forged post - is refused. Staple, occasional and treat decide what
comes first and what one tap records, and nothing else: whether a bearded
dragon gets fruit this week is the keeper's call, not the panel's.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import (
    PLANT_GROUPS,
    DietRole,
    EventType,
    FoodGroup,
    PlantVerdict,
    PreyState,
    RecordSource,
)
from app.events import (
    MAX_INSECT_COUNT,
    MAX_PREY_COUNT,
    MAX_TEXT,
    REASON_COUNT,
    REASON_DIET,
    REASON_FEEDER,
    EventError,
)
from app.i18n import N_, collation_key, gettext, local_text
from app.models import (
    Colony,
    Event,
    FeederItem,
    FeederSpecies,
    Plant,
    Species,
    SpeciesDiet,
    SpeciesPlant,
    StockMovement,
)
from app.seeding import dismiss

ROLES: Final[tuple[DietRole, ...]] = tuple(DietRole)
GROUPS: Final[tuple[FoodGroup, ...]] = tuple(FoodGroup)

MAX_NOTE: Final[int] = 300
ERROR_NOT_A_ROLE: Final[str] = N_("Choose one of the offered verdicts.")
ERROR_NOTE_TOO_LONG: Final[str] = N_("A note is at most 300 characters.")
ERROR_NOTE_WITHOUT_ROLE: Final[str] = N_(
    "A note needs a verdict to belong to. Choose one, or clear the note."
)

# Offered whole, alive or not, which is what the prey state is about.
WHOLE_PREY: Final[frozenset[FoodGroup]] = frozenset(
    {FoodGroup.RODENT, FoodGroup.BIRD, FoodGroup.AQUATIC}
)
# Dusted with a supplement before they go in, which is why a feed of them asks.
INSECTS: Final[frozenset[FoodGroup]] = frozenset({FoodGroup.INSECT_SOFT, FoodGroup.INSECT_HARD})
# Counted one by one. A salad is not counted, and a feed of it says so by
# carrying no count at all rather than "1 x greens".
COUNTED: Final[frozenset[FoodGroup]] = WHOLE_PREY | INSECTS | frozenset({FoodGroup.EGG})


def diet_of(session: Session, species: Species) -> list[SpeciesDiet]:
    """Return a species' verdicts, the base of its diet first."""
    lines = session.scalars(select(SpeciesDiet).where(SpeciesDiet.species_id == species.id))
    return sorted(lines, key=lambda line: (ROLES.index(line.role), GROUPS.index(line.food_group)))


@dataclass(frozen=True)
class Offer:
    """One group the feed form offers, and what the diet says of it."""

    group: FoodGroup
    role: DietRole | None


@dataclass(frozen=True)
class FeederChoice:
    """A feeder species the form may offer, with its sizes."""

    species: FeederSpecies
    items: list[FeederItem]


@dataclass(frozen=True)
class FeedMenu:
    """What the feed form asks one species, worked out once per page."""

    offers: list[Offer]
    default: FoodGroup | None
    feeders: list[FeederChoice] = field(default_factory=list)
    known: bool = False

    @property
    def groups(self) -> set[FoodGroup]:
        """Every group the form offers."""
        return {offer.group for offer in self.offers}

    @property
    def insects(self) -> bool:
        """Whether a feed may be dusted, which only insects are."""
        return bool(self.groups & INSECTS)

    @property
    def plant_offers(self) -> list[Offer]:
        """The groups of a salad: greens, vegetables, fruit, flowers, hay."""
        return [offer for offer in self.offers if offer.group in PLANT_GROUPS]

    @property
    def other_offers(self) -> list[Offer]:
        """Everything that is not a plant: insects, prey, eggs, pellets."""
        return [offer for offer in self.offers if offer.group not in PLANT_GROUPS]

    @property
    def eats_plants(self) -> bool:
        """Whether the feed form has a salad to offer at all."""
        return bool(self.plant_offers)

    @property
    def eats_other(self) -> bool:
        """Whether the feed form has anything but a salad to offer."""
        return bool(self.other_offers)

    @property
    def plant_default(self) -> FoodGroup | None:
        """The group a salad is written as when no plant is ticked."""
        offers = self.plant_offers
        if not offers:
            return None
        return self.default if self.default in PLANT_GROUPS else offers[0].group

    @property
    def other_default(self) -> FoodGroup | None:
        """What the other form starts at: the default, unless that is a plant."""
        offers = self.other_offers
        if not offers:
            return None
        return self.default if self.default not in PLANT_GROUPS else offers[0].group

    @property
    def prey(self) -> bool:
        """Whether a feed may be of whole prey, alive or not."""
        return bool(self.groups & WHOLE_PREY)

    @property
    def counted(self) -> bool:
        """Whether a feed may be counted, which a salad is not."""
        return bool(self.groups & COUNTED)

    @property
    def most(self) -> int:
        """The largest count the form lets through for any group it offers."""
        return MAX_INSECT_COUNT if self.insects else MAX_PREY_COUNT


def _verdicts(session: Session, species: Species) -> dict[FoodGroup, DietRole]:
    return {line.food_group: line.role for line in diet_of(session, species)}


def _in_use(session: Session) -> set[int]:
    """Return the feeder species the keeper keeps or has fed: a colony, a stock
    movement, or a feed that named one of its sizes."""
    used = set(session.scalars(select(Colony.species_id)))
    used |= set(
        session.scalars(
            select(FeederItem.species_id).join(
                StockMovement, StockMovement.feeder_item_id == FeederItem.id
            )
        )
    )
    named = Event.payload["feeder_item_id"].as_integer()
    fed_items = select(named).where(Event.type == EventType.FEED, named.is_not(None))
    used |= set(session.scalars(select(FeederItem.species_id).where(FeederItem.id.in_(fed_items))))
    return used


def _feeders(session: Session, groups: set[FoodGroup], *, everything: bool) -> list[FeederChoice]:
    """Return the feeder species a species may be offered, with their sizes.

    A feeder whose group nobody has written down is offered only to a species
    whose diet nobody has written down either. Offered to a tortoise, it could
    be the mouse the whole of this module exists to keep off the list.

    The catalogue ships some thirty feeders, and a feed form offering every
    cricket and roach there is to a bearded dragon is a form nobody can use.
    So what the keeper keeps or has fed is offered; only while none of the
    fitting feeders is in use are all of them offered, so a first feed can
    still name a size.
    """
    fitting = [
        feeder
        for feeder in session.scalars(select(FeederSpecies))
        if everything or (feeder.food_group is not None and feeder.food_group in groups)
    ]
    used = _in_use(session)
    chosen = [feeder for feeder in fitting if feeder.id in used] or fitting
    found: list[FeederChoice] = []
    for feeder in sorted(
        chosen, key=lambda row: (collation_key(local_text(row.name_i18n)), row.code)
    ):
        items = list(
            session.scalars(
                select(FeederItem)
                .where(FeederItem.species_id == feeder.id)
                .order_by(FeederItem.sort_order, FeederItem.id)
            )
        )
        if items:
            found.append(FeederChoice(species=feeder, items=items))
    return found


def menu_for(session: Session, species: Species) -> FeedMenu:
    """Return what the feed form should offer this species."""
    verdicts = _verdicts(session, species)
    if not verdicts:
        offers = [Offer(group=group, role=None) for group in GROUPS]
        return FeedMenu(
            offers=offers,
            default=None,
            feeders=_feeders(session, set(GROUPS), everything=True),
            known=False,
        )
    offers = [
        Offer(group=group, role=role)
        for group, role in sorted(
            verdicts.items(), key=lambda pair: (ROLES.index(pair[1]), GROUPS.index(pair[0]))
        )
        if role is not DietRole.NEVER
    ]
    staple = next((offer.group for offer in offers if offer.role is DietRole.STAPLE), None)
    return FeedMenu(
        offers=offers,
        default=staple or (offers[0].group if offers else None),
        feeders=_feeders(session, {offer.group for offer in offers}, everything=False),
        known=True,
    )


def _group_of(raw: object) -> FoodGroup | None:
    """Read a group from a form, refusing one the add-on does not know."""
    if raw in (None, ""):
        return None
    try:
        return FoodGroup(str(raw))
    except ValueError as error:
        raise EventError(REASON_DIET) from error


def _item_group(
    session: Session, raw: object, named: FoodGroup | None, *, judged: bool
) -> FoodGroup | None:
    """Return the group of the size a feed names, checked against the group it names.

    A size of a feeder nobody has placed in a group cannot be judged against a
    diet, so a species that has one is not fed it.
    """
    try:
        item = session.get(FeederItem, int(str(raw)))
    except ValueError:
        item = None
    if item is None:
        raise EventError(REASON_FEEDER)
    feeder = session.get(FeederSpecies, item.species_id)
    if feeder is None:
        raise EventError(REASON_FEEDER)
    if feeder.food_group is None:
        if judged:
            raise EventError(REASON_FEEDER)
        return named
    if named is not None and named is not feeder.food_group:
        raise EventError(REASON_FEEDER)
    return feeder.food_group


def _count_for(group: FoodGroup, raw: object) -> int:
    """Return how many were fed, within what a feed of this group can be."""
    limit = MAX_INSECT_COUNT if group in INSECTS else MAX_PREY_COUNT
    if raw in (None, ""):
        return 1
    try:
        number = int(str(raw))
    except ValueError as error:
        raise EventError(REASON_COUNT) from error
    if not 1 <= number <= limit:
        raise EventError(REASON_COUNT)
    return number


def usual_prey_state(session: Session, animal_id: int) -> PreyState | None:
    """Return how the animal's whole prey was offered the last time anyone said.

    A keeper feeds one way - live, prekilled, or frozen and thawed - and keeps
    to it, so the way last recorded is the best guess for the next feed, and a
    guess of the add-on's own would be worse. An animal never recorded with a
    prey state has no usual way, and none is assumed.
    """
    state = Event.payload["prey_state"].as_string()
    last = session.scalar(
        select(state)
        .where(Event.animal_id == animal_id, Event.type == EventType.FEED, state.is_not(None))
        .order_by(Event.ts.desc(), Event.id.desc())
        .limit(1)
    )
    if last is None:
        return None
    try:
        return PreyState(last)
    except ValueError:
        # Written by a version that knew a state this one does not. That is no
        # reason to refuse a feed; it is only no guess.
        return None


# Supplements are dusted onto insects and sprinkled onto a salad; a mouse is
# not dusted, and a feed of one that says so is stripped of it.
DUSTABLE: Final[frozenset[FoodGroup]] = INSECTS | frozenset(PLANT_GROUPS)


def _plant_ids(raw: object) -> list[int]:
    values = raw if isinstance(raw, list) else [raw]
    found: list[int] = []
    for value in values:
        try:
            found.append(int(str(value)))
        except ValueError as error:
            raise EventError(REASON_DIET) from error
    return list(dict.fromkeys(found))


def salad(session: Session, species: Species, raw: object) -> tuple[FoodGroup, list[Plant]]:
    """Return the group a bowl of plants is written as, and the plants, in order.

    Every plant has to be one the species may eat: in a group its menu offers,
    and not rated "never" for it. A species nobody has rated any plant for is
    refused only a poisonous one, as the feed form offers it every other. The
    group is the one most of the bowl is in, the first plant's on a tie, so
    polníček, Chinese cabbage and a dandelion flower are a feed of greens.
    """
    ids = _plant_ids(raw)
    if not ids:
        raise EventError(REASON_DIET)
    by_id = {plant.id: plant for plant in session.scalars(select(Plant).where(Plant.id.in_(ids)))}
    if len(by_id) != len(ids):
        raise EventError(REASON_DIET)
    chosen = [by_id[plant_id] for plant_id in ids]
    verdicts = _verdicts(session, species)
    lines = {
        line.plant_id: line.verdict
        for line in session.scalars(
            select(SpeciesPlant).where(SpeciesPlant.species_id == species.id)
        )
    }
    for plant in chosen:
        if verdicts and verdicts.get(plant.food_group) in (None, DietRole.NEVER):
            raise EventError(REASON_DIET)
        if lines:
            if lines.get(plant.id) in (None, PlantVerdict.NEVER):
                raise EventError(REASON_DIET)
        elif plant.toxic:
            raise EventError(REASON_DIET)
    tally = Counter(plant.food_group for plant in chosen)
    most = max(tally.values())
    group = next(plant.food_group for plant in chosen if tally[plant.food_group] == most)
    return group, chosen


def salad_text(plants: list[Plant], extra: object) -> str:
    """Return a salad as the feed's text says it: the plants, then anything typed."""
    parts = [local_text(plant.name_i18n) for plant in plants]
    typed = str(extra or "").strip()
    if typed:
        parts.append(typed)
    text = ", ".join(parts)
    if len(text) <= MAX_TEXT:
        return text
    return text[: MAX_TEXT - 1].rstrip(", ") + "…"


def prepare_feed(
    session: Session,
    species: Species,
    payload: dict[str, Any],
    *,
    usual: PreyState | None = None,
) -> dict[str, Any]:
    """Return a feed's payload made consistent with what the animal eats.

    Fills what the form left to the diet - the group of a one-tap feed, the
    group of a named size, and for whole prey the way the animal is usually
    offered it - and takes away what a group does not carry, so a salad is not
    stored as "1 x, frozen and thawed". Raises EventError for a feed the diet
    rules out.

    Where the food came from - a colony, a litter - is never taken from the
    form. The stock works that out when it deducts what was fed.
    """
    prepared = {
        key: value
        for key, value in payload.items()
        if key not in {"colony_id", "litter_id"} and value not in (None, "", [])
    }
    verdicts = _verdicts(session, species)

    group = _group_of(prepared.get("food_group"))
    if "plant_ids" in prepared:
        if "feeder_item_id" in prepared:
            raise EventError(REASON_FEEDER)
        bowl_group, bowl = salad(session, species, prepared["plant_ids"])
        if group is None or group in PLANT_GROUPS:
            group = bowl_group
        prepared["plant_ids"] = [plant.id for plant in bowl]
        prepared["prey"] = salad_text(bowl, prepared.get("prey"))
    if "feeder_item_id" in prepared:
        group = _item_group(session, prepared["feeder_item_id"], group, judged=bool(verdicts))
    if group is None and verdicts:
        group = menu_for(session, species).default

    if group is None:
        # Nobody has said what this species eats, and the keeper did not say
        # what it was fed. The feed is stored as given, and the payload model
        # is what checks it.
        return prepared
    if verdicts and verdicts.get(group) in (None, DietRole.NEVER):
        raise EventError(REASON_DIET)

    prepared["food_group"] = group.value
    if group in COUNTED:
        prepared["count"] = _count_for(group, prepared.get("count"))
    else:
        prepared.pop("count", None)
    if group in WHOLE_PREY:
        if "prey_state" not in prepared and usual is not None:
            prepared["prey_state"] = usual.value
    else:
        prepared.pop("prey_state", None)
    if group not in DUSTABLE:
        prepared.pop("dusted", None)
    if group not in PLANT_GROUPS:
        prepared.pop("plant_ids", None)
    return prepared


@dataclass(frozen=True)
class DietLine:
    """One row of the diet form: a verdict on a group, or none, and a note."""

    group: FoodGroup
    role: DietRole | None
    note: str


@dataclass
class DietForm:
    """What the diet form holds, one line per group in the order groups are written."""

    lines: list[DietLine]
    errors: dict[FoodGroup, str] = field(default_factory=dict)

    @property
    def valid(self) -> bool:
        """Whether nothing was refused."""
        return not self.errors


def local_note(note_i18n: dict[str, str] | None, language: str) -> str:
    """Return a note in the language the panel is read in, and only in that one."""
    return (note_i18n or {}).get(language, "")


def form_of(session: Session, species: Species, language: str) -> DietForm:
    """Fill the diet form from what the species has, a line for every group."""
    written = {line.food_group: line for line in diet_of(session, species)}
    lines: list[DietLine] = []
    for group in GROUPS:
        line = written.get(group)
        if line is None:
            lines.append(DietLine(group=group, role=None, note=""))
        else:
            lines.append(
                DietLine(group=group, role=line.role, note=local_note(line.note_i18n, language))
            )
    return DietForm(lines=lines)


def parse_diet_form(data: Mapping[str, Any]) -> DietForm:
    """Read the diet form, one role and one note per group.

    A note with no verdict is refused rather than dropped: it is text the keeper
    typed, and losing it without a word is worse than asking where it belongs.
    """
    form = DietForm(lines=[])
    for group in GROUPS:
        raw = str(data.get(f"role_{group.value}") or "").strip()
        note = str(data.get(f"note_{group.value}") or "").strip()
        role: DietRole | None = None
        if raw:
            try:
                role = DietRole(raw)
            except ValueError:
                form.errors[group] = gettext(ERROR_NOT_A_ROLE)
        if len(note) > MAX_NOTE:
            form.errors[group] = gettext(ERROR_NOTE_TOO_LONG)
        elif note and role is None and group not in form.errors:
            form.errors[group] = gettext(ERROR_NOTE_WITHOUT_ROLE)
        form.lines.append(DietLine(group=group, role=role, note=note))
    return form


def save_diet(session: Session, species: Species, form: DietForm, language: str) -> int:
    """Write the form over the species' diet and return how many lines changed.

    Only a line that changed becomes the keeper's. The species form marks the
    whole species as theirs on any save, because it is one record; a diet is
    twelve separate verdicts, and correcting one is not a judgement on the
    other eleven - which keep receiving corrections from the seed.

    The note is edited in the language the panel is read in, and the other
    language is kept, for the reason the care sheet's is.
    """
    existing = {line.food_group: line for line in diet_of(session, species)}
    changed = 0
    for entry in form.lines:
        line = existing.get(entry.group)
        if entry.role is None:
            if line is None:
                continue
            dismiss(session, line)
            session.delete(line)
            changed += 1
            continue

        notes = dict(line.note_i18n or {}) if line is not None else {}
        if entry.note:
            notes[language] = entry.note
        else:
            notes.pop(language, None)
        if line is None:
            session.add(
                SpeciesDiet(
                    species_id=species.id,
                    food_group=entry.group,
                    role=entry.role,
                    note_i18n=notes or None,
                    source=RecordSource.OWN,
                    customised=False,
                )
            )
            changed += 1
            continue
        if line.role is entry.role and (line.note_i18n or None) == (notes or None):
            continue
        line.role = entry.role
        line.note_i18n = notes or None
        line.customised = True
        changed += 1
    session.flush()
    return changed


@dataclass(frozen=True)
class Named:
    """A feeder size with the species it is a size of, for a timeline line."""

    species: FeederSpecies
    item: FeederItem


def feeders_named(session: Session, events: Iterable[Event]) -> dict[int, Named]:
    """Return the feeder sizes the given feeds name, by id.

    A size taken away since is simply missing, and the line falls back to the
    group the feed carries.
    """
    wanted: set[int] = set()
    for event in events:
        raw = (event.payload or {}).get("feeder_item_id")
        if isinstance(raw, int):
            wanted.add(raw)
    if not wanted:
        return {}
    items = list(session.scalars(select(FeederItem).where(FeederItem.id.in_(wanted))))
    owners = {
        feeder.id: feeder
        for feeder in session.scalars(
            select(FeederSpecies).where(FeederSpecies.id.in_({item.species_id for item in items}))
        )
    }
    return {
        item.id: Named(species=owners[item.species_id], item=item)
        for item in items
        if item.species_id in owners
    }


__all__ = [
    "COUNTED",
    "ERROR_NOTE_TOO_LONG",
    "ERROR_NOTE_WITHOUT_ROLE",
    "ERROR_NOT_A_ROLE",
    "GROUPS",
    "INSECTS",
    "MAX_NOTE",
    "ROLES",
    "WHOLE_PREY",
    "DietForm",
    "DietLine",
    "FeedMenu",
    "FeederChoice",
    "Named",
    "Offer",
    "diet_of",
    "feeders_named",
    "form_of",
    "local_note",
    "menu_for",
    "parse_diet_form",
    "prepare_feed",
    "save_diet",
]
