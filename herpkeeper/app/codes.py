"""The code on a box, and finding the animal it belongs to.

A rack of forty tubs all look the same, and the identifier written on masking
tape wears off. A printed code does not, and the phone in a keeper's hand reads
it faster than the eye finds the right line in a list.

The code is the animal's own identifier with a prefix: ``HK:PR-0001``. The
prefix is there so that a code from this collection is recognisable as one, and
so that a scanner pointed at a feed bag's barcode says so rather than opening a
random animal. It is not a URL: the add-on's address is the Supervisor's
ingress path, which is different on every installation and changes when the
add-on is reinstalled, so a sheet of labels printed today would be a sheet of
dead links next year.

What reads them is therefore a box to type or scan into rather than a camera:
every hardware scanner types, and a phone camera reads the code out for the
keeper to type. Nothing here needs a camera permission or a line of JavaScript.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from typing import Final

import segno
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import tags
from app.models import Animal, Cabinet, Compartment, Enclosure, Rack, Species

PREFIX: Final[str] = "HK:"
# The identifier this application generates: a species prefix and a number.
UID_PATTERN: Final[re.Pattern[str]] = re.compile(r"^[A-Z]{1,8}-\d{1,8}$")
# Enough redundancy that a label with a scratch or a smear of substrate on it
# still reads. Quartile costs a few modules and earns them back the first time
# a tub is wiped down.
ERROR_LEVEL: Final[str] = "q"
# Printed marks: black on white is what a label printer does, and the colour of
# a QR code is not a matter of taste.
QUIET_MODULES: Final[int] = 2


@dataclass(frozen=True)
class Label:
    """One animal as a label shows it."""

    animal: Animal
    species: Species | None
    code: str
    svg: str
    # The id of the tag Home Assistant reads for this animal (app.tags).
    tag_id: str = ""


def code_for(animal: Animal) -> str:
    """Return the code printed on this animal's label."""
    return f"{PREFIX}{animal.uid}"


def parse_code(raw: str | None) -> str | None:
    """Return the identifier a scanned or typed code names, or None.

    A scanner types what it reads and adds a newline; a keeper types in
    whatever case the keyboard is in and sometimes leaves the prefix off. All
    of that is the same code. Anything else is not.
    """
    text = (raw or "").strip().upper()
    if not text:
        return None
    if text.startswith(PREFIX):
        text = text[len(PREFIX) :].strip()
    return text if UID_PATTERN.match(text) else None


def find(session: Session, raw: str | None) -> Animal | None:
    """Return the animal a code names, if it is one this collection knows."""
    uid = parse_code(raw)
    if uid is None:
        return None
    return session.scalar(select(Animal).where(Animal.uid == uid, Animal.deleted_at.is_(None)))


def qr_svg(text: str) -> str:
    """Return the code as an SVG fragment with no colour of its own.

    The colour lives in the stylesheet, like every other drawing here, so that
    the same markup is a black label on paper and a legible one on a dark
    screen. The drawing is hidden from screen readers: it says in squares what
    the label beside it says in words.
    """
    code = segno.make(text, error=ERROR_LEVEL)
    buffer = io.BytesIO()
    code.save(
        buffer,
        kind="svg",
        xmldecl=False,
        svgns=False,
        nl=False,
        scale=1,
        border=QUIET_MODULES,
        svgclass=None,
        lineclass="qr-mark",
    )
    markup = buffer.getvalue().decode("utf-8")
    width, _ = code.symbol_size(scale=1, border=QUIET_MODULES)
    # segno writes the size and the colour into the markup; both belong to the
    # page rather than to the code, so they are taken back out.
    markup = markup.replace(' stroke="#000"', "", 1)
    return markup.replace(
        f'<svg width="{width}" height="{width}">',
        f'<svg viewBox="0 0 {width} {width}" aria-hidden="true" focusable="false">',
        1,
    )


def _printed(code: str, tag_id: str, as_tag: bool) -> str:
    """Return what the QR code carries: the add-on's code, or Home Assistant's tag."""
    return tags.tag_url(tag_id) if as_tag else code


def labels_for(session: Session, animals: list[Animal], *, as_tag: bool = False) -> list[Label]:
    """Return everything a sheet of labels needs, in one pass.

    With `as_tag` the QR code is the Home Assistant tag of the animal, which a
    phone's camera opens in the companion app; without it, the add-on's code.
    """
    species = {item.id: item for item in session.scalars(select(Species))}
    labels: list[Label] = []
    for animal in animals:
        tag_id = tags.tag_id_for(animal)
        labels.append(
            Label(
                animal=animal,
                species=species.get(animal.species_id),
                code=code_for(animal),
                svg=qr_svg(_printed(code_for(animal), tag_id, as_tag)),
                tag_id=tag_id,
            )
        )
    return labels


