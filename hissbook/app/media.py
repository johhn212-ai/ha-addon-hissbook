"""Photos and paperwork: what may be uploaded, what is kept, what is served.

A keeper photographs an animal with a phone, and a phone takes HEIC at twelve
megapixels. Keeping that is pointless — nobody looks at a snake at full
resolution — and serving it over a home network to a phone is worse. So every
picture is re-encoded to WebP at most 1600 px on its long edge, with a 400 px
thumbnail beside it for lists, and the original is not kept at all.

Three decisions here are worth stating, because each is a departure from the
obvious way of doing it:

*The type is read from the bytes, not from the browser.* A MIME allowlist that
trusts the ``Content-Type`` the client sent is not a check: iOS sends
``image/heic`` from the photo library and ``application/octet-stream`` from
Files for the same picture, and anything at all can be typed by hand. The first
bytes of a file say what it is.

*Orientation is applied before the metadata is thrown away.* A phone does not
rotate the pixels; it writes an EXIF tag saying which way up the camera was.
Stripping EXIF without acting on it first is how every portrait photograph ends
up lying on its side.

*The stored path is relative to the media folder.* The folder is an add-on
option and a keeper moves it — a new NAS, a different share name — and an
absolute path in a row would then point nowhere. Only ``{uid}/{uuid}.webp`` is
kept, resolved against the option at the moment it is read.

Nothing here may bring the panel down. A share that is not mounted is a
translated 503 on the upload and a placeholder in the gallery; the rest of the
screen carries on.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from http import HTTPStatus
from io import BytesIO
from pathlib import Path
from typing import Final
from uuid import uuid4

import pillow_heif
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.enums import DocumentKind
from app.models import Animal, Document
from app.settings import Settings, get_settings

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

# HEIC is not a format Pillow reads on its own; this teaches it to.
pillow_heif.register_heif_opener()

MAX_BYTES: Final[int] = 15 * 1024 * 1024
# The long edge of what is kept, and of the thumbnail beside it.
FULL_EDGE_PX: Final[int] = 1600
THUMB_EDGE_PX: Final[int] = 400
# A picture whose pixel count is beyond this is refused rather than decoded: a
# small file can describe an enormous image, and decoding it is what fills the
# memory of the machine the add-on runs on.
MAX_PIXELS: Final[int] = 60_000_000
WEBP_QUALITY: Final[int] = 82
# Slowest, smallest. A photograph is encoded once and served many times.
WEBP_EFFORT: Final[int] = 6

WEBP_MIME: Final[str] = "image/webp"
PDF_MIME: Final[str] = "application/pdf"
THUMB_MARK: Final[str] = "-thumb"

# The folder for one animal is named after its uid, which this application
# generates. The pattern is insurance against a path being built out of a row
# somebody else wrote.
SAFE_UID: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$")
STORED_NAME: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z0-9._/-]{1,512}$")

# HEIF brands that hold a still picture. The sequence brands (``hevc``,
# ``msf1``) are live photos; the first frame of one is a photograph and is kept.
HEIF_BRANDS: Final[frozenset[bytes]] = frozenset(
    {b"heic", b"heix", b"heim", b"heis", b"hevc", b"hevx", b"hevm", b"hevs", b"mif1", b"msf1"}
)


class MediaError(Exception):
    """Something about this upload means it cannot be kept."""

    status: HTTPStatus = HTTPStatus.BAD_REQUEST


class TooLargeError(MediaError):
    """The file, or the picture inside it, is beyond what is accepted."""

    status = HTTPStatus.REQUEST_ENTITY_TOO_LARGE


class UnsupportedTypeError(MediaError):
    """The bytes are not one of the types that may be kept."""

    status = HTTPStatus.UNSUPPORTED_MEDIA_TYPE


class ShareUnavailableError(MediaError):
    """The storage share cannot be written to right now."""

    status = HTTPStatus.SERVICE_UNAVAILABLE


@dataclass(frozen=True)
class Shown:
    """One kept file as a screen needs it."""

    document: Document
    present: bool

    @property
    def is_image(self) -> bool:
        """Whether this is a picture rather than paperwork."""
        return self.document.mime == WEBP_MIME


def sniff(raw: bytes) -> str | None:
    """Return the media type the bytes actually are, or None if it is not kept.

    Only the types listed in the specification are recognised. Everything else,
    including a picture format this application has no business storing, is
    None and is refused.
    """
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if raw.startswith(b"RIFF") and raw[8:12] == b"WEBP":
        return WEBP_MIME
    if raw.startswith(b"%PDF-"):
        return PDF_MIME
    if raw[4:8] == b"ftyp" and raw[8:12] in HEIF_BRANDS:
        return "image/heic"
    return None


def folder(settings: Settings | None = None) -> Path:
    """Return the folder the pictures live in."""
    return Path((settings or get_settings()).media_path)


def share_ready(settings: Settings | None = None) -> bool:
    """Whether the media folder can be written to at all.

    Asked before a gallery is drawn, so that a NAS which is asleep produces one
    sentence on the screen rather than a broken image for every photograph.
    """
    try:
        target = folder(settings)
        target.mkdir(parents=True, exist_ok=True)
    except OSError:
        return False
    return target.is_dir()


def _resolve(relative: str, settings: Settings | None = None) -> Path:
    """Return the full path of a stored file, refusing one that escapes the folder."""
    if not STORED_NAME.match(relative) or ".." in relative.split("/"):
        message = f"stored path is not one this application writes: {relative!r}"
        raise ValueError(message)
    root = folder(settings)
    return root / relative


def file_for(document: Document, settings: Settings | None = None) -> Path:
    """Return where this document is kept."""
    return _resolve(document.path, settings)


def thumb_name(relative: str) -> str:
    """Return the name of the thumbnail belonging to a stored picture."""
    stem, _, suffix = relative.rpartition(".")
    return f"{stem}{THUMB_MARK}.{suffix}"


def thumb_for(document: Document, settings: Settings | None = None) -> Path | None:
    """Return where this document's thumbnail is kept, if it has one."""
    if document.mime != WEBP_MIME:
        return None
    return _resolve(thumb_name(document.path), settings)


