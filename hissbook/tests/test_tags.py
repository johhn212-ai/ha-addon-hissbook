"""Tags Home Assistant reads: ids, labels, the quick actions, and hearing a scan."""

from __future__ import annotations

import asyncio
import contextlib
import json
from http import HTTPStatus
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import notify, tag_listener, tags
from app.db import session_scope
from app.enums import EnclosureKind
from app.models import Animal, Enclosure, Species
from app.settings import get_settings
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


def _animal(session: Session, uid: str = "PR-0500", place: Enclosure | None = None) -> Animal:
    species = session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    animal = Animal(
        uid=uid, name="Bubu", species_id=species.id, enclosure_id=place.id if place else None
    )
    session.add(animal)
    session.flush()
    return animal


def _place(session: Session, name: str = "T2") -> Enclosure:
    place = Enclosure(name=name, kind=EnclosureKind.TERRARIUM)
    session.add(place)
    session.flush()
    return place


def test_a_tag_is_made_from_the_sync_id_and_read_back_from_any_wrapping(
    seeded_session: Session,
) -> None:
    animal = _animal(seeded_session)
    place = _place(seeded_session)
    tag_id = tags.tag_id_for(animal)

    assert tag_id == f"hk-a-{animal.sync_id}"
    assert tags.tag_id_for(place).startswith("hk-p-")
    assert tags.tag_url(tag_id) == f"https://www.home-assistant.io/tag/{tag_id}"
    for written in (tag_id, tags.tag_url(tag_id), f"  {tags.tag_url(tag_id).upper()}\n"):
        found = tags.resolve(seeded_session, written)
        assert found is not None
        assert found.animal is animal
    assert tags.resolve(seeded_session, tags.tag_id_for(place)).place is place  # type: ignore[union-attr]
    assert tags.resolve(seeded_session, "hk-a-00000000-0000-0000-0000-000000000000") is None
    assert tags.parse("HK:PR-0500") is None


def test_the_quick_actions_open_for_an_animal_and_a_place(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            place = _place(session)
            animal = _animal(session, place=place)
            animal_tag, place_tag = tags.tag_id_for(animal), tags.tag_id_for(place)
        on_animal = client.get(f"/tag/{animal_tag}")
        on_place = client.get(f"/tag/{place_tag}")
        scanned = client.get(
            "/scan", params={"code": tags.tag_url(animal_tag)}, follow_redirects=False
        )
        unknown = client.get("/tag/hk-a-00000000-0000-0000-0000-000000000000")

    assert on_animal.status_code == HTTPStatus.OK
    assert "Bubu (PR-0500)" in on_animal.text
    assert ">Offered</button>" in on_animal.text
    assert "Blue eyes" in on_animal.text
    assert on_place.status_code == HTTPStatus.OK
    # Somebody living alone is fed from the label on the box.
    assert ">Bubu</a>" in on_place.text
    assert 'name="feeder"' in on_place.text
    assert "Fresh water" in on_place.text
    assert scanned.status_code == HTTPStatus.SEE_OTHER
    assert scanned.headers["location"].endswith(f"/tag/{animal_tag}")
    assert unknown.status_code == HTTPStatus.NOT_FOUND


def test_a_label_sheet_for_home_assistant_carries_the_tag_ids(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            place = _place(session)
            animal = _animal(session, place=place)
            animal_tag, place_tag = tags.tag_id_for(animal), tags.tag_id_for(place)
        plain = client.get("/labels").text
        tagged = client.get("/labels", params={"as": "tag"}).text
        places = client.get("/labels/places", params={"as": "tag"}).text

    assert animal_tag not in plain
    assert animal_tag in tagged
    assert "tags.js" in tagged
    assert "How the tags work" in tagged
    assert place_tag in places


@pytest.mark.parametrize(
    ("name", "service"),
    [
        ("Honzův Pixel 8", "mobile_app_honzuv_pixel_8"),
        ("iPhone (Veronika)", "mobile_app_iphone_veronika"),
        ("", None),
        (None, None),
    ],
)
def test_the_phone_is_answered_on_its_own_notify_service(
    name: str | None, service: str | None
) -> None:
    assert tag_listener.notify_service_for(name) == service


def test_a_scan_is_remembered_and_the_phone_that_scanned_is_told(
    build_client: ClientFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[dict[str, Any]] = []

    def fake_send(title: str, message: str, **kwargs: Any) -> notify.Sent:  # noqa: ANN401
        sent.append({"title": title, **kwargs})
        return notify.Sent(ok=True)

    monkeypatch.setattr(notify, "send", fake_send)
    monkeypatch.setattr(notify, "deep_link", lambda path: f"/hassio/ingress/x_herpkeeper/{path}")
    tag_listener.latest.clear()
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            tag_id = tags.tag_id_for(_animal(session))
        assert tag_listener.handle(tag_id, "Pixel 8")
        assert not tag_listener.handle("hk-a-00000000-0000-0000-0000-000000000000", "Pixel 8")
        overview = client.get("/").text

    assert sent == [
        {
            "title": "Bubu (PR-0500)",
            "link": f"/hassio/ingress/x_herpkeeper/tag/{tag_id}",
            "service": "mobile_app_pixel_8",
        }
    ]
    assert "Just scanned: Bubu (PR-0500)" in overview
    assert f"/tag/{tag_id}" in overview
    tag_listener.latest.clear()


def test_the_listener_hears_a_tag_over_the_websocket(
    build_client: ClientFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    from websockets.asyncio.server import serve

    heard: list[tuple[str, str | None]] = []
    monkeypatch.setattr(tag_listener, "handle", lambda tag, device: heard.append((tag, device)))

    async def home_assistant(socket: Any) -> None:  # noqa: ANN401
        await socket.send(json.dumps({"type": "auth_required"}))
        auth = json.loads(await socket.recv())
        assert auth == {"type": "auth", "access_token": "secret"}
        await socket.send(json.dumps({"type": "auth_ok"}))
        listing = json.loads(await socket.recv())
        await socket.send(
            json.dumps(
                {
                    "id": listing["id"],
                    "type": "result",
                    "result": [{"id": "dev1", "name": "Pixel 8", "name_by_user": None}],
                }
            )
        )
        subscribe = json.loads(await socket.recv())
        assert subscribe["event_type"] == "tag_scanned"
        for tag in ("some-other-tag", "hk-p-11111111-2222-3333-4444-555555555555"):
            await socket.send(
                json.dumps(
                    {
                        "id": subscribe["id"],
                        "type": "event",
                        "event": {"data": {"tag_id": tag, "device_id": "dev1"}},
                    }
                )
            )
        await asyncio.sleep(0.2)

    async def scenario() -> None:
        async with serve(home_assistant, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            monkeypatch.setenv("HERPKEEPER_HA_URL", f"http://127.0.0.1:{port}")
            monkeypatch.setenv("HERPKEEPER_HA_TOKEN", "secret")
            get_settings.cache_clear()
            with contextlib.suppress(Exception):
                await asyncio.wait_for(tag_listener._listen_once(*tag_listener._url_and_token()), 2)  # type: ignore[misc]

    with build_client(ENGLISH):
        asyncio.run(scenario())
    get_settings.cache_clear()

    assert heard == [("hk-p-11111111-2222-3333-4444-555555555555", "Pixel 8")]
