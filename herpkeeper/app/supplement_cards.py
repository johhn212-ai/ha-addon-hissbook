"""Supplement cards: what a keeper buys, and which species it is for.

The species' advice says "calcium twice a week, D3 only without UVB". A keeper
in the shop is looking at a shelf of tubs, and this is the card for each kind
of tub: what it is, whom it suits, how it is given, how long it keeps, what to
read on its label and what to watch out for.

*A card answers a topic.* Plain calcium, a cuttlebone and a limestone block all
answer the species' calcium; a D3 powder and D3 drops answer its D3. The topic
ties the card to the advice, so a species' card points from "give calcium" to
the tubs that give it, and a supplement's card lists the species told to have
it. Water drops and vitamin C answer no topic a kept species has yet.

*Texts are edited in the panel's language.* As everywhere in the catalogue, a
keeper who changes a card in Czech leaves the English as it was.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import RecordSource, SpeciesGroup, SupplementAdvice, SupplementTopic
from app.i18n import N_, collation_key, gettext, local_text
from app.models import Species, SpeciesSupplement, SupplementProduct
from app.seeding import DISMISSED_PRODUCT, PRODUCT_TEXTS, dismiss
from app.species_forms import (
    CODE_PATTERN,
    ERROR_CODE_SHAPE,
    ERROR_LINE_TOO_LONG,
    ERROR_NAME_NEEDED,
    ERROR_NOT_A_CHOICE,
    ERROR_REQUIRED,
    ERROR_TOO_LONG,
    ERROR_TOO_MANY_LINES,
    MAX_NAME_LENGTH,
    parse_sources,
)

MAX_TEXT: Final[int] = 1500
MAX_CAUTIONS: Final[int] = 12
MAX_CAUTION: Final[int] = 400
TOPICS: Final[tuple[SupplementTopic, ...]] = tuple(SupplementTopic)
# The advice that sends a keeper shopping: "not needed" does not.
TAKEN: Final[frozenset[SupplementAdvice]] = frozenset(
    {SupplementAdvice.GIVE, SupplementAdvice.DEPENDS}
)

ERROR_CODE_TAKEN: Final[str] = N_("A supplement card with this code already exists.")


def every(session: Session) -> list[SupplementProduct]:
    """Return every card, by name."""
    rows = session.scalars(select(SupplementProduct))
    return sorted(rows, key=lambda row: collation_key(local_text(row.name_i18n)))


@dataclass(frozen=True)
class Shelf:
    """The cards that answer one topic, or none."""

    topic: SupplementTopic | None
    products: list[SupplementProduct]


def shelves(session: Session) -> list[Shelf]:
    """Return the cards by topic, in the order the species' advice lists topics.

    The cards that answer no topic come last.
    """
    found = every(session)
    ordered: list[Shelf] = [
        Shelf(topic, [product for product in found if product.topic is topic]) for topic in TOPICS
    ]
    ordered.append(Shelf(None, [product for product in found if product.topic is None]))
    return [shelf for shelf in ordered if shelf.products]


def by_topic(session: Session) -> dict[SupplementTopic, list[SupplementProduct]]:
    """Return the cards that answer each topic."""
    found: dict[SupplementTopic, list[SupplementProduct]] = {}
    for product in every(session):
        if product.topic is not None:
            found.setdefault(product.topic, []).append(product)
    return found


def suits(product: SupplementProduct, species: Species) -> bool:
    """Whether a species' card suggests the card: its group is one the card names."""
    return species.group.value in (product.groups or [])


def for_species(
    session: Session, species: Species
) -> dict[SupplementTopic, list[SupplementProduct]]:
    """Return, by topic, the cards a species' card points at."""
    return {
        topic: [product for product in products if suits(product, species)]
        for topic, products in by_topic(session).items()
    }


@dataclass(frozen=True)
class Given:
    """A species told to have what a card answers."""

    species: Species
    line: SpeciesSupplement


@dataclass(frozen=True)
class Card:
    """Everything the add-on knows about one supplement."""

    product: SupplementProduct
    given: list[Given]
    others: list[SupplementProduct]

    def cautions(self, language: str) -> list[str]:
        """The warnings in the reader's language, English where it has none."""
        texts = self.product.cautions_i18n or {}
        return list(texts.get(language) or texts.get("en") or [])


def card_of(session: Session, product: SupplementProduct) -> Card:
    """Gather one card: the species told to have its topic, and the other cards on it."""
    given: list[Given] = []
    others: list[SupplementProduct] = []
    if product.topic is not None:
        given = [
            Given(species, line)
            for line, species in session.execute(
                select(SpeciesSupplement, Species)
                .join(Species, Species.id == SpeciesSupplement.species_id)
                .where(SpeciesSupplement.topic == product.topic)
            ).all()
            if line.advice in TAKEN and suits(product, species)
        ]
        given.sort(key=lambda entry: collation_key(local_text(entry.species.name_i18n)))
        others = [
            other for other in by_topic(session).get(product.topic, []) if other.id != product.id
        ]
    return Card(product, given, others)