def present(document: Document, settings: Settings | None = None) -> bool:
    """Whether the file behind this row is actually there."""
    try:
        return file_for(document, settings).is_file()
    except (OSError, ValueError):
        return False


def _decode(raw: bytes) -> Image.Image:
    """Open a picture, upright, without its metadata attached."""
    try:
        opened = Image.open(BytesIO(raw))
    except (UnidentifiedImageError, OSError, ValueError) as error:
        message = f"the picture could not be read: {error}"
        raise UnsupportedTypeError(message) from error

    width, height = opened.size
    if width * height > MAX_PIXELS:
        opened.close()
        message = f"the picture is {width}x{height}, beyond {MAX_PIXELS} pixels"
        raise TooLargeError(message)

    try:
        upright = ImageOps.exif_transpose(opened) or opened
    except (OSError, ValueError) as error:
        message = f"the picture could not be turned upright: {error}"
        raise UnsupportedTypeError(message) from error

    if upright.mode in {"RGB", "RGBA"}:
        return upright
    wants_alpha = upright.mode in {"LA", "PA", "RGBa"} or (
        upright.mode == "P" and "transparency" in upright.info
    )
    return upright.convert("RGBA" if wants_alpha else "RGB")


def decode_picture(raw: bytes) -> Image.Image:
    """Open an uploaded photograph that is only looked at, under the same limits.

    The checks are those of :func:`store`: how many bytes, what they really
    are, and how many pixels they unfold into.
    """
    if len(raw) > MAX_BYTES:
        message = f"the file is {len(raw)} bytes, beyond {MAX_BYTES}"
        raise TooLargeError(message)
    if sniff(raw) in {None, PDF_MIME}:
        message = "the bytes are not a picture"
        raise UnsupportedTypeError(message)
    return _decode(raw)


def _write_webp(image: Image.Image, edge: int, target: Path) -> int:
    """Write the picture, shrunk to fit the edge, with nothing else in the file."""
    copy = image.copy()
    copy.thumbnail((edge, edge), Image.Resampling.LANCZOS)
    part = target.with_name(f".{target.name}.part")
    part.unlink(missing_ok=True)
    try:
        copy.save(
            part,
            format="WEBP",
            quality=WEBP_QUALITY,
            method=WEBP_EFFORT,
            # Empty rather than absent: Pillow otherwise carries whatever the
            # camera wrote straight through into the file it saves.
            exif=b"",
            xmp=b"",
            icc_profile=None,
        )
        size = part.stat().st_size
        part.replace(target)
    except (OSError, ValueError):
        part.unlink(missing_ok=True)
        raise
    return size


