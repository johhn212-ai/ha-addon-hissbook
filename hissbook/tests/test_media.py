"""Keeping a photograph: what is accepted, what it becomes, what is refused.

The picture a phone takes is the case that matters, so the fixtures here are
built the way a phone builds one: HEIC, oversized, and carrying an orientation
tag that says the camera was held on its side. A test that only ever feeds in a
tidy 100x100 PNG proves nothing about the one file a keeper actually uploads.
"""

from __future__ import annotations

import io
from pathlib import Path

import pillow_heif
import pytest
from PIL import Image
from sqlalchemy.orm import Session

from app import media
from app.enums import DocumentKind
from app.models import Animal, Document, Species
from app.settings import Settings

pillow_heif.register_heif_opener()

# EXIF orientation 6: the camera was rotated, so the picture is stored on its
# side and the viewer is told to turn it a quarter turn clockwise.
ORIENTATION_RIGHT: int = 6


def _settings(root: Path) -> Settings:
    return Settings(media_path=root)


def _animal(session: Session, uid: str = "PR-0001") -> Animal:
    species = session.query(Species).order_by(Species.id).first()
    assert species is not None
    animal = Animal(uid=uid, species_id=species.id)
    session.add(animal)
    session.flush()
    return animal


def _png(width: int = 2400, height: int = 1200, colour: str = "#3d7a4f") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), colour).save(buffer, format="PNG")
    return buffer.getvalue()


def _jpeg_on_its_side(width: int = 1200, height: int = 900) -> bytes:
    """A landscape picture that an upright viewer must show as a portrait."""
    picture = Image.new("RGB", (width, height), "#8a3f13")
    exif = picture.getexif()
    exif[274] = ORIENTATION_RIGHT
    buffer = io.BytesIO()
    picture.save(buffer, format="JPEG", exif=exif, quality=90)
    return buffer.getvalue()


def _heic(width: int = 2000, height: int = 1500) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "#96620f").save(buffer, format="HEIF", quality=60)
    return buffer.getvalue()


def _pdf() -> bytes:
    """The smallest thing that is unmistakably a PDF."""
    return b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"


def test_the_type_is_read_from_the_bytes_not_from_the_name() -> None:
    assert media.sniff(_png()) == "image/png"
    assert media.sniff(_jpeg_on_its_side()) == "image/jpeg"
    assert media.sniff(_heic()) == "image/heic"
    assert media.sniff(_pdf()) == "application/pdf"


def test_something_that_is_not_a_picture_is_not_a_picture() -> None:
    assert media.sniff(b"") is None
    assert media.sniff(b"GIF89a" + b"\x00" * 32) is None
    assert media.sniff(b"<html><body>hello</body></html>") is None
    assert media.sniff(b"MZ\x90\x00" + b"\x00" * 32) is None


def test_a_phone_photograph_becomes_a_webp_with_a_thumbnail(
    seeded_session: Session, tmp_path: Path
) -> None:
    settings = _settings(tmp_path / "media")
    animal = _animal(seeded_session)

    document = media.store(
        seeded_session, animal, _heic(), "IMG_4021.HEIC", DocumentKind.PHOTO, settings
    )

    assert document.mime == media.WEBP_MIME
    assert document.original_name == "IMG_4021.HEIC"
    assert document.path.startswith(f"{animal.uid}/")
    full = media.file_for(document, settings)
    thumb = media.thumb_for(document, settings)
    assert thumb is not None
    assert full.is_file()
    assert thumb.is_file()
    with Image.open(full) as kept:
        assert kept.format == "WEBP"
        assert max(kept.size) == media.FULL_EDGE_PX
    with Image.open(thumb) as small:
        assert max(small.size) == media.THUMB_EDGE_PX


def test_a_picture_smaller_than_the_limit_is_not_blown_up(
    seeded_session: Session, tmp_path: Path
) -> None:
    settings = _settings(tmp_path / "media")
    animal = _animal(seeded_session)

    document = media.store(
        seeded_session, animal, _png(600, 400), "small.png", DocumentKind.PHOTO, settings
    )

    with Image.open(media.file_for(document, settings)) as kept:
        assert kept.size == (600, 400)


def test_a_photograph_taken_sideways_is_stored_upright(
    seeded_session: Session, tmp_path: Path
) -> None:
    """The tag is acted on before it is thrown away, or every portrait lies down."""
    settings = _settings(tmp_path / "media")
    animal = _animal(seeded_session)

    document = media.store(
        seeded_session, animal, _jpeg_on_its_side(), "IMG_1.JPG", DocumentKind.PHOTO, settings
    )

    with Image.open(media.file_for(document, settings)) as kept:
        width, height = kept.size
    assert height > width


