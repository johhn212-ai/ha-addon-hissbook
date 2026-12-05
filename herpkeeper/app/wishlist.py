"""Plans that are not animals yet: to buy, to keep back, to pair, passed over, to get.

A plan is kept apart from the animals on purpose. A female hoped for in two
seasons is not in the collection, and counting her would put her in the
statistics, the capacity of the rooms and the entities Home Assistant sees.
What a plan does feed is the season's capacity check - how many adult places
there are against the breeders and the purchases and holdbacks planned for it -
and a genetics check against the animal it is meant to be paired with, using
the same reports the calculator uses.

When a plan comes true, an animal is made from it - species, sex, genes,
origin, and for a holdback the parents from its pairing - and the plan points
at the animal it became.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Final

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session
from starlette.datastructures import FormData

from app import animals as animal_service
from app.digits import is_whole
from app.enums import (
    AnimalStatus,
    EnclosureKind,
    GenotypeIssue,
    Origin,
    Sex,
    WishKind,
    WishPriority,
    WishStatus,
    Zygosity,
)
from app.forms import AnimalForm, GeneEntry, parse_genes, validate_genes
from app.genetics import TooManyOutcomesError, cross_animals
from app.genotype_issues import IssueShare, clutch_issues, issues_for, load_issues
from app.i18n import N_, gettext
from app.models import (
    Animal,
    Enclosure,
    Gene,
    GeneAlias,
    Pairing,
    Species,
    WishlistGene,
    WishlistItem,
    WishlistPairing,
)
from app.morphs import CarriedGene
from app.settings import get_settings
from app.species import sorted_by_name

SEASON: Final[re.Pattern[str]] = re.compile(r"^\d{4}/\d{2}$")
MAX_TITLE: Final[int] = 200
MAX_LINE: Final[int] = 200
MAX_LINES: Final[int] = 20
# Prices may be in the keeper's own currency (the add-on option) or in one of
# these, the ones animals are bought in abroad. Amounts in another currency are
# shown and summed apart, never converted: a rate typed once is wrong a month later.
FOREIGN_CURRENCIES: Final[tuple[str, ...]] = ("EUR", "USD", "GBP", "CZK", "PLN")


def home_currency() -> str:
    """The keeper's own currency: what budgets, expenses and paid prices are in."""
    return get_settings().currency


def currencies() -> tuple[str, ...]:
    """The currencies a price can be written in, the keeper's own first."""
    home = home_currency()
    return (home, *(code for code in FOREIGN_CURRENCIES if code != home))


def in_home(currency: str | None) -> bool:
    """Whether an amount is in the keeper's own currency; none written means it is."""
    return currency in (None, "", home_currency())


# Plans that take a place in the season they are planned for.
TAKES_A_PLACE: Final[frozenset[WishKind]] = frozenset({WishKind.PURCHASE, WishKind.HOLDBACK})
OPEN: Final[frozenset[WishStatus]] = frozenset({WishStatus.IDEA, WishStatus.PLANNED})
# Animals that hold an adult place now.
ADULTS: Final[frozenset[AnimalStatus]] = frozenset({AnimalStatus.BREEDING, AnimalStatus.HOLDBACK})
ADULT_PLACES: Final[frozenset[EnclosureKind]] = frozenset(
    {EnclosureKind.TERRARIUM, EnclosureKind.RACK_BOX}
)
# What the genetics check reports: the issues that are about the animal's body.
SERIOUS: Final[frozenset[GenotypeIssue]] = frozenset(
    {GenotypeIssue.LETHAL, GenotypeIssue.DEFECT, GenotypeIssue.WOBBLE}
)

ERROR_TITLE: Final[str] = N_("Give the plan a title, up to 200 characters.")
ERROR_SEASON: Final[str] = N_("A season is written like 2027/28.")
ERROR_MONEY: Final[str] = N_("Write an amount, like 15000 or 650.50.")
ERROR_CURRENCY: Final[str] = N_("Pick a currency from the list.")
ERROR_ANIMAL: Final[str] = N_("Pick an animal from the list.")
ERROR_SPECIES: Final[str] = N_("Pick a species for the genes.")
ERROR_DAY: Final[str] = N_("Pick a day from the calendar.")


