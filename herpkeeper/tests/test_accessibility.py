"""Things a screen reader, a keyboard or weaker eyes need from every page.

Each of these was found by an automated check (axe-core) run over the panel
in both themes; the tests keep them from coming back.
"""

from __future__ import annotations

import re

import pytest

from app import codes
from app.templating import STATIC_DIR
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
STYLESHEET = (STATIC_DIR / "app.css").read_text(encoding="utf-8")


def _tokens(block_start: str) -> dict[str, str]:
    start = STYLESHEET.index(block_start)
    body = STYLESHEET[start : STYLESHEET.index("}", start)]
    return dict(re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{6})", body))


def _luminance(colour: str) -> float:
    channels = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(one: str, other: str) -> float:
    lighter, darker = sorted((_luminance(one), _luminance(other)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


@pytest.mark.parametrize("block", [":root {", ':root[data-theme="dark"] {'])
def test_quiet_text_is_readable_on_every_ground(block: str) -> None:
    """Muted text sits on chips and labels as small as 11 px: it needs 4.5 to 1."""
    tokens = _tokens(block)

    for ground in ("bg", "surface", "raised"):
        assert _contrast(tokens["fg-muted"], tokens[ground]) >= 4.5, ground
        assert _contrast(tokens["fg"], tokens[ground]) >= 7, ground


def test_a_qr_code_is_hidden_from_screen_readers_beside_its_words() -> None:
    drawing = codes.qr_svg("HK:PR-0001")

    assert 'aria-hidden="true"' in drawing
    assert 'role="img"' not in drawing


def test_a_drawing_with_links_in_it_is_a_group_not_a_picture(build_client: ClientFactory) -> None:
    from app import housing_wizard
    from app.db import session_scope

    with build_client(ENGLISH) as client:
        with session_scope() as session:
            housing_wizard.build_rack(
                session,
                {
                    "name": "RQ",
                    "shelf_count": "1",
                    "column_count": "2",
                    "width_mm": "420",
                    "shelf_pitch_mm": "150",
                    "shelf_thickness_mm": "18",
                    "divider_mm": "18",
                },
            )
        page = client.get("/housing").text

    drawings = re.findall(r'<svg class="elevation[^"]*"[^>]*role="(\w+)"', page)
    assert drawings
    assert "img" not in drawings


def test_every_search_box_and_scrolling_table_can_be_named_and_reached(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/new").text
        labels = client.get("/labels").text
        plan = client.get("/feeders/plan").text

    assert 'role="search" aria-label="Find"' in page
    assert re.search(r'<select class="field" name="species_id" aria-label="Species">', labels)
    for wrap in re.findall(r'<div class="table-wrap"[^>]*>', plan):
        assert 'tabindex="0"' in wrap
        assert "aria-label=" in wrap


@pytest.mark.parametrize(
    ("option", "supervisor", "expected"),
    [
        ("", "Europe/Prague", "Europe/Prague"),
        ("America/New_York", "Europe/Prague", "America/New_York"),
        ("", "", "UTC"),
        ("", "Not/AZone", "UTC"),
    ],
)
def test_an_empty_time_zone_option_means_home_assistants_zone(
    monkeypatch: pytest.MonkeyPatch, option: str, supervisor: str, expected: str
) -> None:
    """The option's help says an empty value is Home Assistant's zone, which arrives as TZ."""
    from app.i18n import get_timezone
    from app.settings import get_settings

    monkeypatch.setenv("HERPKEEPER_TIMEZONE", option)
    monkeypatch.setenv("TZ", supervisor)
    get_settings.cache_clear()
    try:
        assert str(get_timezone()) == expected
    finally:
        get_settings.cache_clear()


def test_a_size_with_nothing_left_still_shows_its_warning_on_the_bar() -> None:
    assert ".is-low .level {" in STYLESHEET
    assert ".is-negative .level {" in STYLESHEET
