"""The breeder behind the collection: name, contacts and logo.

What a keeper sends out carries their name - the certificate of origin, the
record card, a label on a box, an advert, the price list at a show - and,
once they have one, their logo. All of it is one row, written on the page
*My breeding* and read wherever something is printed or shown.

The logo is stored as a PNG with a clear background, no larger than
MAX_SIDE on its longer side, in the database itself. An upload is turned
into that once: a photo or a scan is read whatever its format, turned the
right way up, the plain white round it made clear when asked (a flood from
the edges, so white inside the drawing stays), and cropped to what is left.
The sizes screens and documents ask for are made from it on demand and kept
in memory, keyed by the logo itself, so a new logo is never shown stale.
"""

from __future__ import annotations

import hashlib
import io
import threading
from dataclasses import dataclass
from typing import Any, Final

import pillow_heif
from PIL import Image, ImageDraw, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db import session_scope
from app.i18n import N_, gettext
from app.models import BreederProfile
from app.settings import get_settings

pillow_heif.register_heif_opener()

MAX_SIDE: Final[int] = 1600
MAX_UPLOAD: Final[int] = 15 * 1024 * 1024
SIZES: Final[frozenset[int]] = frozenset({64, 160, 320, 640, 1200})
# How far from white a pixel at the edge may be and still count as background.
WHITE_TOLERANCE: Final[int] = 60
FIELDS: Final[dict[str, int]] = {
    "name": 128,
    "tagline": 128,
    "phone": 64,
    "email": 128,
    "web": 256,
    "place": 128,
}

ERROR_IMAGE: Final[str] = N_(
    "That file is not a picture this can read. Send a PNG, JPEG, WEBP or HEIC."
)
ERROR_LARGE: Final[str] = N_("That picture is larger than 15 MB.")


class BrandingError(ValueError):
    """A logo that cannot be used."""


@dataclass(frozen=True)
class Brand:
    """What the panel and the documents need to know, without the database."""

    name: str
    tagline: str
    phone: str
    email: str
    web: str
    place: str
    logo: bytes | None

    @property
    def has_logo(self) -> bool:
        """Whether there is a logo to show."""
        return self.logo is not None

    @property
    def version(self) -> str:
        """A short fingerprint of the logo, for an address that changes with it."""
        return hashlib.sha1(self.logo, usedforsecurity=False).hexdigest()[:10] if self.logo else ""

    @property
    def contacts(self) -> list[str]:
        """The ways to reach the breeder, in the order they are printed."""
        return [value for value in (self.phone, self.email, self.web, self.place) if value]

    @property
    def signature(self) -> str:
        """The name with the contacts after it, one line."""
        return " · ".join(part for part in (self.name, *self.contacts) if part)


EMPTY: Final[Brand] = Brand("", "", "", "", "", "", None)

_lock = threading.Lock()
# Kept with the database it was read from, so a second database (a test, a
# restored backup) never shows the first one's breeder.
_kept: tuple[str, Brand] | None = None
_sized: dict[tuple[str, int], bytes] = {}


def profile(session: Session) -> BreederProfile:
    """Return the one profile row, made empty on first use."""
    found = session.scalar(select(BreederProfile).order_by(BreederProfile.id).limit(1))
    if found is None:
        found = BreederProfile()
        session.add(found)
        session.flush()
    return found


def _brand_of(row: BreederProfile | None) -> Brand:
    fallback = get_settings().breeder_name
    if row is None:
        return Brand(fallback, "", "", "", "", "", None)
    return Brand(
        name=row.name or fallback,
        tagline=row.tagline or "",
        phone=row.phone or "",
        email=row.email or "",
        web=row.web or "",
        place=row.place or "",
        logo=row.logo_png,
    )


def current() -> Brand:
    """Return the breeder as last saved; read once, then kept until a save."""
    global _kept
    key = str(get_settings().database_path)
    with _lock:
        if _kept is not None and _kept[0] == key:
            return _kept[1]
    try:
        with session_scope() as session:
            row = session.scalar(select(BreederProfile).order_by(BreederProfile.id).limit(1))
            found = _brand_of(row)
    except SQLAlchemyError:
        return _brand_of(None)
    with _lock:
        _kept = (key, found)
    return found


def forget() -> None:
    """Drop what is kept, after the profile was written."""
    global _kept
    with _lock:
        _kept = None
        _sized.clear()


