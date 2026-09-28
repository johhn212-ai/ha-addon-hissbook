"""Parsing and validating the feeder forms, with errors tied to their field.

A count of animals is bounded on both sides. Zero is not a movement, a negative
count is a different form field, and a colony with two hundred thousand mice in
it is a slipped keypress rather than a colony. A date is bounded the same way:
a litter cannot be born tomorrow, and a purchase entered with the year mistyped
would put a batch of crickets beyond anyone's lifetime.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Final

from starlette.datastructures import FormData

from app.enums import ColonyKind, StockReason
from app.i18n import N_, gettext

MAX_NAME_LENGTH: Final[int] = 64
MAX_SUPPLIER_LENGTH: Final[int] = 128
MAX_NOTE_LENGTH: Final[int] = 500
MAX_COUNT: Final[int] = 100_000
MAX_THRESHOLD: Final[int] = 100_000
# A date typed in by hand is bounded so a slipped year cannot land a litter in
# the last century or a batch of crickets in the next one.
EARLIEST: Final[date] = date(2000, 1, 1)

ERROR_REQUIRED: Final[str] = N_("This field is required.")
ERROR_NOT_A_NUMBER: Final[str] = N_("Enter a whole number.")
ERROR_NOT_A_DATE: Final[str] = N_("Enter a date as YYYY-MM-DD.")
ERROR_NOT_A_CHOICE: Final[str] = N_("Pick one of the offered values.")
ERROR_TOO_LONG: Final[str] = N_("Use at most {count} characters.")
ERROR_COUNT_RANGE: Final[str] = N_("Enter a count between 1 and {count}.")
ERROR_COUNT_OR_ZERO: Final[str] = N_("Enter a count of zero or more, at most {count}.")
ERROR_PRICE: Final[str] = N_("Enter a price of zero or more.")
ERROR_FUTURE_DATE: Final[str] = N_("The date cannot be in the future.")
ERROR_TOO_EARLY: Final[str] = N_("The date is too far in the past to be right.")
ERROR_KIND_MISMATCH: Final[str] = N_("This kind of colony does not keep this species.")
ERROR_NAME_TAKEN: Final[str] = N_("A colony of this name already exists.")
ERROR_UNKNOWN_SIZE: Final[str] = N_("This size does not belong to the species of this colony.")
ERROR_UNKNOWN_LITTER: Final[str] = N_("This litter belongs to another colony.")
ERROR_NOT_A_LOSS: Final[str] = N_("Pick whether the animals died or were culled.")
ERROR_COLONY_HAS_HISTORY: Final[str] = N_(
    "Something has already been written against this colony, so it can only be closed."
)


def _text(data: FormData, key: str) -> str | None:
    raw = data.get(key)
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    return cleaned or None


def _integer(data: FormData, key: str, errors: dict[str, str]) -> int | None:
    raw = _text(data, key)
    if raw is None:
        return None
    try:
        return int(raw)
    except ValueError:
        errors[key] = gettext(ERROR_NOT_A_NUMBER)
        return None


def _count(data: FormData, key: str, errors: dict[str, str], *, allow_zero: bool = False) -> int:
    """Read a count of animals, refusing anything that cannot be one."""
    value = _integer(data, key, errors)
    if key in errors:
        return 0
    if value is None:
        errors[key] = gettext(ERROR_REQUIRED)
        return 0
    floor = 0 if allow_zero else 1
    if not (floor <= value <= MAX_COUNT):
        template = ERROR_COUNT_OR_ZERO if allow_zero else ERROR_COUNT_RANGE
        errors[key] = gettext(template).format(count=MAX_COUNT)
        return 0
    return value


def _day(data: FormData, key: str, today: date, errors: dict[str, str]) -> date:
    """Read a date, defaulting to today and refusing an impossible one."""
    raw = _text(data, key)
    if raw is None:
        return today
    try:
        chosen = date.fromisoformat(raw)
    except ValueError:
        errors[key] = gettext(ERROR_NOT_A_DATE)
        return today
    if chosen > today:
        errors[key] = gettext(ERROR_FUTURE_DATE)
        return today
    if chosen < EARLIEST:
        errors[key] = gettext(ERROR_TOO_EARLY)
        return today
    return chosen


def _note(data: FormData, key: str, errors: dict[str, str]) -> str | None:
    value = _text(data, key)
    if value and len(value) > MAX_NOTE_LENGTH:
        errors[key] = gettext(ERROR_TOO_LONG).format(count=MAX_NOTE_LENGTH)
        return None
    return value


@dataclass
class ColonyForm:
    """Everything the colony form carries, already typed."""

    name: str = ""
    kind: ColonyKind = ColonyKind.RODENT_BREEDING
    species_id: int = 0
    enclosure_id: int | None = None
    founded_at: date | None = None
    active: bool = True
    errors: dict[str, str] = field(default_factory=dict)

    @property
    def valid(self) -> bool:
        """Whether the form can be saved."""
        return not self.errors


def parse_colony_form(data: FormData, today: date, *, require_species: bool = True) -> ColonyForm:
    """Turn the colony form into a typed form, collecting per field errors.

    An existing colony does not offer its species, because changing it would
    leave every movement and every litter written against it pointing at the
    sizes of another animal. The form therefore does not ask for one, and not
    asking is not a missing answer.
    """
    errors: dict[str, str] = {}
    form = ColonyForm(errors=errors)

    name = _text(data, "name")
    if name is None:
        errors["name"] = gettext(ERROR_REQUIRED)
    elif len(name) > MAX_NAME_LENGTH:
        errors["name"] = gettext(ERROR_TOO_LONG).format(count=MAX_NAME_LENGTH)
    else:
        form.name = name

    raw_kind = _text(data, "kind")
    try:
        form.kind = ColonyKind(raw_kind)
    except ValueError:
        errors["kind"] = gettext(ERROR_NOT_A_CHOICE)

    if require_species:
        species_id = _integer(data, "species_id", errors)
        if species_id is None:
            errors.setdefault("species_id", gettext(ERROR_REQUIRED))
        else:
            form.species_id = species_id

    form.enclosure_id = _integer(data, "enclosure_id", errors)
    form.active = _text(data, "active") is not None

    raw_founded = _text(data, "founded_at")
    if raw_founded is not None:
        form.founded_at = _day(data, "founded_at", today, errors)
    return form


@dataclass
class LitterForm:
    """A litter as the form carries it."""

    born_date: date
    count_born: int = 0
    note: str | None = None
    errors: dict[str, str] = field(default_factory=dict)

    @property
    def valid(self) -> bool:
        """Whether the form can be saved."""
        return not self.errors


def parse_litter_form(data: FormData, today: date) -> LitterForm:
    """Turn the litter form into a typed form."""
    errors: dict[str, str] = {}
    born = _day(data, "born_date", today, errors)
    count = _count(data, "count_born", errors)
    note = _note(data, "note", errors)
    return LitterForm(born_date=born, count_born=count, note=note, errors=errors)


@dataclass
class MovementForm:
    """A hand written change to the stock as the form carries it."""

    item_id: int = 0
    count: int = 0
    day: date | None = None
    reason: StockReason = StockReason.HARVEST
    litter_id: int | None = None
    unit_price: Decimal | None = None
    supplier: str | None = None
    note: str | None = None
    errors: dict[str, str] = field(default_factory=dict)

    @property
    def valid(self) -> bool:
        """Whether the form can be saved."""
        return not self.errors


def _common_movement(data: FormData, today: date, *, allow_zero: bool) -> MovementForm:
    errors: dict[str, str] = {}
    form = MovementForm(errors=errors)
    item_id = _integer(data, "item_id", errors)
    if item_id is None:
        errors.setdefault("item_id", gettext(ERROR_REQUIRED))
    else:
        form.item_id = item_id
    form.count = _count(data, "count", errors, allow_zero=allow_zero)
    form.day = _day(data, "day", today, errors)
    form.litter_id = _integer(data, "litter_id", errors)
    form.note = _note(data, "note", errors)
    return form


def parse_harvest_form(data: FormData, today: date) -> MovementForm:
    """Turn the harvest form into a typed form."""
    form = _common_movement(data, today, allow_zero=False)
    form.reason = StockReason.HARVEST
    return form


def parse_count_form(data: FormData, today: date) -> MovementForm:
    """Turn the counting form into a typed form; a count of zero is a count."""
    form = _common_movement(data, today, allow_zero=True)
    form.reason = StockReason.CENSUS
    return form


def parse_loss_form(data: FormData, today: date) -> MovementForm:
    """Turn the loss form into a typed form, keeping death and culling apart."""
    form = _common_movement(data, today, allow_zero=False)
    raw = _text(data, "reason")
    try:
        reason = StockReason(raw)
    except ValueError:
        form.errors["reason"] = gettext(ERROR_NOT_A_LOSS)
        return form
    if reason not in {StockReason.DEATH, StockReason.CULL}:
        form.errors["reason"] = gettext(ERROR_NOT_A_LOSS)
        return form
    form.reason = reason
    return form


def parse_purchase_form(data: FormData, today: date) -> MovementForm:
    """Turn the purchase form into a typed form, with its price and supplier."""
    form = _common_movement(data, today, allow_zero=False)
    form.reason = StockReason.PURCHASE

    supplier = _text(data, "supplier")
    if supplier and len(supplier) > MAX_SUPPLIER_LENGTH:
        form.errors["supplier"] = gettext(ERROR_TOO_LONG).format(count=MAX_SUPPLIER_LENGTH)
    else:
        form.supplier = supplier

    raw_price = _text(data, "unit_price")
    if raw_price:
        try:
            price = Decimal(raw_price.replace(",", "."))
        except InvalidOperation:
            form.errors["unit_price"] = gettext(ERROR_NOT_A_NUMBER)
        else:
            if price < 0:
                form.errors["unit_price"] = gettext(ERROR_PRICE)
            else:
                form.unit_price = price
    return form


def parse_threshold_form(data: FormData) -> tuple[int, int, dict[str, str]]:
    """Read the size and the count below which its stock counts as low."""
    errors: dict[str, str] = {}
    item_id = _integer(data, "item_id", errors) or 0
    if not item_id:
        errors.setdefault("item_id", gettext(ERROR_REQUIRED))
    value = _integer(data, "min_stock", errors)
    if value is None and "min_stock" not in errors:
        errors["min_stock"] = gettext(ERROR_REQUIRED)
    elif value is not None and not (0 <= value <= MAX_THRESHOLD):
        errors["min_stock"] = gettext(ERROR_COUNT_OR_ZERO).format(count=MAX_THRESHOLD)
    return item_id, value or 0, errors


__all__ = [
    "EARLIEST",
    "ERROR_KIND_MISMATCH",
    "ERROR_NAME_TAKEN",
    "ERROR_UNKNOWN_LITTER",
    "ERROR_UNKNOWN_SIZE",
    "MAX_COUNT",
    "MAX_NAME_LENGTH",
    "MAX_NOTE_LENGTH",
    "ColonyForm",
    "LitterForm",
    "MovementForm",
    "parse_colony_form",
    "parse_count_form",
    "parse_harvest_form",
    "parse_litter_form",
    "parse_loss_form",
    "parse_purchase_form",
    "parse_threshold_form",
]
