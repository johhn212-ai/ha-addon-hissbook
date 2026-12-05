"""The look of the panel: palette, theme and density, set for everyone and per browser.

The options set the look the whole household sees. A keeper who wants their
own picks it on the Look page, and it stays in their browser only: the phone
by the racks can be dark and compact while the computer upstairs is not.
"""

from __future__ import annotations

import re
from http import HTTPStatus

import httpx2
import pytest
import yaml

from app import look
from app.ingress import CSRF_COOKIE
from app.settings import Settings
from app.templating import STATIC_DIR
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
INGRESS_PREFIX = "/api/hassio_ingress/abcdef0123456789"
CZECH = {"HERPKEEPER_LANGUAGE": "cs"}
ADDON = STATIC_DIR.parents[1]


def _html(page: httpx2.Response) -> str:
    match = re.search(r"<html [^>]*>", page.text)
    assert match is not None
    return match.group(0)


def _token(client: httpx2.Client) -> str:
    client.get("/look")
    return client.cookies[CSRF_COOKIE]


def _choose(client: httpx2.Client, **fields: str) -> httpx2.Response:
    return client.post(
        "/look",
        data={"csrf_token": _token(client), **fields},
        follow_redirects=False,
    )


def test_the_options_set_the_look_for_everyone(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        plain = _html(client.get("/"))
    env = {
        **ENGLISH,
        "HERPKEEPER_PALETTE": "velin",
        "HERPKEEPER_THEME": "dark",
        "HERPKEEPER_DENSITY": "compact",
    }
    with build_client(env) as client:
        chosen = _html(client.get("/"))

    assert 'data-palette="terarium"' in plain
    assert 'data-theme="auto"' in plain
    assert 'data-density="comfortable"' in plain
    assert 'data-palette="velin"' in chosen
    assert 'data-theme="dark"' in chosen
    assert 'data-density="compact"' in chosen


def test_a_keeper_keeps_their_own_look_in_their_browser(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        answer = _choose(client, palette="velin", theme="dark", density="compact")
        page = client.get("/animals")
        cookie = answer.headers["set-cookie"]

    assert answer.status_code == HTTPStatus.SEE_OTHER
    assert answer.headers["location"] == "/look?saved=1"
    assert f"{look.LOOK_COOKIE}=velin.dark.compact" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie or "SameSite=Strict" in cookie
    assert f"Max-Age={look.MAX_AGE}" in cookie
    html = _html(page)
    assert 'data-palette="velin"' in html
    assert 'data-theme="dark"' in html
    assert 'data-density="compact"' in html


def test_another_browser_still_sees_the_options_look(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        _choose(client, palette="velin", theme="light", density="compact")
        client.cookies.delete(look.LOOK_COOKIE)
        html = _html(client.get("/"))

    assert 'data-palette="terarium"' in html
    assert 'data-theme="auto"' in html


def test_the_page_shows_the_look_in_use_and_where_it_comes_from(
    build_client: ClientFactory,
) -> None:
    with build_client({**ENGLISH, "HERPKEEPER_PALETTE": "velin"}) as client:
        before = client.get("/look")
        _choose(client, palette="terarium", theme="dark", density="comfortable")
        after = client.get("/look?saved=1")

    assert before.status_code == HTTPStatus.OK
    assert re.search(r'value="velin" checked', before.text)
    assert "This browser follows the look set in the add-on" in before.text
    assert "/look/reset" not in before.text
    assert re.search(r'value="terarium" checked', after.text)
    assert re.search(r'value="dark" checked', after.text)
    assert "This browser keeps its own look." in after.text
    assert "/look/reset" in after.text
    assert 'role="status"' in after.text


def test_going_back_follows_the_options_again(build_client: ClientFactory) -> None:
    env = {**ENGLISH, "HERPKEEPER_THEME": "light"}
    with build_client(env) as client:
        _choose(client, palette="velin", theme="dark", density="compact")
        answer = client.post(
            "/look/reset", data={"csrf_token": _token(client)}, follow_redirects=False
        )
        html = _html(client.get("/"))

    assert answer.status_code == HTTPStatus.SEE_OTHER
    assert answer.headers["location"] == "/look?reset=1"
    assert look.LOOK_COOKIE not in client.cookies
    assert 'data-palette="terarium"' in html
    assert 'data-theme="light"' in html
    assert 'data-density="comfortable"' in html


def test_a_choice_needs_the_form_token(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        client.get("/look")
        answer = client.post("/look", data={"palette": "velin"}, follow_redirects=False)
        reset = client.post("/look/reset", follow_redirects=False)

    assert answer.status_code == HTTPStatus.FORBIDDEN
    assert reset.status_code == HTTPStatus.FORBIDDEN
    assert look.LOOK_COOKIE not in client.cookies


def test_a_value_not_offered_keeps_what_the_browser_had(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        _choose(client, palette="velin", theme="dark", density="compact")
        _choose(client, palette="<script>", theme="sepia")
        kept = client.cookies[look.LOOK_COOKIE]
        page = client.get("/")

    assert kept == "velin.dark.compact"
    html = _html(page)
    assert 'data-palette="velin"' in html
    assert 'data-theme="dark"' in html
    assert 'data-density="compact"' in html
    assert "<script>" not in page.text
    assert "sepia" not in page.text


def test_behind_ingress_the_choice_returns_to_the_page_under_its_prefix(
    build_client: ClientFactory,
) -> None:
    """Home Assistant serves the panel under a path of its own; the way back keeps it."""
    prefix = {"X-Ingress-Path": INGRESS_PREFIX}
    with build_client(ENGLISH) as client:
        page = client.get("/look", headers=prefix)
        token = client.cookies[CSRF_COOKIE]
        saved = client.post(
            "/look",
            data={"csrf_token": token, "palette": "velin"},
            headers=prefix,
            follow_redirects=False,
        )
        reset = client.post(
            "/look/reset", data={"csrf_token": token}, headers=prefix, follow_redirects=False
        )

    assert f'action="{INGRESS_PREFIX}/look"' in page.text
    assert f'action="{INGRESS_PREFIX}/look/reset"' not in page.text
    assert saved.headers["location"] == f"{INGRESS_PREFIX}/look?saved=1"
    assert reset.headers["location"] == f"{INGRESS_PREFIX}/look?reset=1"


@pytest.mark.parametrize(
    "value",
    [
        "",
        "velin",
        "velin.dark",
        "velin.dark.compact.extra",
        "velin.purple.compact",
        "VELIN.dark.compact",
        'velin.dark.compact"',
        "velin..compact",
    ],
)
def test_a_cookie_that_is_not_exactly_a_look_is_ignored(
    build_client: ClientFactory, value: str
) -> None:
    assert look.decode(value) is None

    with build_client(ENGLISH) as client:
        client.cookies.set(look.LOOK_COOKIE, value)
        page = client.get("/")

    assert page.status_code == HTTPStatus.OK
    assert 'data-palette="terarium"' in _html(page)


def test_every_combination_is_kept_and_read_back() -> None:
    for palette in look.PALETTES:
        for theme in look.THEMES:
            for density in look.DENSITIES:
                chosen = look.Look(palette=palette, theme=theme, density=density)
                assert look.decode(chosen.encode()) == chosen


def test_the_form_keeps_a_field_it_lacks() -> None:
    fallback = look.Look(palette="velin", theme="dark", density="compact")

    assert look.from_form(None, None, None, fallback) == fallback
    assert look.from_form("terarium", "", "x", fallback) == look.Look(
        palette="terarium", theme="dark", density="compact"
    )


def test_the_look_page_is_in_the_menus(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        home = client.get("/")
        more = client.get("/menu")
        page = client.get("/look")

    assert re.search(r'class="sidenav-link" href="/look"', home.text)
    assert re.search(r'class="tile" href="/look"', more.text)
    assert re.search(r'class="sidenav-link" href="/look"[^>]*aria-current="page"', page.text)
    # On a phone the Look page is reached through More, which is marked.
    assert re.search(r'class="tab" href="/menu" aria-current="true"', page.text)


def test_the_look_page_speaks_czech(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        page = client.get("/look")

    for words in ("Vzhled", "Paleta", "Motiv", "Hustota", "Vždy tmavý", "Kompaktní", "Uložit"):
        assert words in page.text


def test_every_option_is_described_in_both_languages_and_matches_the_settings() -> None:
    """The Supervisor shows an option's name and description from these files."""
    config = yaml.safe_load((ADDON / "config.yaml").read_text(encoding="utf-8"))
    fields = Settings.model_fields

    for name, default in config["options"].items():
        assert name in config["schema"], name
        assert name in fields, name
        assert fields[name].default == default or str(fields[name].default) == str(default), name
    for language in ("en", "cs"):
        described = yaml.safe_load(
            (ADDON / "translations" / f"{language}.yaml").read_text(encoding="utf-8")
        )["configuration"]
        for name in config["schema"]:
            assert described.get(name, {}).get("name"), (language, name)
            assert described[name].get("description"), (language, name)


def test_the_options_offer_exactly_the_looks_the_panel_knows() -> None:
    config = yaml.safe_load((ADDON / "config.yaml").read_text(encoding="utf-8"))
    schema = config["schema"]

    assert schema["palette"] == f"list({'|'.join(look.PALETTES)})"
    assert schema["theme"] == f"list({'|'.join(look.THEMES)})"
    assert schema["density"] == f"list({'|'.join(look.DENSITIES)})"