@dataclass
class WishForm:
    """A plan as typed, with what is wrong with it."""

    kind: WishKind = WishKind.PURCHASE
    status: WishStatus = WishStatus.IDEA
    species_id: int | None = None
    sex: Sex | None = None
    season_target: str | None = None
    title: str = ""
    morph_options: list[str] = field(default_factory=list)
    requirements: list[str] = field(default_factory=list)
    budget_czk: Decimal | None = None
    price: Decimal | None = None
    currency: str | None = None
    pair_with_id: int | None = None
    pairing_ids: list[int] = field(default_factory=list)
    purpose: str | None = None
    reason: str | None = None
    notes: str | None = None
    priority: WishPriority | None = None
    decide_by: date | None = None
    genes: list[GeneEntry] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)

    @property
    def valid(self) -> bool:
        """Whether it can be stored."""
        return not self.errors


def _lines(raw: object) -> list[str]:
    return [line.strip()[:MAX_LINE] for line in str(raw or "").splitlines() if line.strip()][
        :MAX_LINES
    ]


def _text(raw: object) -> str | None:
    return str(raw or "").strip() or None


def _money(raw: object, key: str, errors: dict[str, str]) -> Decimal | None:
    text = str(raw or "").strip().replace(" ", "").replace(",", ".")
    if not text:
        return None
    try:
        value = Decimal(text)
    except InvalidOperation:
        errors[key] = gettext(ERROR_MONEY)
        return None
    if value < 0 or value > Decimal("100000000"):
        errors[key] = gettext(ERROR_MONEY)
        return None
    return value.quantize(Decimal("0.01"))


def parse_form(data: FormData) -> WishForm:
    """Read a plan from a submitted form."""
    errors: dict[str, str] = {}
    form = WishForm(errors=errors)
    try:
        form.kind = WishKind(str(data.get("kind") or ""))
    except ValueError:
        form.kind = WishKind.PURCHASE
    try:
        form.status = WishStatus(str(data.get("status") or ""))
    except ValueError:
        form.status = WishStatus.IDEA
    raw_species = data.get("species_id")
    form.species_id = int(str(raw_species)) if is_whole(raw_species) else None
    try:
        form.sex = Sex(str(data.get("sex"))) if data.get("sex") else None
    except ValueError:
        form.sex = None
    season = _text(data.get("season_target"))
    if season is not None and not SEASON.match(season):
        errors["season_target"] = gettext(ERROR_SEASON)
    form.season_target = season
    form.title = str(data.get("title") or "").strip()
    if not form.title or len(form.title) > MAX_TITLE:
        errors["title"] = gettext(ERROR_TITLE)
    form.morph_options = _lines(data.get("morph_options"))
    form.requirements = _lines(data.get("requirements"))
    form.budget_czk = _money(data.get("budget_czk"), "budget_czk", errors)
    form.price = _money(data.get("price"), "price", errors)
    currency = _text(data.get("currency"))
    if currency is not None and currency not in currencies():
        errors["currency"] = gettext(ERROR_CURRENCY)
    form.currency = currency if form.price is not None else None
    raw_pair = data.get("pair_with_id")
    form.pair_with_id = int(str(raw_pair)) if is_whole(raw_pair) else None
    form.pairing_ids = sorted(
        {int(str(raw)) for raw in data.getlist("pairing_id") if is_whole(raw)}
    )
    form.purpose = _text(data.get("purpose"))
    form.reason = _text(data.get("reason"))
    form.notes = _text(data.get("notes"))
    raw_priority = str(data.get("priority") or "")
    priorities = {item.value for item in WishPriority}
    form.priority = WishPriority(raw_priority) if raw_priority in priorities else None
    form.decide_by = _day(data.get("decide_by"), "decide_by", errors)
    form.genes = parse_genes(data, errors)
    return form


