"""The typefaces ship with the add-on, and the stylesheet asks only for those."""

from __future__ import annotations

import re
from http import HTTPStatus
from pathlib import Path

from app.templating import STATIC_DIR
from tests.conftest import ClientFactory

FONTS_DIR = STATIC_DIR / "fonts"
STYLESHEET = STATIC_DIR / "app.css"
FAMILIES = ("ibm-plex-sans", "ibm-plex-mono", "space-grotesk", "sora")


def _named_in_stylesheet() -> set[str]:
    return set(re.findall(r'url\("fonts/([^"]+)"\)', STYLESHEET.read_text(encoding="utf-8")))


def test_every_face_the_stylesheet_names_is_shipped_and_every_shipped_one_is_named() -> None:
    shipped = {path.name for path in FONTS_DIR.glob("*.woff2")}

    assert _named_in_stylesheet()
    assert _named_in_stylesheet() == shipped


def test_the_stylesheet_loads_nothing_from_the_internet() -> None:
    stylesheet = STYLESHEET.read_text(encoding="utf-8")

    assert not re.search(r"url\(\s*[\"']?(https?:)?//", stylesheet)
    assert "@import" not in stylesheet


def test_every_weight_covers_czech_as_well_as_basic_latin() -> None:
    """A Czech page must not fall back to another face for its ř and ů."""
    named = _named_in_stylesheet()

    for name in named:
        if "-latin-ext-" in name:
            assert name.replace("-latin-ext-", "-latin-") in named, name
        else:
            assert name.replace("-latin-", "-latin-ext-") in named, name


def test_every_family_carries_its_licence() -> None:
    attribution = (FONTS_DIR / "README.md").read_text(encoding="utf-8")

    for family in FAMILIES:
        licence = FONTS_DIR / f"LICENSE-{family}.txt"
        assert "SIL Open Font License, Version 1.1" in licence.read_text(encoding="utf-8")
        assert licence.name in attribution
        assert any(path.name.startswith(family) for path in FONTS_DIR.glob("*.woff2"))


def test_a_face_is_small_and_really_a_woff2() -> None:
    for path in FONTS_DIR.glob("*.woff2"):
        assert path.read_bytes()[:4] == b"wOF2", path.name
        assert path.stat().st_size < 64 * 1024, path.name


def test_a_face_is_served_as_a_font(build_client: ClientFactory) -> None:
    name = sorted(_named_in_stylesheet())[0]
    with build_client() as client:
        response = client.get(f"/static/fonts/{name}")

    assert response.status_code == HTTPStatus.OK
    assert response.headers["content-type"] == "font/woff2"
    assert Path(name).suffix == ".woff2"