def delete(session: Session, product: SupplementProduct) -> None:
    """Take a card away; a shipped one is remembered as taken away."""
    if product.source is RecordSource.BUILTIN:
        dismiss(session, DISMISSED_PRODUCT, product.code)
    session.delete(product)
    session.flush()


# The form


@dataclass
class ProductForm:
    """What the card form holds. The texts are in the panel's language."""

    code: str = ""
    name_cs: str = ""
    name_en: str = ""
    topic: SupplementTopic | None = None
    groups: list[str] = field(default_factory=lambda: [group.value for group in SpeciesGroup])
    texts: dict[str, str] = field(default_factory=dict)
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
    def cautions(self) -> list[str]:
        """The warnings, one per line, blank lines dropped."""
        return [line.strip() for line in self.cautions_text.splitlines() if line.strip()]


def _sources_text(sources: list[dict[str, str]] | None) -> str:
    return "\n".join(
        f"{source.get('title', '')} | {source['url']}" if source.get("url") else source["title"]
        for source in sources or []
    )


def form_of(product: SupplementProduct, language: str) -> ProductForm:
    """Fill the card form from one already written down."""
    names = product.name_i18n or {}
    return ProductForm(
        code=product.code,
        name_cs=names.get("cs", ""),
        name_en=names.get("en", ""),
        topic=product.topic,
        groups=list(product.groups or []),
        texts={
            name: (getattr(product, f"{name}_i18n") or {}).get(language, "")
            for name in PRODUCT_TEXTS
        },
        cautions_text="\n".join((product.cautions_i18n or {}).get(language) or []),
        sources_text=_sources_text(product.sources),
    )


def _field(data: Mapping[str, Any], key: str) -> str:
    raw = data.get(key)
    return raw.strip() if isinstance(raw, str) else ""


def _values(data: Mapping[str, Any], key: str) -> list[str]:
    """Return every value posted under a key: a browser sends one per ticked box."""
    getlist = getattr(data, "getlist", None)
    raw = getlist(key) if callable(getlist) else data.get(key)
    if raw is None:
        return []
    items = raw if isinstance(raw, list | tuple) else [raw]
    return [item for item in items if isinstance(item, str)]


def parse_form(data: Mapping[str, Any]) -> ProductForm:
    """Read the card form."""
    form = ProductForm()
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
    raw = _field(data, "topic")
    if raw:
        form.topic = next((topic for topic in TOPICS if topic.value == raw), None)
        if form.topic is None:
            errors["topic"] = gettext(ERROR_NOT_A_CHOICE)
    posted = _values(data, "groups")
    form.groups = [group.value for group in SpeciesGroup if group.value in posted]
    if len(form.groups) != len(set(posted)):
        errors["groups"] = gettext(ERROR_NOT_A_CHOICE)
    for name in PRODUCT_TEXTS:
        text = _field(data, name)
        if len(text) > MAX_TEXT:
            errors[name] = gettext(ERROR_TOO_LONG).format(count=MAX_TEXT)
            text = text[:MAX_TEXT]
        form.texts[name] = text
    form.cautions_text = _field(data, "cautions")
    if len(form.cautions) > MAX_CAUTIONS:
        errors["cautions"] = gettext(ERROR_TOO_MANY_LINES).format(count=MAX_CAUTIONS)
    elif any(len(line) > MAX_CAUTION for line in form.cautions):
        errors["cautions"] = gettext(ERROR_LINE_TOO_LONG).format(count=MAX_CAUTION)
    form.sources_text = _field(data, "sources_text")
    form.sources = parse_sources(form.sources_text, errors)
    return form


def _merged(stored: dict[str, Any] | None, value: Any, language: str) -> dict[str, Any] | None:  # noqa: ANN401
    texts = dict(stored or {})
    if value:
        texts[language] = value
    else:
        texts.pop(language, None)
    return texts or None


def write(product: SupplementProduct, form: ProductForm, language: str) -> None:
    """Put the form on a card, keeping the texts in the other language."""
    product.code = form.code
    product.name_i18n = form.name_i18n
    product.topic = form.topic
    product.groups = list(form.groups)
    for name in PRODUCT_TEXTS:
        attribute = f"{name}_i18n"
        setattr(
            product, attribute, _merged(getattr(product, attribute), form.texts.get(name), language)
        )
    product.cautions_i18n = _merged(product.cautions_i18n, form.cautions, language)
    product.sources = form.sources or None
    product.customised = True


def code_taken(session: Session, form: ProductForm, product: SupplementProduct | None) -> None:
    """Refuse a code another card already has."""
    found = session.scalar(select(SupplementProduct).where(SupplementProduct.code == form.code))
    if found is not None and (product is None or found.id != product.id):
        form.errors["code"] = gettext(ERROR_CODE_TAKEN)


__all__ = [
    "ERROR_CODE_TAKEN",
    "MAX_CAUTION",
    "MAX_CAUTIONS",
    "MAX_TEXT",
    "TAKEN",
    "TOPICS",
    "Card",
    "Given",
    "ProductForm",
    "Shelf",
    "by_topic",
    "card_of",
    "code_taken",
    "delete",
    "every",
    "for_species",
    "form_of",
    "parse_form",
    "shelves",
    "suits",
    "write",
]