def _day(raw: object, key: str, errors: dict[str, str]) -> date | None:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        day = date.fromisoformat(text)
    except ValueError:
        errors[key] = gettext(ERROR_DAY)
        return None
    if not date(2000, 1, 1) <= day <= date(2100, 12, 31):
        errors[key] = gettext(ERROR_DAY)
        return None
    return day


def validate(session: Session, form: WishForm) -> None:
    """Check what the form names against the records, the genes as an animal's are."""
    if form.pair_with_id is not None:
        animal = session.get(Animal, form.pair_with_id)
        if animal is None or animal.deleted_at is not None:
            form.errors["pair_with_id"] = gettext(ERROR_ANIMAL)
    known = set(session.scalars(select(Pairing.id).where(Pairing.id.in_(form.pairing_ids))))
    form.pairing_ids = [pairing for pairing in form.pairing_ids if pairing in known]
    if form.genes and form.species_id is None:
        form.errors["species_id"] = gettext(ERROR_SPECIES)
        return
    if form.species_id is None:
        return
    genes = {
        gene.id: gene
        for gene in session.scalars(select(Gene).where(Gene.species_id == form.species_id))
    }
    check = AnimalForm(species_id=form.species_id, genes=form.genes, errors=form.errors)
    validate_genes(check, genes)


def form_of(session: Session, item: WishlistItem) -> WishForm:
    """Return the form filled from a stored plan."""
    return WishForm(
        kind=item.kind,
        status=item.status,
        species_id=item.species_id,
        sex=item.sex,
        season_target=item.season_target,
        title=item.title,
        morph_options=list(item.morph_options or []),
        requirements=list(item.requirements or []),
        budget_czk=item.budget_czk,
        price=item.price,
        currency=item.currency,
        pair_with_id=item.pair_with_id,
        pairing_ids=pairings_of(session, item.id),
        purpose=item.purpose,
        reason=item.reason,
        notes=item.notes,
        priority=item.priority,
        decide_by=item.decide_by,
        genes=[
            GeneEntry(gene_id=row.gene_id, zygosity=row.zygosity, probability=row.probability)
            for row in genes_of(session, item.id)
        ],
    )


def save(session: Session, form: WishForm, item: WishlistItem | None = None) -> WishlistItem:
    """Store a valid plan, new or changed. Nothing is committed here."""
    plan = item or WishlistItem(kind=form.kind, title=form.title)
    for name in (
        "kind",
        "status",
        "species_id",
        "sex",
        "season_target",
        "title",
        "morph_options",
        "requirements",
        "budget_czk",
        "price",
        "currency",
        "pair_with_id",
        "purpose",
        "reason",
        "notes",
        "priority",
        "decide_by",
    ):
        setattr(plan, name, getattr(form, name))
    if item is None:
        session.add(plan)
    session.flush()
    session.execute(delete(WishlistGene).where(WishlistGene.item_id == plan.id))
    session.execute(delete(WishlistPairing).where(WishlistPairing.item_id == plan.id))
    for entry in form.genes:
        session.add(
            WishlistGene(
                item_id=plan.id,
                gene_id=entry.gene_id,
                zygosity=entry.zygosity,
                probability=entry.probability,
            )
        )
    for pairing_id in form.pairing_ids:
        session.add(WishlistPairing(item_id=plan.id, pairing_id=pairing_id))
    session.flush()
    return plan


def remove(session: Session, item: WishlistItem) -> None:
    """Forget a plan with its genes and pairings."""
    session.execute(delete(WishlistGene).where(WishlistGene.item_id == item.id))
    session.execute(delete(WishlistPairing).where(WishlistPairing.item_id == item.id))
    session.flush()
    session.delete(item)
    session.flush()


def genes_of(session: Session, item_id: int) -> list[WishlistGene]:
    """Return the genes of one plan."""
    return list(
        session.scalars(
            select(WishlistGene).where(WishlistGene.item_id == item_id).order_by(WishlistGene.id)
        )
    )


