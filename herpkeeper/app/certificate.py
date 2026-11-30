"""A certificate of origin and genetics, as a PDF a buyer takes home.

It says who bred the animal, what it is, when it hatched, what it carries and
who its parents and grandparents are, in the language of the screen. It is
set in DejaVu Sans because that is the face the add-on's image installs and
it covers every Czech letter; a PDF core font would print "Pohlaví" with a
hole where the í should be.

Only what is on record is printed. An unknown parent is printed as unknown, a
hatch date known to the month is printed as a month, and a gene is printed as
the keeper recorded it, possible hets with their percentage.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Final

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from app import branding, pedigree
from app.enums import HatchPrecision, Zygosity
from app.i18n import format_date, gettext, local_text
from app.labels import origin_label, sex_label, zygosity_label
from app.models import Animal, Species
from app.morphs import CarriedGene

FONT_DIR: Final[Path] = Path("/usr/share/fonts/truetype/dejavu")
REGULAR: Final[str] = "DejaVuSans.ttf"
BOLD: Final[str] = "DejaVuSans-Bold.ttf"
FAMILY: Final[str] = "DejaVu"

MARGIN_MM: Final[float] = 18
LABEL_MM: Final[float] = 48
LINE_MM: Final[float] = 6.5


class CertificateError(RuntimeError):
    """The certificate cannot be set, because its typeface is missing."""


@dataclass(frozen=True)
class CertificateData:
    """Everything the certificate prints, read from the records beforehand."""

    animal: Animal
    species: Species
    morph: str
    carried: list[CarriedGene]
    lineage: pedigree.Pedigree
    breeder: str
    issued: date
    brand: branding.Brand = branding.EMPTY


def fonts_available(folder: Path = FONT_DIR) -> bool:
    """Whether both faces the certificate is set in are installed."""
    return (folder / REGULAR).is_file() and (folder / BOLD).is_file()


def _hatched(animal: Animal) -> str:
    if animal.hatch_date is None or animal.hatch_precision is HatchPrecision.UNKNOWN:
        return gettext("unknown")
    if animal.hatch_precision is HatchPrecision.YEAR:
        return str(animal.hatch_date.year)
    if animal.hatch_precision is HatchPrecision.MONTH:
        return format_date(animal.hatch_date, "LLLL y")
    return format_date(animal.hatch_date, "long")


def _carried_as(entry: CarriedGene) -> str:
    if entry.zygosity is Zygosity.POSSIBLE_HET:
        return f"{entry.probability}% {zygosity_label(entry.zygosity)}"
    return zygosity_label(entry.zygosity)


def _slot(slot: pedigree.Slot) -> str:
    if slot.animal is None:
        return gettext("unknown")
    name = f"{slot.animal.uid}"
    if slot.animal.name:
        name += f" {slot.animal.name}"
    if slot.morph:
        name += f" · {slot.morph}"
    return name


class _Sheet(FPDF):
    """One A4 page with the add-on's typeface and a footer line."""

    def __init__(self, footer: str) -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self._footer = footer

    def footer(self) -> None:
        """Print the issuing line at the foot of the page."""
        self.set_y(-14)
        self.set_font(FAMILY, size=8)
        self.set_text_color(110, 110, 110)
        self.cell(0, 5, self._footer, align="C")


def _row(sheet: FPDF, label: str, value: str) -> None:
    sheet.set_font(FAMILY, size=9)
    sheet.set_text_color(95, 102, 100)
    sheet.cell(LABEL_MM, LINE_MM, label)
    sheet.set_font(FAMILY, size=11)
    sheet.set_text_color(27, 34, 36)
    sheet.multi_cell(0, LINE_MM, value, new_x=XPos.LMARGIN, new_y=YPos.NEXT)


