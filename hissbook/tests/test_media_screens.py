"""Uploading through the panel, and what the browser gets back.

These go through the whole stack on purpose. The interesting failures of an
upload are not in the conversion — that has its own tests — but in the layers
around it: the request guard that has to find a token in front of a large file,
the status code a refusal produces, and the caching headers that stop a phone
fetching the same photograph on every screen.
"""

from __future__ import annotations

import io
import os
from http import HTTPStatus
from pathlib import Path

import httpx2
import pytest
from PIL import Image
from sqlalchemy import select

from app import media
from app.db import session_scope
from app.enums import DocumentKind
from app.ingress import CSRF_COOKIE, MAX_TOKEN_SCAN
from app.models import Animal, Document, Species
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


def _media_env(root: Path) -> dict[str, str]:
    return {**ENGLISH, "HERPKEEPER_MEDIA_PATH": str(root)}


def _animal() -> int:
    """Put one animal in the database and return its id."""
    with session_scope() as session:
        species = session.scalar(select(Species).order_by(Species.id))
        assert species is not None
        animal = Animal(uid="PR-0001", name="Bystrouška", species_id=species.id)
        session.add(animal)
        session.flush()
        return animal.id


def _png(width: int = 1800, height: int = 1200) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "#3d7a4f").save(buffer, format="PNG")
    return buffer.getvalue()


def _token(client: httpx2.Client, animal_id: int) -> str:
    client.get(f"/animals/{animal_id}")
    return client.cookies[CSRF_COOKIE]


def _upload(
    client: httpx2.Client,
    animal_id: int,
    payload: bytes,
    name: str = "IMG_1.PNG",
    kind: str = "photo",
    content_type: str = "image/png",
) -> httpx2.Response:
    token = _token(client, animal_id)
    return client.post(
        f"/animals/{animal_id}/media",
        data={"csrf_token": token, "kind": kind},
        files={"file": (name, payload, content_type)},
        follow_redirects=False,
    )


def test_a_photograph_uploaded_through_the_panel_shows_up_on_the_card(
    build_client: ClientFactory, tmp_path: Path
) -> None:
    with build_client(_media_env(tmp_path / "media")) as client:
        animal_id = _animal()

        posted = _upload(client, animal_id, _png())
        card = client.get(f"/animals/{animal_id}")

    assert posted.status_code == HTTPStatus.SEE_OTHER
    assert "uploaded=" in posted.headers["location"]
    assert "IMG_1.PNG" not in card.text  # the original name is not the file name
    assert "/media/" in card.text
    assert "thumb" in card.text


def test_the_thumbnail_and_the_full_picture_are_both_served(
    build_client: ClientFactory, tmp_path: Path
) -> None:
    with build_client(_media_env(tmp_path / "media")) as client:
        animal_id = _animal()
        _upload(client, animal_id, _png())
        with session_scope() as session:
            document_id = session.scalar(select(Document.id))
        assert document_id is not None

        full = client.get(f"/media/{document_id}")
        thumb = client.get(f"/media/{document_id}/thumb")

    assert full.status_code == HTTPStatus.OK
    assert full.headers["content-type"] == media.WEBP_MIME
    assert "immutable" in full.headers["cache-control"]
    assert thumb.status_code == HTTPStatus.OK
    assert len(thumb.content) < len(full.content)


def test_a_file_that_is_not_a_picture_is_refused_with_the_right_status(
    build_client: ClientFactory, tmp_path: Path
) -> None:
    with build_client(_media_env(tmp_path / "media")) as client:
        animal_id = _animal()

        response = _upload(
            client, animal_id, b"GIF89a" + b"\x00" * 64, name="a.gif", content_type="image/png"
        )

    assert response.status_code == HTTPStatus.UNSUPPORTED_MEDIA_TYPE
    assert "not supported" in response.text