def pairings_of(session: Session, item_id: int) -> list[int]:
    """Return the ids of the pairings a plan may come from."""
    return list(
        session.scalars(
            select(WishlistPairing.pairing_id)
            .where(WishlistPairing.item_id == item_id)
            .order_by(WishlistPairing.pairing_id)
        )
    )


def carried_of(session: Session, item_id: int) -> list[CarriedGene]:
    """Return a plan's genes as the calculator reads an animal's."""
    found: list[CarriedGene] = []
    for row in genes_of(session, item_id):
        gene = session.get(Gene, row.gene_id)
        if gene is not None:
            found.append(CarriedGene(gene=gene, zygosity=row.zygosity, probability=row.probability))
    return found


@dataclass(frozen=True)
class Filters:
    """What the list is narrowed to."""

    kind: WishKind | None = None
    status: WishStatus | None = None
    season: str | None = None


def filters_of(params: Any) -> Filters:  # noqa: ANN401
    """Read the list's filters from the query, ignoring what is not one."""
    kind = params.get("kind")
    status = params.get("status")
    season = params.get("season")
    return Filters(
        kind=WishKind(kind) if kind in {item.value for item in WishKind} else None,
        status=WishStatus(status) if status in {item.value for item in WishStatus} else None,
        season=season if season and SEASON.match(season) else None,
    )


def listed(session: Session, filters: Filters) -> list[WishlistItem]:
    """Return the plans, the open ones first, then by season and title."""
    statement = select(WishlistItem)
    if filters.kind is not None:
        statement = statement.where(WishlistItem.kind == filters.kind)
    if filters.status is not None:
        statement = statement.where(WishlistItem.status == filters.status)
    if filters.season is not None:
        statement = statement.where(WishlistItem.season_target == filters.season)
    plans = list(session.scalars(statement))
    order = {WishStatus.PLANNED: 0, WishStatus.IDEA: 1, WishStatus.DONE: 2, WishStatus.DROPPED: 3}
    plans.sort(key=lambda plan: (order[plan.status], plan.season_target or "9999", plan.title))
    return plans


def seasons(session: Session) -> list[str]:
    """Return every season a plan names, oldest first."""
    return sorted(
        {
            season
            for season in session.scalars(select(WishlistItem.season_target))
            if season is not None
        }
    )


def holdbacks_for(session: Session, pairing_id: int) -> list[WishlistItem]:
    """Return the holdbacks planned from one pairing."""
    return list(
        session.scalars(
            select(WishlistItem)
            .join(WishlistPairing, WishlistPairing.item_id == WishlistItem.id)
            .where(
                WishlistPairing.pairing_id == pairing_id,
                WishlistItem.kind == WishKind.HOLDBACK,
            )
            .order_by(WishlistItem.title)
        )
    )


@dataclass(frozen=True)
class SpeciesCapacity:
    """One species' places against its adults kept and the plans that need one."""

    species_id: int
    places: int
    adults: int
    planned: int

    @property
    def needed(self) -> int:
        """Places the species asks for in the season."""
        return self.adults + self.planned

    @property
    def over(self) -> bool:
        """Whether the species wants more places than it has."""
        return self.needed > self.places


@dataclass(frozen=True)
class Capacity:
    """Adult places against the adults kept and the plans that will need one.

    Once any place says which species it is meant for, the season is counted
    per species in `by_species`, and the totals only sum those rows: a place
    with no species and a plan with no species are counted apart, as
    `loose_places` and `loose_plans`, so neither fills a gap it cannot fill.
    """

    season: str
    places: int
    adults: int
    planned: int
    # Whether the places counted are those marked for adults, or every place.
    marked: bool = False
    by_species: tuple[SpeciesCapacity, ...] = ()
    loose_places: int = 0
    loose_plans: int = 0

    @property
    def per_species(self) -> bool:
        """Whether the season is counted species by species."""
        return bool(self.by_species)

    @property
    def needed(self) -> int:
        """Places the season asks for."""
        return self.adults + self.planned

    @property
    def over(self) -> bool:
        """Whether the season wants more places than there are, for any species."""
        if self.per_species:
            return any(row.over for row in self.by_species)
        return self.needed > self.places