def _heading(sheet: FPDF, text: str) -> None:
    sheet.ln(4)
    sheet.set_font(FAMILY, "B", size=12)
    sheet.set_text_color(31, 94, 75)
    sheet.cell(0, 8, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    sheet.set_draw_color(226, 221, 209)
    sheet.line(sheet.l_margin, sheet.get_y(), sheet.w - sheet.r_margin, sheet.get_y())
    sheet.ln(2)


def render(data: CertificateData, folder: Path = FONT_DIR) -> bytes:
    """Return the certificate as the bytes of a PDF."""
    if not fonts_available(folder):
        message = f"The certificate typeface is not installed in {folder}"
        raise CertificateError(message)

    issued = format_date(data.issued, "long")
    footer = (
        gettext("Issued on %(day)s by %(breeder)s") % {"day": issued, "breeder": data.breeder}
        if data.breeder
        else gettext("Issued on %(day)s") % {"day": issued}
    )
    if data.brand.contacts:
        footer += " · " + " · ".join(data.brand.contacts)
    sheet = _Sheet(footer)
    sheet.set_margins(MARGIN_MM, MARGIN_MM, MARGIN_MM)
    sheet.set_auto_page_break(auto=True, margin=20)
    sheet.add_font(FAMILY, "", str(folder / REGULAR))
    sheet.add_font(FAMILY, "B", str(folder / BOLD))
    sheet.set_title(f"{data.animal.uid} {gettext('Certificate of origin and genetics')}")
    sheet.set_creator("HerpKeeper")
    sheet.add_page()
    logo = branding.stamp_pdf(sheet, data.brand, height_mm=26)
    # The title keeps clear of the logo beside it.
    title_width = sheet.w - sheet.l_margin - sheet.r_margin - (logo + 4 if logo else 0)

    sheet.set_font(FAMILY, "B", size=20)
    sheet.set_text_color(27, 34, 36)
    sheet.multi_cell(
        title_width,
        11,
        gettext("Certificate of origin and genetics"),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    sheet.set_font(FAMILY, size=12)
    sheet.set_text_color(95, 102, 100)
    title = data.animal.uid + (f" · {data.animal.name}" if data.animal.name else "")
    sheet.cell(title_width, 8, title, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    if logo:
        sheet.set_y(max(sheet.get_y(), sheet.t_margin + 26 + 2))

    _heading(sheet, gettext("The animal"))
    _row(sheet, gettext("Species"), f"{local_text(data.species.name_i18n)} ({data.species.latin})")
    _row(sheet, gettext("Morph"), data.morph)
    _row(sheet, gettext("Sex"), sex_label(data.animal.sex))
    _row(sheet, gettext("Hatched"), _hatched(data.animal))
    origin = origin_label(data.animal.origin)
    if data.animal.breeder:
        origin += f" · {data.animal.breeder}"
    _row(sheet, gettext("Origin"), origin)
    if data.breeder:
        _row(sheet, gettext("Breeder"), data.breeder)

    _heading(sheet, gettext("Genetics"))
    if data.carried:
        for entry in data.carried:
            _row(sheet, entry.gene.name, _carried_as(entry))
    else:
        _row(sheet, gettext("Genes"), gettext("No gene is recorded for this animal."))

    _heading(sheet, gettext("Parents and grandparents"))
    parents, grandparents = data.lineage.generations[0], data.lineage.generations[1]
    _row(sheet, gettext("Sire"), _slot(parents[0]))
    _row(sheet, gettext("Dam"), _slot(parents[1]))
    labels = (
        gettext("Sire's sire"),
        gettext("Sire's dam"),
        gettext("Dam's sire"),
        gettext("Dam's dam"),
    )
    for label, slot in zip(labels, grandparents, strict=True):
        _row(sheet, label, _slot(slot))

    sheet.ln(14)
    sheet.set_draw_color(27, 34, 36)
    right = sheet.w - sheet.r_margin
    sheet.line(right - 70, sheet.get_y(), right, sheet.get_y())
    sheet.set_font(FAMILY, size=9)
    sheet.set_text_color(95, 102, 100)
    sheet.set_x(right - 70)
    sheet.cell(70, 6, gettext("Signature of the breeder"), align="C")
    return bytes(sheet.output())


__all__ = [
    "FONT_DIR",
    "CertificateData",
    "CertificateError",
    "fonts_available",
    "render",
]