def store(
    session: Session,
    animal: Animal,
    raw: bytes,
    original_name: str,
    kind: DocumentKind,
    settings: Settings | None = None,
    clutch_id: int | None = None,
) -> Document:
    """Keep one uploaded file against one animal and return its row.

    The checks run cheapest first: the length of the bytes, then what they are,
    then whether the share will take them. Nothing is written to the database
    unless the file is on the share, and nothing is left on the share if the
    write only half worked.
    """
    if not raw:
        message = "the upload is empty"
        raise UnsupportedTypeError(message)
    if len(raw) > MAX_BYTES:
        message = f"the file is {len(raw)} bytes, beyond {MAX_BYTES}"
        raise TooLargeError(message)

    mime = sniff(raw)
    if mime is None:
        message = "the bytes are not a picture or a PDF this application keeps"
        raise UnsupportedTypeError(message)
    if mime == PDF_MIME and kind is DocumentKind.PHOTO:
        message = "a PDF is paperwork, not a photograph"
        raise UnsupportedTypeError(message)

    if not SAFE_UID.match(animal.uid):
        message = f"the animal's identifier cannot be a folder name: {animal.uid!r}"
        raise ValueError(message)

    if not share_ready(settings):
        message = f"{folder(settings)} cannot be written to"
        raise ShareUnavailableError(message)

    home = folder(settings) / animal.uid
    name = uuid4().hex
    written: list[Path] = []
    try:
        home.mkdir(parents=True, exist_ok=True)
        if mime == PDF_MIME:
            target = home / f"{name}.pdf"
            part = target.with_name(f".{target.name}.part")
            part.write_bytes(raw)
            part.replace(target)
            written.append(target)
            size = target.stat().st_size
            stored_mime = PDF_MIME
        else:
            picture = _decode(raw)
            try:
                target = home / f"{name}.webp"
                size = _write_webp(picture, FULL_EDGE_PX, target)
                written.append(target)
                thumb = home / thumb_name(target.name)
                _write_webp(picture, THUMB_EDGE_PX, thumb)
                written.append(thumb)
            finally:
                picture.close()
            stored_mime = WEBP_MIME
    except OSError as error:
        for item in written:
            item.unlink(missing_ok=True)
        _LOGGER.warning("Could not keep %s for %s: %s", original_name, animal.uid, error)
        message = f"{home} could not be written to: {error}"
        raise ShareUnavailableError(message) from error
    except MediaError:
        for item in written:
            item.unlink(missing_ok=True)
        raise

    document = Document(
        animal_id=animal.id,
        clutch_id=clutch_id,
        kind=kind,
        path=f"{animal.uid}/{target.name}",
        original_name=original_name[:255],
        mime=stored_mime,
        size=size,
    )
    session.add(document)
    session.flush()
    _LOGGER.info("Kept %s as %s (%s bytes)", original_name, document.path, size)
    return document


# Pictures kept for something that is not an animal yet - an offer, a plan.
PLANS_FOLDER: Final[str] = "plans"
SAFE_FOLDER: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


@dataclass(frozen=True)
class Stored:
    """A picture written to the share: where, as what, how large."""

    path: str
    mime: str
    size: int


def store_picture(
    raw: bytes, original_name: str, owner: str, settings: Settings | None = None
) -> Stored:
    """Keep one picture under `plans/<owner>/` and its thumbnail, and say where.

    The same checks as an animal's photograph, cheapest first, and the same
    promise: nothing half written is left on the share. A PDF is refused; a
    plan's paperwork is the animal's once it is one.
    """
    if not raw:
        message = "the upload is empty"
        raise UnsupportedTypeError(message)
    if len(raw) > MAX_BYTES:
        message = f"the file is {len(raw)} bytes, beyond {MAX_BYTES}"
        raise TooLargeError(message)
    mime = sniff(raw)
    if mime is None or mime == PDF_MIME:
        message = "the bytes are not a picture this application keeps"
        raise UnsupportedTypeError(message)
    if not SAFE_FOLDER.match(owner):
        message = f"the owner cannot be a folder name: {owner!r}"
        raise ValueError(message)
    if not share_ready(settings):
        message = f"{folder(settings)} cannot be written to"
        raise ShareUnavailableError(message)
    home = folder(settings) / PLANS_FOLDER / owner
    name = uuid4().hex
    written: list[Path] = []
    try:
        home.mkdir(parents=True, exist_ok=True)
        picture = _decode(raw)
        try:
            target = home / f"{name}.webp"
            size = _write_webp(picture, FULL_EDGE_PX, target)
            written.append(target)
            thumb = home / thumb_name(target.name)
            _write_webp(picture, THUMB_EDGE_PX, thumb)
            written.append(thumb)
        finally:
            picture.close()
    except OSError as error:
        for item in written:
            item.unlink(missing_ok=True)
        _LOGGER.warning("Could not keep %s for %s: %s", original_name, owner, error)
        message = f"{home} could not be written to: {error}"
        raise ShareUnavailableError(message) from error
    except MediaError:
        for item in written:
            item.unlink(missing_ok=True)
        raise
    return Stored(path=f"{PLANS_FOLDER}/{owner}/{target.name}", mime=WEBP_MIME, size=size)