def _count(session: Session, statement: Any) -> int:  # noqa: ANN401
    return int(session.scalar(statement) or 0)


def _per_species(session: Session, season: str) -> dict[int, list[int]]:
    """Return places, adults and plans of the season, keyed by species."""
    rows: dict[int, list[int]] = {}
    queries = (
        select(Enclosure.intended_species_id, func.count(Enclosure.id))
        .where(
            Enclosure.intended_species_id.is_not(None),
            # A place for the young never takes an adult, whatever its species.
            func.coalesce(Enclosure.intended_for, "") != "young",
        )
        .group_by(Enclosure.intended_species_id),
        select(Animal.species_id, func.count(Animal.id))
        .where(Animal.deleted_at.is_(None), Animal.status.in_(ADULTS))
        .group_by(Animal.species_id),
        select(WishlistItem.species_id, func.count(WishlistItem.id))
        .where(
            WishlistItem.species_id.is_not(None),
            WishlistItem.season_target == season,
            WishlistItem.kind.in_(TAKES_A_PLACE),
            WishlistItem.status.in_(OPEN),
        )
        .group_by(WishlistItem.species_id),
    )
    for column, query in enumerate(queries):
        for species_id, count in session.execute(query):
            rows.setdefault(int(species_id), [0, 0, 0])[column] = int(count)
    return rows


def capacity(session: Session, season: str) -> Capacity:
    """Return the season's capacity: terrariums and rack boxes against breeders and plans."""
    plans = (
        WishlistItem.season_target == season,
        WishlistItem.kind.in_(TAKES_A_PLACE),
        WishlistItem.status.in_(OPEN),
    )
    by_species_marked = _count(
        session,
        select(func.count(Enclosure.id)).where(Enclosure.intended_species_id.is_not(None)),
    )
    if by_species_marked:
        found = _per_species(session, season)
        order = {
            row.id: index
            for index, row in enumerate(sorted_by_name(list(session.scalars(select(Species)))))
        }
        rows = tuple(
            sorted(
                (
                    SpeciesCapacity(species_id=key, places=p, adults=a, planned=w)
                    for key, (p, a, w) in found.items()
                ),
                key=lambda row: order.get(row.species_id, len(order)),
            )
        )
        return Capacity(
            season=season,
            places=sum(row.places for row in rows),
            adults=sum(row.adults for row in rows),
            planned=sum(row.planned for row in rows),
            marked=True,
            by_species=rows,
            loose_places=_count(
                session,
                select(func.count(Enclosure.id)).where(
                    Enclosure.intended_species_id.is_(None), Enclosure.intended_for == "adult"
                ),
            ),
            loose_plans=_count(
                session,
                select(func.count(WishlistItem.id)).where(
                    WishlistItem.species_id.is_(None), *plans
                ),
            ),
        )

    marked = _count(
        session, select(func.count(Enclosure.id)).where(Enclosure.intended_for == "adult")
    )
    # Until a keeper says which places are for adults, every terrarium and box
    # counts, and the screen says the figure is only that.
    places = marked or _count(
        session,
        select(func.count(Enclosure.id)).where(
            Enclosure.kind.in_(ADULT_PLACES), Enclosure.intended_for.is_(None)
        ),
    )
    adults = _count(
        session,
        select(func.count(Animal.id)).where(Animal.deleted_at.is_(None), Animal.status.in_(ADULTS)),
    )
    planned = _count(session, select(func.count(WishlistItem.id)).where(*plans))
    return Capacity(
        season=season, places=places, adults=adults, planned=planned, marked=bool(marked)
    )