def test_nothing_the_camera_wrote_survives_into_the_stored_file(
    seeded_session: Session, tmp_path: Path
) -> None:
    """A photograph of an animal carries where the animal is kept. It should not."""
    settings = _settings(tmp_path / "media")
    animal = _animal(seeded_session)

    document = media.store(
        seeded_session, animal, _jpeg_on_its_side(), "IMG_2.JPG", DocumentKind.PHOTO, settings
    )

    with Image.open(media.file_for(document, settings)) as kept:
        assert not dict(kept.getexif())
        assert "exif" not in kept.info
        assert "xmp" not in kept.info
        assert "icc_profile" not in kept.info


def test_a_file_beyond_the_limit_is_refused_before_it_is_decoded(
    seeded_session: Session, tmp_path: Path
) -> None:
    settings = _settings(tmp_path / "media")
    animal = _animal(seeded_session)

    with pytest.raises(media.TooLargeError):
        media.store(
            seeded_session,
            animal,
            b"\xff\xd8\xff" + b"\x00" * media.MAX_BYTES,
            "huge.jpg",
            DocumentKind.PHOTO,
            settings,
        )

    assert not list((tmp_path / "media").rglob("*"))


def test_a_small_file_describing_an_enormous_picture_is_refused(
    seeded_session: Session, tmp_path: Path
) -> None:
    """A bomb is a few kilobytes on the wire and gigabytes in memory."""
    settings = _settings(tmp_path / "media")
    animal = _animal(seeded_session)
    edge = 1 + int(media.MAX_PIXELS**0.5)
    buffer = io.BytesIO()
    Image.new("L", (edge, edge)).save(buffer, format="PNG")
    assert len(buffer.getvalue()) < 1024 * 1024

    with pytest.raises(media.TooLargeError):
        media.store(
            seeded_session, animal, buffer.getvalue(), "bomb.png", DocumentKind.PHOTO, settings
        )


def test_a_type_that_is_not_kept_is_refused(seeded_session: Session, tmp_path: Path) -> None:
    settings = _settings(tmp_path / "media")
    animal = _animal(seeded_session)

    with pytest.raises(media.UnsupportedTypeError):
        media.store(
            seeded_session, animal, b"GIF89a" + b"\x00" * 64, "a.gif", DocumentKind.PHOTO, settings
        )


def test_a_jpeg_header_over_rubbish_does_not_reach_the_share(
    seeded_session: Session, tmp_path: Path
) -> None:
    """Sniffing says it is a JPEG; decoding says otherwise, and nothing is kept."""
    settings = _settings(tmp_path / "media")
    animal = _animal(seeded_session)

    with pytest.raises(media.UnsupportedTypeError):
        media.store(
            seeded_session,
            animal,
            b"\xff\xd8\xff" + b"not actually a picture" * 16,
            "liar.jpg",
            DocumentKind.PHOTO,
            settings,
        )

    assert not list((tmp_path / "media" / animal.uid).glob("*.webp"))


def test_a_pdf_is_kept_as_it_stands_and_has_no_thumbnail(
    seeded_session: Session, tmp_path: Path
) -> None:
    settings = _settings(tmp_path / "media")
    animal = _animal(seeded_session)
    raw = _pdf()

    document = media.store(seeded_session, animal, raw, "puvod.pdf", DocumentKind.ORIGIN, settings)

    assert document.mime == media.PDF_MIME
    assert media.file_for(document, settings).read_bytes() == raw
    assert media.thumb_for(document, settings) is None


def test_a_pdf_cannot_be_filed_as_a_photograph(seeded_session: Session, tmp_path: Path) -> None:
    settings = _settings(tmp_path / "media")
    animal = _animal(seeded_session)

    with pytest.raises(media.UnsupportedTypeError):
        media.store(seeded_session, animal, _pdf(), "x.pdf", DocumentKind.PHOTO, settings)


def test_a_share_that_is_not_there_is_a_refusal_and_not_a_traceback(
    seeded_session: Session, tmp_path: Path
) -> None:
    blocked = tmp_path / "wall"
    blocked.write_text("this is a file, not a folder", encoding="utf-8")
    settings = _settings(blocked / "media")
    animal = _animal(seeded_session)

    assert not media.share_ready(settings)
    with pytest.raises(media.ShareUnavailableError):
        media.store(seeded_session, animal, _png(), "a.png", DocumentKind.PHOTO, settings)


def test_a_row_whose_file_has_gone_is_shown_rather_than_hidden(
    seeded_session: Session, tmp_path: Path
) -> None:
    """A NAS that is asleep must not make photographs disappear from the record."""
    settings = _settings(tmp_path / "media")
    animal = _animal(seeded_session)
    document = media.store(seeded_session, animal, _png(), "a.png", DocumentKind.PHOTO, settings)
    media.file_for(document, settings).unlink()

    shown = media.photos_for(seeded_session, animal.id, settings)

    assert len(shown) == 1
    assert not shown[0].present
    assert media.cover(seeded_session, animal.id, settings) is None


