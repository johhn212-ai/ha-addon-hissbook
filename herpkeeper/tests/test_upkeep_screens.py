"""The upkeep screen, and writing down that a part was seen to."""

from __future__ import annotations

from datetime import date, timedelta
from http import HTTPStatus

import httpx2
from sqlalchemy import select

from app.db import session_scope
from app.enums import EnclosureKind, MaintenanceAction, MaintenanceKind
from app.i18n import local_today
from app.ingress import CSRF_COOKIE
from app.models import Enclosure, MaintenanceItem, MaintenanceLog
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


def _part(
    interval: int | None = 180,
    installed: date | None = None,
    label: str = "UVB above the terrarium",
) -> tuple[int, int]:
    """One place with one part on it. Returns the part's and the place's ids."""
    with session_scope() as session:
        place = Enclosure(name="TA", kind=EnclosureKind.TERRARIUM)
        session.add(place)
        session.flush()
        item = MaintenanceItem(
            kind=MaintenanceKind.UVB_TUBE,
            label=label,
            enclosure_id=place.id,
            interval_days=interval,
            installed_on=installed,
        )
        session.add(item)
        session.flush()
        return item.id, place.id


def _token(client: httpx2.Client) -> str:
    client.get("/upkeep")
    return client.cookies[CSRF_COOKIE]