def brand_of(session: Session) -> Brand:
    """Return the breeder read in this session, for a document being made now."""
    return _brand_of(session.scalar(select(BreederProfile).order_by(BreederProfile.id).limit(1)))


def save_fields(session: Session, form: dict[str, object]) -> BreederProfile:
    """Write the name and contacts; an empty field clears it."""
    row = profile(session)
    for key, limit in FIELDS.items():
        value = " ".join(str(form.get(key) or "").split())[:limit]
        setattr(row, key, value or None)
    session.flush()
    return row


def _clear_white(image: Image.Image) -> Image.Image:
    """Make the plain white round a drawing clear, from the edges inwards."""
    marked = image.copy()
    width, height = marked.size
    marker = (255, 0, 255, 0)
    seeds = [
        (0, 0),
        (width - 1, 0),
        (0, height - 1),
        (width - 1, height - 1),
        (width // 2, 0),
        (width // 2, height - 1),
        (0, height // 2),
        (width - 1, height // 2),
    ]
    for seed in seeds:
        red, green, blue, alpha = marked.getpixel(seed)  # type: ignore[misc]
        light = min(red, green, blue) >= 255 - WHITE_TOLERANCE and alpha > 0
        if light:
            ImageDraw.floodfill(marked, seed, marker, thresh=WHITE_TOLERANCE)
    pixels = marked.load()
    if pixels is None:
        return image
    for y in range(height):
        for x in range(width):
            if pixels[x, y] == marker:
                pixels[x, y] = (255, 255, 255, 0)
    return marked


def prepare_logo(data: bytes, *, clear_white: bool) -> bytes:
    """Turn an uploaded picture into the stored logo: a cropped PNG, clear behind."""
    if len(data) > MAX_UPLOAD:
        raise BrandingError(gettext(ERROR_LARGE))
    try:
        with Image.open(io.BytesIO(data)) as opened:
            opened.load()
            image = ImageOps.exif_transpose(opened).convert("RGBA")
    except (UnidentifiedImageError, OSError, ValueError) as error:
        raise BrandingError(gettext(ERROR_IMAGE)) from error
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    if clear_white:
        image = _clear_white(image)
    box = image.getchannel("A").getbbox()
    if box is not None:
        image = image.crop(box)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def save_logo(session: Session, data: bytes, *, clear_white: bool) -> BreederProfile:
    """Store a new logo."""
    row = profile(session)
    row.logo_png = prepare_logo(data, clear_white=clear_white)
    session.flush()
    return row


def remove_logo(session: Session) -> None:
    """Forget the logo; the name stays."""
    profile(session).logo_png = None
    session.flush()


def sized(brand: Brand, side: int) -> bytes | None:
    """Return the logo no larger than `side` on its longer side, as a PNG."""
    if brand.logo is None:
        return None
    side = min(SIZES, key=lambda size: abs(size - side))
    key = (brand.version, side)
    with _lock:
        if key in _sized:
            return _sized[key]
    with Image.open(io.BytesIO(brand.logo)) as opened:
        image = opened.convert("RGBA")
    image.thumbnail((side, side))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    made = buffer.getvalue()
    with _lock:
        _sized[key] = made
    return made


def stamp_pdf(sheet: Any, brand: Brand, *, height_mm: float = 22.0) -> float:  # noqa: ANN401
    """Put the logo at the top right of the current page; return its width, 0 without one."""
    data = sized(brand, 640)
    if data is None:
        return 0.0
    width = height_mm * aspect(brand)
    sheet.image(
        io.BytesIO(data),
        x=sheet.w - sheet.r_margin - width,
        y=sheet.t_margin,
        h=height_mm,
    )
    return width


def aspect(brand: Brand) -> float:
    """Width over height of the logo, 1 without one."""
    if brand.logo is None:
        return 1.0
    with Image.open(io.BytesIO(brand.logo)) as opened:
        width, height = opened.size
    return width / height if height else 1.0


__all__ = [
    "EMPTY",
    "FIELDS",
    "Brand",
    "BrandingError",
    "aspect",
    "brand_of",
    "current",
    "forget",
    "prepare_logo",
    "profile",
    "remove_logo",
    "save_fields",
    "save_logo",
    "sized",
    "stamp_pdf",
]