@dataclass(frozen=True)
class PlaceLabel:
    """One place as its label shows it: a box, a terrarium, an incubator."""

    place: Enclosure
    where: str | None
    code: str
    svg: str
    tag_id: str = ""


def place_code_for(place: Enclosure) -> str:
    """Return the code printed on a place's label: the prefix and its name.

    The name, not the row number: it is what is written on the box already,
    it survives an export and a new install, and a person can type it.
    """
    return f"{PREFIX}{place.name}"


def parse_place_code(raw: str | None) -> str | None:
    """Return the place name a scanned or typed code names, or None."""
    text = (raw or "").strip()
    if text.upper().startswith(PREFIX):
        text = text[len(PREFIX) :].strip()
    return text[:64] or None


def find_place(session: Session, raw: str | None) -> Enclosure | None:
    """Return the place a code names, matching its name exactly or without case."""
    name = parse_place_code(raw)
    if name is None:
        return None
    exact = session.scalar(select(Enclosure).where(Enclosure.name == name))
    if exact is not None:
        return exact
    wanted = name.casefold()
    return next(
        (
            place
            for place in session.scalars(select(Enclosure).order_by(Enclosure.id))
            if place.name.casefold() == wanted
        ),
        None,
    )


def places_for(
    session: Session,
    cabinet: Cabinet | None = None,
    rack: Rack | None = None,
    *,
    as_tag: bool = False,
) -> list[PlaceLabel]:
    """Return the labels of every place in a cabinet, in a rack, or everywhere.

    A cabinet's places are its terrariums and incubators and every box of the
    racks standing in it, bottom level first and left to right along a level;
    a rack's boxes go shelf by shelf, left to right, the way they are stuck on.
    The labels of one cabinet or rack stay together: cabinets first, then the
    racks that stand on their own, then places that are in neither.
    """
    racks = {item.id: item for item in session.scalars(select(Rack))}
    cabinets = {item.id: item for item in session.scalars(select(Cabinet))}
    compartments = list(session.scalars(select(Compartment)))
    in_cabinet = {item.enclosure_id: item for item in compartments if item.enclosure_id}
    rack_home = {item.rack_id: item for item in compartments if item.rack_id}

    def where(place: Enclosure) -> str | None:
        if place.rack_id is not None and place.rack_id in racks:
            holder = racks[place.rack_id]
            return holder.label or holder.name
        compartment = in_cabinet.get(place.id)
        if compartment is not None and compartment.cabinet_id in cabinets:
            holder_cabinet = cabinets[compartment.cabinet_id]
            return holder_cabinet.label or holder_cabinet.name
        return None

    statement = select(Enclosure)
    if rack is not None:
        statement = statement.where(Enclosure.rack_id == rack.id)
    elif cabinet is not None:
        mine = [item for item in compartments if item.cabinet_id == cabinet.id]
        rack_ids = [item.rack_id for item in mine if item.rack_id]
        place_ids = [item.enclosure_id for item in mine if item.enclosure_id]
        statement = statement.where(Enclosure.id.in_(place_ids) | Enclosure.rack_id.in_(rack_ids))
    places = list(session.scalars(statement))

    def order(place: Enclosure) -> tuple[int, int, int, int, int, int, int, str]:
        compartment = in_cabinet.get(place.id) or rack_home.get(place.rack_id or -1)
        if compartment is not None:
            group, holder = 0, compartment.cabinet_id
            level, bay = compartment.level, compartment.column
        elif place.rack_id is not None:
            group, holder, level, bay = 1, place.rack_id, 0, 0
        else:
            group, holder, level, bay = 2, 0, 0, 0
        return (
            group,
            holder,
            level,
            bay,
            place.rack_id or 0,
            place.shelf or 0,
            place.column or 0,
            place.name,
        )

    places.sort(key=order)
    return [
        PlaceLabel(
            place=place,
            where=where(place),
            code=place_code_for(place),
            svg=qr_svg(_printed(place_code_for(place), tags.tag_id_for(place), as_tag)),
            tag_id=tags.tag_id_for(place),
        )
        for place in places
    ]


__all__ = [
    "PREFIX",
    "Label",
    "PlaceLabel",
    "code_for",
    "find",
    "find_place",
    "labels_for",
    "parse_code",
    "parse_place_code",
    "place_code_for",
    "places_for",
    "qr_svg",
]
