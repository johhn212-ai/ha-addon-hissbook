"""An animal's whole record on paper: for the vet, a buyer, or the file.

The certificate says what the animal is and where it comes from. This says
what has happened to it: weights and lengths, sheds, health cases with their
course and medication, quarantines and the recent feeds, in the language of
the screen and in the same typeface as the certificate. Only what is on
record is printed, and a section with nothing in it says so in one line
rather than disappearing, so a vet can tell "never weighed" from "left out".
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Final

from fpdf import FPDF
from fpdf.enums import XPos, YPos
from sqlalchemy.orm import Session

from app import branding, health, quarantine
from app.certificate import (
    BOLD,
    FAMILY,
    FONT_DIR,
    MARGIN_MM,
    REGULAR,
    CertificateError,
    _hatched,
    _row,
    _Sheet,
    fonts_available,
)
from app.certificate import (
    _heading as _certificate_heading,
)
from app.enums import EventType
from app.events import RETAINED_PARTS, timeline, weight_series
from app.i18n import format_date, format_datetime, gettext, local_text
from app.labels import (
    cites_label,
    food_group_label,
    length_measure_label,
    origin_label,
    sex_label,
    shed_part_label,
    status_label,
)
from app.models import Animal, Enclosure, Event, Species
from app.units import EN_DASH

RECENT_FEEDS: Final[int] = 20
RECENT_SHEDS: Final[int] = 12
CHART_W_MM: Final[float] = 174
CHART_H_MM: Final[float] = 45


@dataclass(frozen=True)
class RecordData:
    """What the sheet prints, read from the records beforehand."""

    animal: Animal
    species: Species
    morph: str
    place: Enclosure | None
    sire: Animal | None
    dam: Animal | None
    issued: date


def _heading(sheet: FPDF, text: str) -> None:
    """Start a section, on a new page when there is no room left for a line under it."""
    if sheet.get_y() > sheet.h - 45:
        sheet.add_page()
    _certificate_heading(sheet, text)


def _name(animal: Animal | None) -> str:
    if animal is None:
        return gettext("unknown")
    return f"{animal.uid} {animal.name}" if animal.name else animal.uid


def _none(sheet: FPDF, text: str) -> None:
    sheet.set_font(FAMILY, size=10)
    sheet.set_text_color(110, 110, 110)
    sheet.multi_cell(0, 6, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)


def _line(sheet: FPDF, when: str, text: str) -> None:
    sheet.set_font(FAMILY, size=9)
    sheet.set_text_color(95, 102, 100)
    sheet.cell(34, 5.5, when)
    sheet.set_font(FAMILY, size=10)
    sheet.set_text_color(27, 34, 36)
    sheet.multi_cell(0, 5.5, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)


def _weight_chart(sheet: FPDF, points: list[tuple[date, int]]) -> None:
    """Draw the weights as a line, oldest left, with the range on the axis."""
    if len(points) < 2:
        return
    if sheet.get_y() + CHART_H_MM + 8 > sheet.h - 20:
        sheet.add_page()
    left, top = sheet.l_margin, sheet.get_y() + 2
    low = min(grams for _, grams in points)
    high = max(grams for _, grams in points)
    span_g = max(high - low, 1)
    first, last = points[0][0], points[-1][0]
    span_d = max((last - first).days, 1)
    sheet.set_draw_color(226, 221, 209)
    sheet.rect(left, top, CHART_W_MM, CHART_H_MM)
    sheet.set_draw_color(31, 94, 75)
    sheet.set_line_width(0.5)
    previous: tuple[float, float] | None = None
    for day, grams in points:
        x = left + (day - first).days / span_d * CHART_W_MM
        y = top + CHART_H_MM - (grams - low) / span_g * (CHART_H_MM - 4) - 2
        if previous is not None:
            sheet.line(previous[0], previous[1], x, y)
        previous = (x, y)
    sheet.set_line_width(0.2)
    sheet.set_font(FAMILY, size=8)
    sheet.set_text_color(95, 102, 100)
    sheet.set_xy(left, top + CHART_H_MM + 0.5)
    third = CHART_W_MM / 3
    sheet.cell(third, 4, format_date(first, "short"))
    sheet.cell(third, 4, f"{low}\u2013{high} g", align="C")
    sheet.cell(third, 4, format_date(last, "short"), align="R")
    sheet.set_y(top + CHART_H_MM + 6)


def _feed_text(event: Event) -> str:
    fed = event.payload
    what = food_group_label(fed["food_group"]) if fed.get("food_group") else gettext("prey")
    if fed.get("prey"):
        what += f" · {fed['prey']}"
    if fed.get("count"):
        what = f"{fed['count']}\u00d7 {what}"
    if fed.get("pending"):
        return f"{what} · {gettext('waiting to be confirmed')}"
    if fed.get("eaten") is not None:
        return f"{what} · {gettext('%(eaten)s of them eaten') % {'eaten': fed['eaten']}}"
    if not fed.get("accepted", True):
        return f"{what} · {gettext('refused')}"
    return what


def _shed_text(event: Event) -> str:
    shed = event.payload
    if shed.get("stage") == "opaque":
        return gettext("blue eyes")
    if shed.get("complete", True):
        return gettext("in one piece")
    parts = [shed_part_label(part) for part in shed.get("retained") or () if part in RETAINED_PARTS]
    return gettext("in pieces") + (f" · {', '.join(parts)}" if parts else "")


def render(session: Session, data: RecordData, folder: Path = FONT_DIR) -> bytes:
    """Return the animal's record as the bytes of a PDF."""
    if not fonts_available(folder):
        message = f"The record typeface is not installed in {folder}"
        raise CertificateError(message)
    animal, species = data.animal, data.species
    footer = gettext("Printed on %(day)s from HerpKeeper") % {
        "day": format_date(data.issued, "long")
    }
    brand = branding.brand_of(session)
    if brand.signature:
        footer = f"{brand.signature} · {footer}"
    sheet = _Sheet(footer)
    sheet.set_margins(MARGIN_MM, MARGIN_MM, MARGIN_MM)
    sheet.set_auto_page_break(auto=True, margin=20)
    sheet.add_font(FAMILY, "", str(folder / REGULAR))
    sheet.add_font(FAMILY, "B", str(folder / BOLD))
    sheet.set_title(f"{animal.uid} {gettext('Animal record')}")
    sheet.set_creator("HerpKeeper")
    sheet.add_page()
    logo = branding.stamp_pdf(sheet, brand, height_mm=22)
    title_width = sheet.w - sheet.l_margin - sheet.r_margin - (logo + 4 if logo else 0)

    sheet.set_font(FAMILY, "B", size=20)
    sheet.set_text_color(27, 34, 36)
    sheet.cell(title_width, 11, gettext("Animal record"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    sheet.set_font(FAMILY, size=12)
    sheet.set_text_color(95, 102, 100)
    sheet.cell(title_width, 8, _name(animal), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    if logo:
        sheet.set_y(max(sheet.get_y(), sheet.t_margin + 22 + 2))

    _heading(sheet, gettext("The animal"))
    _row(sheet, gettext("Species"), f"{local_text(species.name_i18n)} ({species.latin})")
    _row(sheet, gettext("Morph"), data.morph)
    _row(sheet, gettext("Sex"), sex_label(animal.sex))
    _row(sheet, gettext("Hatched"), _hatched(animal))
    _row(sheet, gettext("Status"), status_label(animal.status))
    origin = origin_label(animal.origin)
    if animal.breeder:
        origin += f" · {animal.breeder}"
    _row(sheet, gettext("Origin"), origin)
    _row(sheet, gettext("Sire"), _name(data.sire))
    _row(sheet, gettext("Dam"), _name(data.dam))
    if species.cites.value != "none":
        _row(sheet, "CITES", cites_label(species.cites))
    _row(sheet, gettext("Enclosure"), data.place.name if data.place else gettext("Not assigned"))

    _heading(sheet, gettext("Weight"))
    weights = weight_series(session, animal.id)
    if weights:
        latest = weights[-1]
        _row(
            sheet, gettext("Last weighing"), f"{latest.grams} g · {format_date(latest.at, 'short')}"
        )
        _weight_chart(sheet, [(point.at.date(), point.grams) for point in weights])
        for point in reversed(weights[-10:]):
            _line(sheet, format_date(point.at, "short"), f"{point.grams} g")
    else:
        _none(sheet, gettext("Never weighed."))

    lengths = list(session.scalars(timeline(animal.id, {EventType.LENGTH}).limit(10)))
    if lengths:
        _heading(sheet, gettext("Length"))
        for event in lengths:
            measure = length_measure_label(event.payload.get("measure", "total"))
            _line(
                sheet, format_date(event.ts, "short"), f"{event.payload.get('mm')} mm · {measure}"
            )

    if species.sheds:
        _heading(sheet, gettext("Sheds"))
        sheds = list(session.scalars(timeline(animal.id, {EventType.SHED}).limit(RECENT_SHEDS)))
        if sheds:
            for event in sheds:
                _line(sheet, format_date(event.ts, "short"), _shed_text(event))
        else:
            _none(sheet, gettext("No shed recorded."))

    _heading(sheet, gettext("Health cases"))
    cases = health.cases_for(session, animal.id)
    old = list(session.scalars(timeline(animal.id, {EventType.HEALTH}).limit(10)))
    if not cases and not old:
        _none(sheet, gettext("No health problem recorded."))
    for view in cases:
        case = view.case
        sheet.set_font(FAMILY, "B", size=11)
        sheet.set_text_color(27, 34, 36)
        span = format_date(case.opened_on, "short")
        span += f" {EN_DASH} {format_date(case.closed_on, 'short')}" if case.closed_on else ""
        sheet.multi_cell(0, 6.5, f"{case.title} ({span})", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        if case.outcome:
            _line(sheet, gettext("Outcome:"), case.outcome)
        for course in view.courses:
            medicine = course.row
            text = medicine.name + (f" · {medicine.dose}" if medicine.dose else "")
            text += " · " + gettext("every %(days)s d") % {"days": medicine.every_days}
            if course.planned:
                text += " · " + gettext("%(given)s of %(planned)s given") % {
                    "given": course.given,
                    "planned": course.planned,
                }
            _line(sheet, format_date(medicine.first_on, "short"), text)
        for entry in reversed(view.entries):
            _line(sheet, format_date(entry.day, "short"), entry.text or "")
        sheet.ln(1)
    for event in old:
        text = str(event.payload.get("symptom", ""))
        if event.payload.get("treatment"):
            text += f" · {event.payload['treatment']}"
        _line(sheet, format_date(event.ts, "short"), text)

    stretches = quarantine.history(session, animal.id)
    if stretches:
        _heading(sheet, gettext("Quarantine periods"))
        for stretch in stretches:
            end = (
                format_date(stretch.row.ended_on, "short")
                if stretch.row.ended_on
                else gettext("running")
            )
            text = f"{EN_DASH} {end}" + (f" · {stretch.row.reason}" if stretch.row.reason else "")
            _line(sheet, format_date(stretch.row.started_on, "short"), text)

    _heading(sheet, gettext("Recent feeds"))
    feeds = list(session.scalars(timeline(animal.id, {EventType.FEED}).limit(RECENT_FEEDS)))
    if feeds:
        for event in feeds:
            _line(sheet, format_datetime(event.ts, "short"), _feed_text(event))
    else:
        _none(sheet, gettext("No feed recorded."))

    if animal.notes:
        _heading(sheet, gettext("Notes"))
        _none(sheet, animal.notes)
    return bytes(sheet.output())


def data_for(
    session: Session, animal: Animal, species: Species, morph: str, issued: date
) -> RecordData:
    """Read what the sheet needs that is not the animal itself."""
    return RecordData(
        animal=animal,
        species=species,
        morph=morph,
        place=session.get(Enclosure, animal.enclosure_id) if animal.enclosure_id else None,
        sire=session.get(Animal, animal.sire_id) if animal.sire_id else None,
        dam=session.get(Animal, animal.dam_id) if animal.dam_id else None,
        issued=issued,
    )


__all__ = ["RecordData", "data_for", "render"]
