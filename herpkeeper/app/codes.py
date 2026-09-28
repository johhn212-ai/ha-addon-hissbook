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

from app.models import Animal, Species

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
    screen.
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
        f'<svg viewBox="0 0 {width} {width}" role="img">',
        1,
    )


def labels_for(session: Session, animals: list[Animal]) -> list[Label]:
    """Return everything a sheet of labels needs, in one pass."""
    species = {item.id: item for item in session.scalars(select(Species))}
    return [
        Label(
            animal=animal,
            species=species.get(animal.species_id),
            code=code_for(animal),
            svg=qr_svg(code_for(animal)),
        )
        for animal in animals
    ]


__all__ = ["PREFIX", "Label", "code_for", "find", "labels_for", "parse_code", "qr_svg"]