def picture_path(relative: str, *, thumbnail: bool, settings: Settings | None = None) -> Path:
    """Return where a kept picture or its thumbnail is, refusing a path not written here."""
    return _resolve(thumb_name(relative) if thumbnail else relative, settings)


def forget_picture(relative: str, settings: Settings | None = None) -> None:
    """Delete a kept picture and its thumbnail, if the share is there."""
    for thumbnail in (False, True):
        try:
            picture_path(relative, thumbnail=thumbnail, settings=settings).unlink(missing_ok=True)
        except (OSError, ValueError) as error:
            _LOGGER.warning("Left %s on the share: %s", relative, error)


def remove(session: Session, document: Document, settings: Settings | None = None) -> None:
    """Forget a document, and delete its files if the share is there.

    The row goes either way. A keeper tidying up while the NAS is asleep would
    otherwise be told to come back later, and the alternative — a row pointing
    at a file nobody can reach — is worse than a file nobody has a row for.
    """
    for path in (file_for(document, settings), thumb_for(document, settings)):
        if path is None:
            continue
        try:
            path.unlink(missing_ok=True)
        except OSError as error:
            _LOGGER.warning("Left %s on the share: %s", path, error)
    session.delete(document)
    session.flush()


def _listed(
    session: Session, animal_id: int, kinds: set[DocumentKind], settings: Settings | None
) -> list[Shown]:
    statement = (
        select(Document)
        .where(Document.animal_id == animal_id, Document.kind.in_(kinds))
        .order_by(Document.created_at.desc(), Document.id.desc())
    )
    return [
        Shown(document=document, present=present(document, settings))
        for document in session.scalars(statement)
    ]


def clutch_photos(
    session: Session, clutch_id: int, settings: Settings | None = None
) -> list[Shown]:
    """Return the photographs kept against one clutch, newest first."""
    statement = (
        select(Document)
        .where(Document.clutch_id == clutch_id, Document.kind == DocumentKind.PHOTO)
        .order_by(Document.created_at.desc(), Document.id.desc())
    )
    return [
        Shown(document=document, present=present(document, settings))
        for document in session.scalars(statement)
    ]


def photos_for(session: Session, animal_id: int, settings: Settings | None = None) -> list[Shown]:
    """Return the animal's photographs, newest first."""
    return _listed(session, animal_id, {DocumentKind.PHOTO}, settings)


def papers_for(session: Session, animal_id: int, settings: Settings | None = None) -> list[Shown]:
    """Return the animal's paperwork, newest first."""
    kinds = {kind for kind in DocumentKind if kind is not DocumentKind.PHOTO}
    return _listed(session, animal_id, kinds, settings)


def cover(session: Session, animal_id: int, settings: Settings | None = None) -> Shown | None:
    """Return the photograph that stands for this animal in a list.

    The newest one that is actually on the share. There is no way to pick a
    favourite yet, and the most recent photograph of a growing animal is the
    one that looks like it.
    """
    for shown in photos_for(session, animal_id, settings):
        if shown.present:
            return shown
    return None


def cover_ids(session: Session, animal_ids: list[int]) -> dict[int, int]:
    """Return the newest photograph of each animal named, as one query.

    A list of fifty animals must not become fifty stat calls against a NAS that
    may be asleep, so nothing here touches the share: the caller asks once
    whether the share is there at all, and a row whose file has gone missing
    shows an empty frame rather than holding the page up.
    """
    if not animal_ids:
        return {}
    statement = (
        select(Document.animal_id, func.max(Document.id))
        .where(Document.animal_id.in_(animal_ids), Document.kind == DocumentKind.PHOTO)
        .group_by(Document.animal_id)
    )
    return dict(session.execute(statement).all())  # type: ignore[arg-type]


__all__ = [
    "MAX_BYTES",
    "MediaError",
    "ShareUnavailableError",
    "Shown",
    "TooLargeError",
    "UnsupportedTypeError",
    "cover",
    "cover_ids",
    "decode_picture",
    "file_for",
    "folder",
    "papers_for",
    "photos_for",
    "present",
    "remove",
    "share_ready",
    "sniff",
    "store",
    "thumb_for",
]
