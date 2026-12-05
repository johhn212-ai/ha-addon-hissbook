"""The way back from the panel to Home Assistant's dashboard.

The panel is opened from a tile on a dashboard, and on a phone the Home
Assistant app shows it full screen with no way out but the system's back. So
every page served through ingress carries a link back, and the overview a tile;
opened outside Home Assistant there is nothing to go back to and neither shows.
"""

from __future__ import annotations

from http import HTTPStatus

import pytest
from pydantic import ValidationError

from app.settings import Settings
from app.templating import STATIC_DIR
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
CZECH = {"HERPKEEPER_LANGUAGE": "cs"}
INGRESS = {"X-Ingress-Path": "/api/hassio_ingress/abcdef0123456789"}


def test_every_page_through_ingress_leads_back_to_the_default_dashboard(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        for page in ("/", "/animals", "/look"):
            response = client.get(page, headers=INGRESS)
            assert response.status_code == HTTPStatus.OK, page
            html = response.text
            assert 'class="icon-button ha-home" href="/" target="_top" data-ha-home' in html, page
            assert 'aria-label="Back to the dashboard"' in html, page
            assert "/static/shell.js" in html, page


def test_the_overview_starts_its_strip_with_a_tile_back(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        html = client.get("/", headers=INGRESS).text

    strip = html[html.index('class="dash-strip"') :]
    first_tile = strip[strip.index('class="dash-tile') :]
    assert first_tile.startswith('class="dash-tile is-home" href="/" target="_top" data-ha-home')


def test_outside_home_assistant_there_is_no_way_back(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        html = client.get("/").text

    assert "data-ha-home" not in html
    assert "shell.js" not in html


def test_the_option_sends_everyone_to_one_dashboard(build_client: ClientFactory) -> None:
    with build_client({**ENGLISH, "HERPKEEPER_DASHBOARD_PATH": "/jarvis-mobil"}) as client:
        html = client.get("/", headers=INGRESS).text

    assert html.count('href="/jarvis-mobil" target="_top" data-ha-home') == 2


def test_the_way_back_is_in_czech(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        html = client.get("/", headers=INGRESS).text

    assert 'aria-label="Zpět na dashboard"' in html
    assert ">Zpět na dashboard</span>" in html


@pytest.mark.parametrize(
    "path", ["", "/", "/jarvis-mobil", "/jarvis-mobil/teraria", "/home/overview"]
)
def test_a_dashboard_path_is_a_path_of_the_frontend(path: str) -> None:
    assert Settings(dashboard_path=path).dashboard_path == path


@pytest.mark.parametrize(
    "path",
    [
        "jarvis-mobil",
        "https://example.com/",
        "//example.com",
        "/./x",
        "/a b",
        '/x"onclick',
        "/x?y=1",
        "javascript:alert(1)",
    ],
)
def test_a_dashboard_path_cannot_lead_off_home_assistant(path: str) -> None:
    """The link is put into an href: no other site, no script, no quoting out of it."""
    with pytest.raises(ValidationError):
        Settings(dashboard_path=path)


def test_the_script_only_takes_over_a_plain_click_inside_the_frontend() -> None:
    script = (STATIC_DIR / "shell.js").read_text(encoding="utf-8")

    assert "top.location.origin !== window.location.origin" in script
    assert 'new top.CustomEvent("location-changed"' in script
    for modifier in ("metaKey", "ctrlKey", "shiftKey", "altKey"):
        assert modifier in script
