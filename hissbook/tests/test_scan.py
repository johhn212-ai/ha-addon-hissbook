"""Scanning a label from inside the panel: the button, and a photograph read by the server."""

from __future__ import annotations

import io
from http import HTTPStatus

import pytest
import segno
from PIL import Image, ImageFilter
from sqlalchemy import select

from app import codes, media, scanning, tags
from app.db import session_scope
from app.models import Animal, Species
from app.templating import STATIC_DIR
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
INGRESS = {"X-Ingress-Path": "/api/hassio_ingress/abcdef0123456789"}


def _code(text: str, scale: int = 10) -> Image.Image:
    buffer = io.BytesIO()
    segno.make(text, error="m").save(buffer, kind="png", scale=scale, border=4)
    return Image.open(buffer).convert("RGB")


def _jpeg(picture: Image.Image) -> bytes:
    buffer = io.BytesIO()
    picture.save(buffer, format="JPEG", quality=80)
    return buffer.getvalue()


def _snapshot(*labels: tuple[Image.Image, tuple[int, int]]) -> bytes:
    """Return a phone's photograph: a large, slightly soft picture with labels in it."""
    shot = Image.new("RGB", (3024, 4032), (120, 110, 95))
    for label, corner in labels:
        shot.paste(label, corner)
    return _jpeg(shot.rotate(7, expand=False).filter(ImageFilter.GaussianBlur(2)))


def _animal() -> tuple[int, str]:
    with session_scope() as session:
        species = session.scalar(select(Species).where(Species.code == "python_regius"))
        assert species is not None
        animal = Animal(uid="PR-0500", name="Bubu", species_id=species.id)
        session.add(animal)
        session.flush()
        return animal.id, tags.tag_id_for(animal)


def test_a_photograph_of_a_label_is_read() -> None:
    text = tags.tag_url("hk-a-bb6c7469-be09-4c4c-bd3d-11b9590b1140")
    assert scanning.read_code(_snapshot((_code(text, 14), (900, 1500)))) == text


def test_the_label_goes_before_another_code_in_view_and_the_nearest_label_wins() -> None:
    other = (_code("https://example.com/feed", 24), (200, 200))
    far = (_code(f"{codes.PREFIX}PR-0001", 10), (2200, 3200))
    near = (_code(f"{codes.PREFIX}PR-0002", 26), (900, 1900))
    assert scanning.read_code(_snapshot(other, far, near)) == f"{codes.PREFIX}PR-0002"


def test_a_picture_without_a_code_and_something_that_is_no_picture() -> None:
    assert scanning.read_code(_jpeg(Image.new("RGB", (640, 480), "white"))) is None
    with pytest.raises(media.UnsupportedTypeError):
        scanning.read_code(b"%PDF-1.7 not a photograph")
    with pytest.raises(media.TooLargeError):
        scanning.read_code(b"\xff\xd8\xff" + bytes(media.MAX_BYTES))


def _send(client, photo: bytes | None, token: str | None = None):  # noqa: ANN001, ANN202
    client.get("/")
    data = {"csrf_token": token if token is not None else client.cookies["herpkeeper_csrf"]}
    files = {"photo": ("label.jpg", photo, "image/jpeg")} if photo is not None else None
    return client.post("/scan/photo", data=data, files=files, follow_redirects=False)


def test_a_photographed_tag_opens_the_quick_actions(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        animal_id, tag_id = _animal()
        answer = _send(client, _jpeg(_code(tags.tag_url(tag_id))))
        assert answer.status_code == HTTPStatus.SEE_OTHER
        assert answer.headers["location"].startswith("/scan?code=https%3A%2F%2F")
        page = client.get(answer.headers["location"])
        assert page.status_code == HTTPStatus.OK
        assert str(page.url).endswith(f"/tag/{tag_id}")
        assert "Bubu" in page.text

        plain = _send(client, _jpeg(_code(f"{codes.PREFIX}PR-0500")))
        assert str(client.get(plain.headers["location"]).url).endswith(f"/animals/{animal_id}")


@pytest.mark.parametrize("photo", [None, b"", b"no picture", _jpeg(Image.new("RGB", (400, 300)))])
def test_a_photograph_that_says_nothing_offers_another_try(
    build_client: ClientFactory, photo: bytes | None
) -> None:
    with build_client(ENGLISH) as client:
        answer = _send(client, photo)
    assert answer.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert "No code in the photo" in answer.text
    assert 'action="/scan/photo"' in answer.text


def test_a_photograph_without_the_token_is_refused(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        assert _send(client, b"", token="wrong").status_code == HTTPStatus.FORBIDDEN  # noqa: S106


def test_every_page_carries_the_button_with_the_paths_of_ingress(
    build_client: ClientFactory,
) -> None:
    prefix = INGRESS["X-Ingress-Path"]
    with build_client(ENGLISH) as client:
        for page in ("/", "/animals", "/find", "/new"):
            html = client.get(page, headers=INGRESS).text
            assert f'action="{prefix}/scan/photo"' in html, page
            assert f'data-scan="{prefix}/scan"' in html, page
            assert "/static/scan.js" in html, page
            # The guard reads only the head of the body: the token goes first.
            form = html[html.index('class="scan-tap') :]
            assert form.index('name="csrf_token"') < form.index('type="file"'), page


def test_the_script_asks_the_app_and_leaves_the_bus_as_it_was() -> None:
    script = (STATIC_DIR / "scan.js").read_text(encoding="utf-8")
    for message in ("bar_code/scan", "bar_code/scan_result", "bar_code/aborted", "bar_code/close"):
        assert f'"{message}"' in script
    assert "hasBarCodeScanner" in script
    assert "app.top.externalBus = before" in script