def test_the_newest_photograph_is_the_one_that_stands_for_the_animal(
    seeded_session: Session, tmp_path: Path
) -> None:
    settings = _settings(tmp_path / "media")
    animal = _animal(seeded_session)
    media.store(
        seeded_session, animal, _png(colour="#111111"), "old.png", DocumentKind.PHOTO, settings
    )
    newest = media.store(
        seeded_session, animal, _png(colour="#eeeeee"), "new.png", DocumentKind.PHOTO, settings
    )

    chosen = media.cover(seeded_session, animal.id, settings)

    assert chosen is not None
    assert chosen.document.id == newest.id
    assert media.cover_ids(seeded_session, [animal.id]) == {animal.id: newest.id}


def test_paperwork_and_photographs_are_kept_apart(seeded_session: Session, tmp_path: Path) -> None:
    settings = _settings(tmp_path / "media")
    animal = _animal(seeded_session)
    media.store(seeded_session, animal, _png(), "photo.png", DocumentKind.PHOTO, settings)
    media.store(seeded_session, animal, _pdf(), "invoice.pdf", DocumentKind.INVOICE, settings)

    assert [
        item.document.kind for item in media.photos_for(seeded_session, animal.id, settings)
    ] == [DocumentKind.PHOTO]
    assert [
        item.document.kind for item in media.papers_for(seeded_session, animal.id, settings)
    ] == [DocumentKind.INVOICE]


def test_removing_a_document_takes_both_files_with_it(
    seeded_session: Session, tmp_path: Path
) -> None:
    settings = _settings(tmp_path / "media")
    animal = _animal(seeded_session)
    document = media.store(seeded_session, animal, _png(), "a.png", DocumentKind.PHOTO, settings)
    full = media.file_for(document, settings)
    thumb = media.thumb_for(document, settings)
    assert thumb is not None

    media.remove(seeded_session, document, settings)

    assert not full.exists()
    assert not thumb.exists()
    assert seeded_session.query(Document).count() == 0


def test_removing_works_even_when_the_share_has_gone(
    seeded_session: Session, tmp_path: Path
) -> None:
    """Tidying the record must not depend on a NAS being awake."""
    settings = _settings(tmp_path / "media")
    animal = _animal(seeded_session)
    document = media.store(seeded_session, animal, _png(), "a.png", DocumentKind.PHOTO, settings)
    media.file_for(document, settings).unlink()
    media.thumb_for(document, settings).unlink()  # type: ignore[union-attr]

    media.remove(seeded_session, document, settings)

    assert seeded_session.query(Document).count() == 0


def test_the_stored_path_is_relative_so_the_share_can_move(
    seeded_session: Session, tmp_path: Path
) -> None:
    """A keeper who buys a new NAS should not have to rewrite every row."""
    first = _settings(tmp_path / "old")
    animal = _animal(seeded_session)
    document = media.store(seeded_session, animal, _png(), "a.png", DocumentKind.PHOTO, first)

    assert not document.path.startswith("/")
    moved = _settings(tmp_path / "new")
    assert media.file_for(document, moved) == tmp_path / "new" / document.path


def test_a_doctored_row_cannot_reach_outside_the_media_folder(tmp_path: Path) -> None:
    settings = _settings(tmp_path / "media")
    document = Document(
        animal_id=1,
        kind=DocumentKind.PHOTO,
        path="../../etc/shadow",
        original_name="x",
        mime=media.WEBP_MIME,
        size=1,
    )

    with pytest.raises(ValueError, match="not one this application writes"):
        media.file_for(document, settings)
    assert not media.present(document, settings)


def test_two_uploads_never_land_on_the_same_name(seeded_session: Session, tmp_path: Path) -> None:
    settings = _settings(tmp_path / "media")
    animal = _animal(seeded_session)

    names = {
        media.store(
            seeded_session, animal, _png(), f"{index}.png", DocumentKind.PHOTO, settings
        ).path
        for index in range(5)
    }

    assert len(names) == 5


def test_a_half_written_picture_leaves_nothing_behind(
    seeded_session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The thumbnail fails; the full-size file must not be left orphaned."""
    settings = _settings(tmp_path / "media")
    animal = _animal(seeded_session)
    calls: list[int] = []
    original = media._write_webp

    def flaky(image: Image.Image, edge: int, target: Path) -> int:
        calls.append(edge)
        if edge == media.THUMB_EDGE_PX:
            message = "the share filled up"
            raise OSError(message)
        return original(image, edge, target)

    monkeypatch.setattr(media, "_write_webp", flaky)

    with pytest.raises(media.ShareUnavailableError):
        media.store(seeded_session, animal, _png(), "a.png", DocumentKind.PHOTO, settings)

    assert calls == [media.FULL_EDGE_PX, media.THUMB_EDGE_PX]
    assert not list((tmp_path / "media" / animal.uid).iterdir())
    assert seeded_session.query(Document).count() == 0
