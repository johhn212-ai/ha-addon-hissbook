"""Access control, ingress prefix and caller identity."""

from __future__ import annotations

import asyncio

import yaml
from sqlalchemy import select
from starlette.types import Message, Receive

from app import __version__
from app.db import session_scope
from app.enums import EventType
from app.ingress import CSRF_COOKIE, MAX_TOKEN_SCAN, _read_head, _resume
from app.models import Animal, Event, Species
from app.templating import STATIC_DIR
from tests.conftest import ClientFactory

ADDON = STATIC_DIR.parents[1]

INGRESS_PREFIX = "/api/hassio_ingress/abcdef0123456789"


def test_request_from_another_address_is_rejected(build_client: ClientFactory) -> None:
    with build_client(client=("192.0.2.10", 40000)) as client:
        response = client.get("/health")

    assert response.status_code == 403


def test_dev_mode_accepts_any_address(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_DEV_MODE": "1"}, client=("192.0.2.10", 40000)) as client:
        response = client.get("/health")

    assert response.status_code == 200


def test_links_carry_the_ingress_prefix(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/", headers={"X-Ingress-Path": INGRESS_PREFIX})

    assert response.status_code == 200
    assert f'href="{INGRESS_PREFIX}/"' in response.text
    assert f'href="{INGRESS_PREFIX}/static/app.css?v={__version__}"' in response.text


def test_links_have_no_prefix_without_the_header(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/")

    assert f'href="/static/app.css?v={__version__}"' in response.text


def test_display_name_identifies_the_caller(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/", headers={"X-Remote-User-Display-Name": "Test User"})

    assert "Test User" in response.text


def test_user_name_is_the_fallback(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/", headers={"X-Remote-User-Name": "tester"})

    assert "tester" in response.text


def test_a_caller_with_no_name_is_not_labelled(build_client: ClientFactory) -> None:
    """Outside Home Assistant nobody is signed in, so the chip is left off."""
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        response = client.get("/")

    assert 'class="user"' not in response.text


def test_static_asset_is_served_behind_the_prefix(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/static/app.css", headers={"X-Ingress-Path": INGRESS_PREFIX})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/css")


def test_static_asset_is_served_without_a_prefix(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/static/app.css")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/css")


def test_panel_is_served_behind_the_prefix(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/", headers={"X-Ingress-Path": INGRESS_PREFIX})

    assert response.status_code == 200
    assert "HerpKeeper" in response.text


def _stream(chunks: list[bytes]) -> Receive:
    """Return an ASGI receive channel that hands over the chunks given."""
    remaining = list(chunks)

    async def receive() -> Message:
        body = remaining.pop(0) if remaining else b""
        return {"type": "http.request", "body": body, "more_body": bool(remaining)}

    return receive


def test_a_large_upload_is_not_pulled_into_memory_to_find_the_token() -> None:
    """The guard needs the first few kilobytes. The rest stays in the stream.

    Buffering the whole body here would undo the work Starlette does to spool a
    file to disk, and fifteen megabytes in the memory of the machine an add-on
    runs on is fifteen megabytes that machine may not have.
    """
    chunks = [b"a" * 4096, b"b" * 4096, b"c" * 4096, b"d" * 4096]
    head, pending = asyncio.run(_read_head(_stream(chunks), MAX_TOKEN_SCAN))

    assert len(head) == MAX_TOKEN_SCAN
    assert pending

    resume = _resume(head, pending, _stream(chunks[2:]))

    async def drain() -> bytes:
        parts: list[bytes] = []
        more = True
        while more:
            message = await resume()
            parts.append(message["body"])
            more = message["more_body"]
        return b"".join(parts)

    assert asyncio.run(drain()) == b"".join(chunks)


def test_a_body_without_a_limit_is_read_whole() -> None:
    """A form with no file is small, and parsing it needs all of it."""
    chunks = [b"csrf_token=abc", b"&value=1"]

    head, pending = asyncio.run(_read_head(_stream(chunks), None))

    assert head == b"".join(chunks)
    assert not pending


def test_every_home_assistant_user_gets_the_panel() -> None:
    """A family collection is kept by the household, not only by the administrators."""
    config = yaml.safe_load((ADDON / "config.yaml").read_text(encoding="utf-8"))

    assert config["ingress"] is True
    assert config["panel_admin"] is False


def test_each_member_of_the_household_is_named_on_what_they_record(
    build_client: ClientFactory,
) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            species = session.scalar(select(Species).where(Species.code == "python_regius"))
            assert species is not None
            animal = Animal(uid="PR-9001", species_id=species.id)
            session.add(animal)
            session.flush()
            animal_id = animal.id
        client.get("/")
        token = client.cookies[CSRF_COOKIE]
        for who, kind in (("Jana", "shed"), ("Honza", "note")):
            client.post(
                f"/animals/{animal_id}/events",
                data={"type": kind, "note": "Checked", "csrf_token": token},
                headers={"X-Remote-User-Display-Name": who},
                follow_redirects=False,
            )
        timeline = client.get(f"/animals/{animal_id}/events")

    with session_scope() as session:
        written = {
            event.type: event.user
            for event in session.scalars(select(Event).where(Event.animal_id == animal_id))
        }
    assert written == {EventType.SHED: "Jana", EventType.NOTE: "Honza"}
    assert "Jana" in timeline.text
    assert "Honza" in timeline.text


def test_a_stylesheet_or_script_is_fetched_again_after_an_update(
    build_client: ClientFactory,
) -> None:
    """The Home Assistant app keeps what it fetched; a new version must be a new address."""
    with build_client() as client:
        html = client.get("/").text
        versioned = client.get(f"/static/app.css?v={__version__}")

    assert f'href="/static/app.css?v={__version__}"' in html
    assert 'href="/static/app.css"' not in html
    assert versioned.status_code == 200
