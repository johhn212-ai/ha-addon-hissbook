"""Parsing and validating the animal form, with errors tied to their field."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Final

from starlette.datastructures import FormData

from app.enums import AnimalStatus, HatchPrecision, Inheritance, Origin, Sex, Zygosity
from app.i18n import N_, gettext
from app.models import Gene, GeneLine

MAX_PROBABILITY: Final[int] = 99
MIN_PROBABILITY: Final[int] = 1
MAX_NAME_LENGTH: Final[int] = 64

ERROR_REQUIRED: Final[str] = N_("This field is required.")
ERROR_NOT_A_NUMBER: Final[str] = N_("Enter a number.")
ERROR_NOT_A_DATE: Final[str] = N_("Enter a date as YYYY-MM-DD.")
ERROR_NOT_A_CHOICE: Final[str] = N_("Pick one of the offered values.")
ERROR_TOO_LONG: Final[str] = N_("Use at most {count} characters.")
ERROR_NEGATIVE: Final[str] = N_("Enter a value of zero or more.")
ERROR_FUTURE_DATE: Final[str] = N_("The date cannot be in the future.")
ERROR_UNKNOWN_GENE: Final[str] = N_("This gene does not exist.")
ERROR_GENE_TWICE: Final[str] = N_("This gene is already listed.")
ERROR_ARRIVED_BEFORE_HATCH: Final[str] = N_("It cannot have arrived before it hatched.")
ERROR_RECESSIVE_ONLY: Final[str] = N_("A recessive gene is carried as het, possible het or visual.")
ERROR_POLYGENIC_VISUAL: Final[str] = N_(
    "A line-bred colour or pattern is either shown or not: choose visual."
)
ERROR_DOMINANT_ONLY: Final[str] = N_(
    "A dominant or incomplete dominant gene is carried as single or super."
)
ERROR_PROBABILITY_RANGE: Final[str] = N_("A possible het needs a probability between 1 and 99.")
ERROR_PROBABILITY_UNUSED: Final[str] = N_("A probability belongs only to a possible het.")
ERROR_LOCUS_FULL: Final[str] = N_("An animal carries at most two genes of one complex.")
ERROR_SPECIES_MISMATCH: Final[str] = N_("This gene belongs to another species.")
ERROR_UNKNOWN_LINE: Final[str] = N_("This line does not exist.")
ERROR_LINE_OF_OTHER_GENE: Final[str] = N_("This line belongs to another gene.")
ERROR_LINE_MISSING: Final[str] = N_("Pick the line that is verified.")


@dataclass
class GeneEntry:
    """One gene row of the form."""

    gene_id: int
    zygosity: Zygosity
    probability: int | None = None
    line_id: int | None = None
    line_verified: bool = False


@dataclass
class AnimalForm:
    """Everything the animal form carries, already typed."""

    species_id: int = 0
    name: str | None = None
    sex: Sex = Sex.UNKNOWN
    hatch_date: date | None = None
    hatch_precision: HatchPrecision = HatchPrecision.UNKNOWN
    origin: Origin = Origin.OWN
    acquired_date: date | None = None
    breeder: str | None = None
    purchase_price: Decimal | None = None
    status: AnimalStatus = AnimalStatus.JUVENILE
    enclosure_id: int | None = None
    sire_id: int | None = None
    dam_id: int | None = None
    notes: str | None = None
    version: int | None = None
    genes: list[GeneEntry] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)

    @property
    def valid(self) -> bool:
        """Whether the form can be saved."""
        return not self.errors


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


def _enum[T](data: FormData, key: str, enum: type[T], fallback: T, errors: dict[str, str]) -> T:
    raw = _text(data, key)
    if raw is None:
        return fallback
    try:
        return enum(raw)  # type: ignore[call-arg]
    except ValueError:
        errors[key] = gettext(ERROR_NOT_A_CHOICE)
        return fallback


def parse_genes(data: FormData, errors: dict[str, str]) -> list[GeneEntry]:
    gene_ids = data.getlist("gene_id")
    zygosities = data.getlist("zygosity")
    probabilities = data.getlist("probability")
    line_ids = data.getlist("line_id")
    verified = data.getlist("line_verified")
    entries: list[GeneEntry] = []

    for index, raw_id in enumerate(gene_ids):
        text_id = str(raw_id).strip()
        if not text_id:
            continue
        try:
            gene_id = int(text_id)
        except ValueError:
            errors[f"gene_id.{index}"] = gettext(ERROR_NOT_A_NUMBER)
            continue

        raw_zygosity = str(zygosities[index]).strip() if index < len(zygosities) else ""
        try:
            zygosity = Zygosity(raw_zygosity)
        except ValueError:
            errors[f"zygosity.{index}"] = gettext(ERROR_NOT_A_CHOICE)
            continue

        probability: int | None = None
        raw_probability = str(probabilities[index]).strip() if index < len(probabilities) else ""
        if raw_probability:
            try:
                probability = int(raw_probability)
            except ValueError:
                errors[f"probability.{index}"] = gettext(ERROR_NOT_A_NUMBER)
                continue

        line_id: int | None = None
        raw_line = str(line_ids[index]).strip() if index < len(line_ids) else ""
        if raw_line:
            try:
                line_id = int(raw_line)
            except ValueError:
                errors[f"line_id.{index}"] = gettext(ERROR_NOT_A_NUMBER)
                continue
        is_verified = str(verified[index]).strip() == "1" if index < len(verified) else False

        entries.append(
            GeneEntry(
                gene_id=gene_id,
                zygosity=zygosity,
                probability=probability,
                line_id=line_id,
                line_verified=is_verified,
            )
        )
    return entries


def parse_animal_form(data: FormData, today: date) -> AnimalForm:
    """Turn raw form data into a typed form, collecting per field errors."""
    errors: dict[str, str] = {}
    form = AnimalForm(errors=errors)

    species_id = _integer(data, "species_id", errors)
    if species_id is None:
        errors.setdefault("species_id", gettext(ERROR_REQUIRED))
    else:
        form.species_id = species_id

    form.name = _text(data, "name")
    if form.name and len(form.name) > MAX_NAME_LENGTH:
        errors["name"] = gettext(ERROR_TOO_LONG).format(count=MAX_NAME_LENGTH)

    form.sex = _enum(data, "sex", Sex, Sex.UNKNOWN, errors)
    form.hatch_precision = _enum(
        data, "hatch_precision", HatchPrecision, HatchPrecision.UNKNOWN, errors
    )
    form.origin = _enum(data, "origin", Origin, Origin.OWN, errors)
    form.status = _enum(data, "status", AnimalStatus, AnimalStatus.JUVENILE, errors)

    raw_hatch = _text(data, "hatch_date")
    if raw_hatch:
        try:
            form.hatch_date = date.fromisoformat(raw_hatch)
        except ValueError:
            errors["hatch_date"] = gettext(ERROR_NOT_A_DATE)
        else:
            if form.hatch_date > today:
                errors["hatch_date"] = gettext(ERROR_FUTURE_DATE)

    raw_acquired = _text(data, "acquired_date")
    if raw_acquired:
        try:
            form.acquired_date = date.fromisoformat(raw_acquired)
        except ValueError:
            errors["acquired_date"] = gettext(ERROR_NOT_A_DATE)
        else:
            if form.acquired_date > today:
                errors["acquired_date"] = gettext(ERROR_FUTURE_DATE)
            elif form.hatch_date is not None and form.acquired_date < form.hatch_date:
                errors["acquired_date"] = gettext(ERROR_ARRIVED_BEFORE_HATCH)

    raw_price = _text(data, "purchase_price")
    if raw_price:
        try:
            price = Decimal(raw_price.replace(",", "."))
        except InvalidOperation:
            errors["purchase_price"] = gettext(ERROR_NOT_A_NUMBER)
        else:
            if price < 0:
                errors["purchase_price"] = gettext(ERROR_NEGATIVE)
            else:
                form.purchase_price = price

    form.breeder = _text(data, "breeder")
    form.notes = _text(data, "notes")
    form.enclosure_id = _integer(data, "enclosure_id", errors)
    form.sire_id = _integer(data, "sire_id", errors)
    form.dam_id = _integer(data, "dam_id", errors)
    form.version = _integer(data, "version", errors)
    form.genes = parse_genes(data, errors)
    return form


def validate_genes(
    form: AnimalForm, genes: dict[int, Gene], lines: dict[int, GeneLine] | None = None
) -> None:
    """Check every gene row against what that gene can actually be carried as.

    `lines` are the lines of the species' genes by identifier; a row's line has to be
    one of its own gene's.
    """
    known_lines = lines or {}
    lined_genes = {line.gene_id for line in known_lines.values()}
    seen: set[int] = set()
    per_locus: dict[int, int] = {}

    for index, entry in enumerate(form.genes):
        gene = genes.get(entry.gene_id)
        if gene is None:
            form.errors[f"gene_id.{index}"] = gettext(ERROR_UNKNOWN_GENE)
            continue
        if gene.species_id != form.species_id:
            form.errors[f"gene_id.{index}"] = gettext(ERROR_SPECIES_MISMATCH)
            continue
        if entry.gene_id in seen:
            form.errors[f"gene_id.{index}"] = gettext(ERROR_GENE_TWICE)
            continue
        seen.add(entry.gene_id)

        polygenic = gene.inheritance is Inheritance.POLYGENIC
        recessive = gene.inheritance is Inheritance.RECESSIVE
        recessive_zygosity = entry.zygosity in {
            Zygosity.HET,
            Zygosity.POSSIBLE_HET,
            Zygosity.VISUAL,
        }
        # No het of a colour bred up over generations: it shows, or it is not
        # written down.
        if polygenic and entry.zygosity is not Zygosity.VISUAL:
            form.errors[f"zygosity.{index}"] = gettext(ERROR_POLYGENIC_VISUAL)
            continue
        if not polygenic and recessive and not recessive_zygosity:
            form.errors[f"zygosity.{index}"] = gettext(ERROR_RECESSIVE_ONLY)
            continue
        if not polygenic and not recessive and recessive_zygosity:
            form.errors[f"zygosity.{index}"] = gettext(ERROR_DOMINANT_ONLY)
            continue

        if entry.line_id is not None:
            line = known_lines.get(entry.line_id)
            if line is None:
                form.errors[f"line_id.{index}"] = gettext(ERROR_UNKNOWN_LINE)
                continue
            if line.gene_id != gene.id:
                form.errors[f"line_id.{index}"] = gettext(ERROR_LINE_OF_OTHER_GENE)
                continue
        elif entry.line_verified and gene.id in lined_genes:
            form.errors[f"line_id.{index}"] = gettext(ERROR_LINE_MISSING)
            continue

        if entry.zygosity is Zygosity.POSSIBLE_HET:
            if entry.probability is None or not (
                MIN_PROBABILITY <= entry.probability <= MAX_PROBABILITY
            ):
                form.errors[f"probability.{index}"] = gettext(ERROR_PROBABILITY_RANGE)
                continue
        elif entry.probability is not None:
            form.errors[f"probability.{index}"] = gettext(ERROR_PROBABILITY_UNUSED)
            continue

        if gene.complex_id is not None and entry.zygosity is not Zygosity.POSSIBLE_HET:
            # Two places on a locus: a super or a visual fills both, a single
            # or a het one. Lesser with Mojave is a BEL; with Phantom too, no.
            weight = 2 if entry.zygosity in {Zygosity.SUPER, Zygosity.VISUAL} else 1
            per_locus[gene.complex_id] = per_locus.get(gene.complex_id, 0) + weight
            if per_locus[gene.complex_id] > 2:
                form.errors[f"gene_id.{index}"] = gettext(ERROR_LOCUS_FULL)