def test_a_part_long_past_its_interval_is_shown_as_overdue(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        _part(installed=local_today() - timedelta(days=400))

        page = client.get("/upkeep")

    assert page.status_code == HTTPStatus.OK
    assert "UVB above the terrarium" in page.text
    assert "overdue" in page.text


def test_a_part_nobody_knows_the_age_of_is_not_shown_as_fine(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        _part(installed=None)

        page = client.get("/upkeep")

    assert "Age not known" in page.text


def test_recording_a_replacement_resets_the_countdown(build_client: ClientFactory) -> None:
    today = local_today()
    with build_client(ENGLISH) as client:
        item_id, _ = _part(installed=today - timedelta(days=400))
        before = client.get("/upkeep")

        response = client.post(
            f"/upkeep/{item_id}",
            data={
                "csrf_token": _token(client),
                "action": MaintenanceAction.REPLACED.value,
                "done_on": today.isoformat(),
            },
            follow_redirects=False,
        )
        after = client.get("/upkeep")

        with session_scope() as session:
            logged = session.scalar(select(MaintenanceLog))
            assert logged is not None
            assert logged.action is MaintenanceAction.REPLACED

    assert "overdue" in before.text
    assert response.status_code == HTTPStatus.SEE_OTHER
    assert "overdue" not in after.text


def test_recording_from_the_box_card_comes_back_to_the_box_card(
    build_client: ClientFactory,
) -> None:
    today = local_today()
    with build_client(ENGLISH) as client:
        item_id, place_id = _part(installed=today - timedelta(days=400))
        card = client.get(f"/housing/enclosures/{place_id}")

        response = client.post(
            f"/upkeep/{item_id}",
            data={
                "csrf_token": _token(client),
                "action": MaintenanceAction.REPLACED.value,
                "done_on": today.isoformat(),
                "back": str(place_id),
            },
            follow_redirects=False,
        )

    assert "overdue" in card.text
    assert response.status_code == HTTPStatus.SEE_OTHER
    assert response.headers["location"].startswith(f"/housing/enclosures/{place_id}")


def test_a_date_in_the_future_is_refused(build_client: ClientFactory) -> None:
    """A part cannot have been replaced tomorrow."""
    with build_client(ENGLISH) as client:
        item_id, _ = _part()
        tomorrow = local_today() + timedelta(days=1)

        response = client.post(
            f"/upkeep/{item_id}",
            data={
                "csrf_token": _token(client),
                "action": MaintenanceAction.REPLACED.value,
                "done_on": tomorrow.isoformat(),
            },
            follow_redirects=False,
        )

        with session_scope() as session:
            assert session.scalar(select(MaintenanceLog)) is None

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "not one this can be recorded on" in response.text


def test_nonsense_instead_of_an_action_is_refused(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        item_id, _ = _part()

        response = client.post(
            f"/upkeep/{item_id}",
            data={"csrf_token": _token(client), "action": "polished"},
            follow_redirects=False,
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "Pick what was done" in response.text


def test_the_first_screen_asks_about_a_part_that_is_due(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        _part(installed=local_today() - timedelta(days=400))

        home = client.get("/")

    assert "Due to be seen to" in home.text
    assert "UVB above the terrarium" in home.text


def test_the_first_screen_says_nothing_when_nothing_is_due(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        _part(interval=3650, installed=local_today())

        home = client.get("/")

    assert "Due to be seen to" not in home.text


def test_an_empty_upkeep_screen_says_where_parts_come_from(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/upkeep")

    assert "Nothing to look after yet" in page.text


def test_recording_against_a_part_that_does_not_exist_is_a_not_found(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        _part()

        response = client.post(
            f"/upkeep/{9999}",
            data={"csrf_token": _token(client), "action": MaintenanceAction.CHECKED.value},
            follow_redirects=False,
        )

    assert response.status_code == HTTPStatus.NOT_FOUND


def test_recording_without_a_token_is_refused(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        item_id, _ = _part()
        client.get("/upkeep")

        response = client.post(
            f"/upkeep/{item_id}",
            data={"action": MaintenanceAction.CHECKED.value},
            follow_redirects=False,
        )

        with session_scope() as session:
            assert session.scalar(select(MaintenanceLog)) is None

    assert response.status_code == HTTPStatus.FORBIDDEN


def test_the_upkeep_screen_is_in_the_menu(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/")

    assert 'href="/upkeep"' in page.text


def test_a_part_keeps_its_piece_and_asks_to_order_without_a_spare(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        item_id, place_id = _part(interval=30, installed=local_today() - timedelta(days=28))
        token = _token(client)
        changed = client.post(
            f"/housing/parts/{item_id}/edit",
            data={
                "csrf_token": token,
                "kind": "lamp",
                "label": "HID left",
                "interval_days": "30",
                "installed_on": (local_today() - timedelta(days=28)).isoformat(),
                "brand": "ReptiEye",
                "model": "UV 50 W",
                "power_w": "55",
                "warranty_until": (local_today() - timedelta(days=1)).isoformat(),
                "spare_count": "0",
            },
            follow_redirects=False,
        )
        card = client.get(f"/housing/enclosures/{place_id}").text
        upkeep = client.get("/upkeep").text
        refused = client.post(
            f"/housing/parts/{item_id}/edit",
            data={"csrf_token": token, "kind": "lamp", "power_w": "99999"},
            follow_redirects=False,
        )

    assert changed.status_code == HTTPStatus.SEE_OTHER
    for page in (card, upkeep):
        assert "ReptiEye UV 50 W" in page
        assert "55 W" in page
        assert "warranty ran out" in page
        assert "No spare: order one" in page
    assert "Power is between 1 and 5000 W." in refused.text
    with session_scope() as session:
        item = session.get(MaintenanceItem, item_id)
        assert item is not None
        assert item.power_w == 55


def test_a_thorough_cleaning_starts_its_interval_over(build_client: ClientFactory) -> None:
    from app import upkeep

    with build_client(ENGLISH) as client, session_scope() as session:
        place = Enclosure(name="T9", kind=EnclosureKind.TERRARIUM)
        session.add(place)
        session.flush()
        item = MaintenanceItem(
            kind=MaintenanceKind.CLEANING,
            enclosure_id=place.id,
            interval_days=30,
            installed_on=local_today() - timedelta(days=40),
        )
        session.add(item)
        session.flush()
        assert upkeep.renews(item, MaintenanceAction.CLEANED)
        assert client.get("/upkeep").status_code == HTTPStatus.OK