def test_a_file_beyond_the_limit_is_refused_with_the_right_status(
    build_client: ClientFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The limit is lowered for the test; fifteen megabytes over a test client
    proves nothing the same code path does not prove with sixty-four kilobytes."""
    limit = 64 * 1024
    monkeypatch.setattr(media, "MAX_BYTES", limit)
    oversized = b"\x89PNG\r\n\x1a\n" + os.urandom(limit)
    with build_client(_media_env(tmp_path / "media")) as client:
        animal_id = _animal()

        response = _upload(client, animal_id, oversized)

    assert response.status_code == HTTPStatus.REQUEST_ENTITY_TOO_LARGE
    assert "too large" in response.text


def test_without_the_share_the_card_still_works_and_the_upload_says_so(
    build_client: ClientFactory, tmp_path: Path
) -> None:
    wall = tmp_path / "wall"
    wall.write_text("a file where a folder should be", encoding="utf-8")
    with build_client(_media_env(wall / "media")) as client:
        animal_id = _animal()

        card = client.get(f"/animals/{animal_id}")
        response = _upload(client, animal_id, _png())

    assert card.status_code == HTTPStatus.OK
    assert "Bystrouška" in card.text
    assert "storage share is not available" in card.text
    assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE


def test_the_token_is_still_found_in_front_of_a_large_file(
    build_client: ClientFactory, tmp_path: Path
) -> None:
    """The guard reads only the head of the body, so the token must be in it."""
    payload = _png(1800, 1200)
    assert len(payload) > MAX_TOKEN_SCAN
    with build_client(_media_env(tmp_path / "media")) as client:
        animal_id = _animal()

        response = _upload(client, animal_id, payload)
        with session_scope() as session:
            document = session.scalar(select(Document))

    assert response.status_code == HTTPStatus.SEE_OTHER
    assert document is not None
    assert document.size > 0


def test_an_upload_without_a_token_is_refused_before_anything_is_written(
    build_client: ClientFactory, tmp_path: Path
) -> None:
    root = tmp_path / "media"
    with build_client(_media_env(root)) as client:
        animal_id = _animal()
        client.get(f"/animals/{animal_id}")

        response = client.post(
            f"/animals/{animal_id}/media",
            files={"file": ("a.png", _png(), "image/png")},
            follow_redirects=False,
        )

    assert response.status_code == HTTPStatus.FORBIDDEN
    assert not list(root.rglob("*.webp"))


def test_removing_a_photograph_takes_it_off_the_card(
    build_client: ClientFactory, tmp_path: Path
) -> None:
    with build_client(_media_env(tmp_path / "media")) as client:
        animal_id = _animal()
        _upload(client, animal_id, _png())
        with session_scope() as session:
            document_id = session.scalar(select(Document.id))
        assert document_id is not None
        token = _token(client, animal_id)

        removed = client.post(
            f"/media/{document_id}/delete",
            data={"csrf_token": token},
            follow_redirects=False,
        )
        card = client.get(f"/animals/{animal_id}")

    assert removed.status_code == HTTPStatus.SEE_OTHER
    assert "No photo yet." in card.text
    assert not list((tmp_path / "media").rglob("*.webp"))


def test_paperwork_keeps_the_name_the_keeper_gave_it(
    build_client: ClientFactory, tmp_path: Path
) -> None:
    """A photograph is looked at; an invoice is looked for by name."""
    with build_client(_media_env(tmp_path / "media")) as client:
        animal_id = _animal()

        _upload(
            client,
            animal_id,
            b"%PDF-1.4\ntrailer<<>>\n%%EOF\n",
            name="faktura-2026-014.pdf",
            kind=DocumentKind.INVOICE.value,
            content_type="application/pdf",
        )
        card = client.get(f"/animals/{animal_id}")

    assert "faktura-2026-014.pdf" in card.text
    assert "Invoice" in card.text


def test_a_photograph_shows_up_on_the_list_of_animals(
    build_client: ClientFactory, tmp_path: Path
) -> None:
    with build_client(_media_env(tmp_path / "media")) as client:
        animal_id = _animal()
        before = client.get("/animals")
        _upload(client, animal_id, _png())
        after = client.get("/animals")

    # Before, the card shows the species' picture; after, the animal's own.
    assert "/thumb" not in before.text
    assert "card-thumb is-species" in before.text
    assert "/thumb" in after.text
    assert "card-thumb is-species" not in after.text


def test_asking_for_a_document_that_does_not_exist_is_a_plain_not_found(
    build_client: ClientFactory, tmp_path: Path
) -> None:
    with build_client(_media_env(tmp_path / "media")) as client:
        _animal()

        missing = client.get("/media/4321")
        thumb = client.get("/media/4321/thumb")

    assert missing.status_code == HTTPStatus.NOT_FOUND
    assert thumb.status_code == HTTPStatus.NOT_FOUND


def test_a_pdf_has_no_thumbnail_to_serve(build_client: ClientFactory, tmp_path: Path) -> None:
    with build_client(_media_env(tmp_path / "media")) as client:
        animal_id = _animal()
        _upload(
            client,
            animal_id,
            b"%PDF-1.4\ntrailer<<>>\n%%EOF\n",
            name="a.pdf",
            kind=DocumentKind.OTHER.value,
            content_type="application/pdf",
        )
        with session_scope() as session:
            document_id = session.scalar(select(Document.id))
        assert document_id is not None

        served = client.get(f"/media/{document_id}")
        thumb = client.get(f"/media/{document_id}/thumb")

    assert served.status_code == HTTPStatus.OK
    assert served.headers["content-type"] == media.PDF_MIME
    assert thumb.status_code == HTTPStatus.NOT_FOUND


def test_uploading_against_an_animal_that_is_gone_is_a_not_found(
    build_client: ClientFactory, tmp_path: Path
) -> None:
    with build_client(_media_env(tmp_path / "media")) as client:
        animal_id = _animal()
        token = _token(client, animal_id)

        response = client.post(
            f"/animals/{animal_id + 999}/media",
            data={"csrf_token": token, "kind": "photo"},
            files={"file": ("a.png", _png(), "image/png")},
            follow_redirects=False,
        )

    assert response.status_code == HTTPStatus.NOT_FOUND