def genetics_check(session: Session, item: WishlistItem) -> list[IssueShare]:
    """Return what is reported about the clutch of the plan and the animal it is meant for.

    Only the serious issues - lethal, a defect, a wobble - with the share of the
    clutch they concern. Nothing without an animal to pair with or without genes.
    """
    if item.pair_with_id is None:
        return []
    partner = session.get(Animal, item.pair_with_id)
    if partner is None:
        return []
    planned = carried_of(session, item.id)
    theirs = animal_service.carried_genes(session, [partner.id])[partner.id]
    if not planned or not theirs:
        return []
    if partner.sex is Sex.FEMALE:
        mother, father = theirs, planned
    else:
        mother, father = planned, theirs
    rules = load_issues(session)
    try:
        outcomes = cross_animals(session, mother, father)
    except TooManyOutcomesError:
        return []
    shares = clutch_issues(
        (outcome.probability, issues_for(outcome.carried, rules)) for outcome in outcomes
    )
    return [share for share in shares if share.issue.kind in SERIOUS]


def fulfil(session: Session, item: WishlistItem) -> Animal:
    """Make the animal a plan came true as, and mark the plan done.

    A purchase is bought in; a holdback is bred here, with the parents of the
    first pairing it was planned from. The keeper finishes the rest - name,
    hatch date, weight - on the animal's own form.
    """
    if item.species_id is None:
        raise ValueError(ERROR_SPECIES)
    sire_id = dam_id = None
    if item.kind is WishKind.HOLDBACK:
        first = next(iter(pairings_of(session, item.id)), None)
        pairing = session.get(Pairing, first) if first is not None else None
        if pairing is not None:
            sire_id, dam_id = pairing.male_id, pairing.female_id
    genes = [
        GeneEntry(gene_id=row.gene_id, zygosity=row.zygosity, probability=row.probability)
        for row in genes_of(session, item.id)
    ]
    form = AnimalForm(
        species_id=item.species_id,
        sex=item.sex or Sex.UNKNOWN,
        origin=Origin.BOUGHT if item.kind is WishKind.PURCHASE else Origin.OWN,
        purchase_price=item.price if in_home(item.currency) else None,
        status=AnimalStatus.HOLDBACK if item.kind is WishKind.HOLDBACK else AnimalStatus.BREEDING,
        sire_id=sire_id,
        dam_id=dam_id,
        notes=gettext("From the plan: %(title)s") % {"title": item.title},
        genes=genes,
    )
    animal = animal_service.create_animal(session, form)
    item.status = WishStatus.DONE
    item.result_animal_id = animal.id
    session.flush()
    return animal


# Importing plans from a file: the keeper's handoff, with animals named by their
# code, pairings by the two codes and the season, and genes by any name.


class PlanFileError(ValueError):
    """A plan file that cannot be read, naming the entry."""


def _gene(session: Session, species_id: int, name: str) -> Gene:
    wanted = name.strip().casefold()
    for gene in session.scalars(select(Gene).where(Gene.species_id == species_id)):
        if gene.name.casefold() == wanted or (gene.abbrev or "").casefold() == wanted:
            return gene
    for alias in session.scalars(select(GeneAlias)):
        gene = session.get(Gene, alias.gene_id)
        if gene is not None and gene.species_id == species_id and alias.name.casefold() == wanted:
            return gene
    message = f"unknown gene {name!r}"
    raise PlanFileError(message)


def _animal_by_uid(session: Session, uid: str) -> Animal:
    animal = session.scalar(select(Animal).where(Animal.uid == uid.strip().upper()))
    if animal is None:
        message = f"unknown animal {uid!r}"
        raise PlanFileError(message)
    return animal


def import_plans(session: Session, data: Any) -> int:  # noqa: ANN401
    """Add the plans of a handoff file; nothing is replaced. Return how many were added.

    The file is `{"plans": [...]}`, each plan with the fields of the form;
    `species` is a species code, `pair_with` an animal code, `pairings` a list
    of `[male code, female code, season]`, `genes` a list of
    `{"gene": name, "zygosity": ..., "probability": ...}`.
    """
    if not isinstance(data, dict) or not isinstance(data.get("plans"), list):
        message = "the file has no list of plans"
        raise PlanFileError(message)
    added = 0
    for index, raw in enumerate(data["plans"], start=1):
        if not isinstance(raw, dict):
            message = f"plan {index} is not an object"
            raise PlanFileError(message)
        try:
            form = _import_form(session, raw)
        except (PlanFileError, ValueError) as error:
            message = f"plan {index} ({raw.get('title', '?')}): {error}"
            raise PlanFileError(message) from error
        validate(session, form)
        if not form.valid:
            message = f"plan {index} ({form.title}): {'; '.join(sorted(form.errors.values()))}"
            raise PlanFileError(message)
        save(session, form)
        added += 1
    return added


def _import_form(session: Session, raw: dict[str, Any]) -> WishForm:
    species_id: int | None = None
    if raw.get("species"):
        species = session.scalar(select(Species).where(Species.code == str(raw["species"])))
        if species is None:
            message = f"unknown species {raw['species']!r}"
            raise PlanFileError(message)
        species_id = species.id
    genes: list[GeneEntry] = []
    for entry in raw.get("genes") or []:
        if species_id is None:
            message = "genes need a species"
            raise PlanFileError(message)
        gene = _gene(session, species_id, str(entry["gene"]))
        genes.append(
            GeneEntry(
                gene_id=gene.id,
                zygosity=Zygosity(str(entry["zygosity"])),
                probability=entry.get("probability"),
            )
        )
    pairing_ids: list[int] = []
    for male_uid, female_uid, season in raw.get("pairings") or []:
        male = _animal_by_uid(session, male_uid)
        female = _animal_by_uid(session, female_uid)
        pairing = session.scalar(
            select(Pairing).where(
                Pairing.male_id == male.id, Pairing.female_id == female.id, Pairing.season == season
            )
        )
        if pairing is None:
            message = f"no pairing {male_uid} x {female_uid} in {season}"
            raise PlanFileError(message)
        pairing_ids.append(pairing.id)
    errors: dict[str, str] = {}
    form = WishForm(
        kind=WishKind(str(raw.get("kind", "purchase"))),
        status=WishStatus(str(raw.get("status", "idea"))),
        species_id=species_id,
        sex=Sex(str(raw["sex"])) if raw.get("sex") else None,
        season_target=raw.get("season_target") or None,
        title=str(raw.get("title") or "").strip(),
        morph_options=[str(item) for item in raw.get("morph_options") or []][:MAX_LINES],
        requirements=[str(item) for item in raw.get("requirements") or []][:MAX_LINES],
        budget_czk=_money(raw.get("budget_czk"), "budget_czk", errors),
        price=_money(raw.get("price"), "price", errors),
        currency=raw.get("currency") or None,
        pair_with_id=_animal_by_uid(session, str(raw["pair_with"])).id
        if raw.get("pair_with")
        else None,
        pairing_ids=sorted(set(pairing_ids)),
        purpose=raw.get("purpose") or None,
        reason=raw.get("reason") or None,
        notes=raw.get("notes") or None,
        priority=WishPriority(str(raw["priority"])) if raw.get("priority") else None,
        decide_by=_day(raw.get("decide_by"), "decide_by", errors),
        genes=genes,
        errors=errors,
    )
    if form.season_target is not None and not SEASON.match(str(form.season_target)):
        errors["season_target"] = gettext(ERROR_SEASON)
    if not form.title:
        errors["title"] = gettext(ERROR_TITLE)
    return form


__all__ = [
    "Capacity",
    "Filters",
    "PlanFileError",
    "WishForm",
    "capacity",
    "filters_of",
    "form_of",
    "fulfil",
    "genetics_check",
    "holdbacks_for",
    "import_plans",
    "listed",
    "parse_form",
    "remove",
    "save",
    "seasons",
    "validate",
]
