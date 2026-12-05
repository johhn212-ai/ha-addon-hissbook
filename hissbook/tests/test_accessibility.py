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


def _declarations(block_start: str) -> dict[str, str]:
    """Every declaration of a block, colours or not, as written."""
    start = STYLESHEET.index(block_start)
    body = STYLESHEET[start + len(block_start) : STYLESHEET.index("}", start)]
    body = re.sub(r"/\*.*?\*/", "", body, flags=re.DOTALL)
    pairs = (line.strip().rstrip(";").split(":", 1) for line in body.split(";\n"))
    return {name.strip(): value.strip() for name, value in (p for p in pairs if len(p) == 2)}


def _tokens(block_start: str) -> dict[str, str]:
    return {
        name[2:]: value
        for name, value in _declarations(block_start).items()
        if name.startswith("--") and re.fullmatch(r"#[0-9a-fA-F]{6}", value)
    }


def _luminance(colour: str) -> float:
    channels = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(one: str, other: str) -> float:
    lighter, darker = sorted((_luminance(one), _luminance(other)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


# Each palette in each theme, as the blocks that apply to it, in the order
# the stylesheet applies them.
PALETTES = {
    ("terarium", "light"): [":root {"],
    ("terarium", "dark"): [":root {", ':root[data-theme="dark"] {'],
    ("velin", "light"): [":root {", ':root[data-palette="velin"] {'],
    ("velin", "dark"): [
        ":root {",
        ':root[data-theme="dark"] {',
        ':root[data-palette="velin"] {',
        ':root[data-palette="velin"][data-theme="dark"] {',
    ],
    # Always dark: the one block wins over the dark blocks in either theme.
    ("jarvis", "light"): [":root {", ':root[data-palette="jarvis"] {'],
    ("jarvis", "dark"): [":root {", ':root[data-theme="dark"] {', ':root[data-palette="jarvis"] {'],
}


def _palette(blocks: list[str]) -> dict[str, str]:
    tokens: dict[str, str] = {}
    for block in blocks:
        tokens.update(_tokens(block))
    return tokens


@pytest.mark.parametrize("look", sorted(PALETTES), ids="-".join)
def test_every_text_is_readable_on_every_ground_in_every_palette(look: tuple[str, str]) -> None:
    """Muted text sits on chips and labels as small as 11 px: it needs 4.5 to 1.

    So do links and the words that carry a state, which are coloured; and the
    words on a button against the button.
    """
    tokens = _palette(PALETTES[look])

    for ground in ("bg", "surface", "raised"):
        assert _contrast(tokens["fg"], tokens[ground]) >= 7, ground
        for colour in ("fg-muted", "sand", "jade", "sky", "rust", "rose"):
            assert _contrast(tokens[colour], tokens[ground]) >= 4.5, (colour, ground)
    assert _contrast(tokens["sand-ink"], tokens["sand-solid"]) >= 4.5
    # Amber marks what needs attention as a fill (stock running low, a box
    # in use), so it needs 3 to 1 as a shape, and must not read as the green
    # of what is fine or the red-brown of what is out of range.
    for ground in ("bg", "surface", "raised"):
        assert _contrast(tokens["amber"], tokens[ground]) >= 3, ground
    assert tokens["amber"] not in (tokens["jade"], tokens["rust"])
    # A badge such as "Running low" sets the ground's colour on amber.
    assert _contrast(tokens["surface"], tokens["amber"]) >= 4.5


@pytest.mark.parametrize(
    ("by_the_system", "chosen"),
    [
        (':root:not([data-theme="light"]) {', ':root[data-theme="dark"] {'),
        (
            ':root[data-palette="velin"]:not([data-theme="light"]) {',
            ':root[data-palette="velin"][data-theme="dark"] {',
        ),
    ],
)
def test_dark_by_the_system_is_the_same_as_dark_by_choice(by_the_system: str, chosen: str) -> None:
    """The dark tokens are written twice; the two copies must not drift apart."""
    system = {k: v for k, v in _declarations(by_the_system).items() if k != "color-scheme"}
    choice = {k: v for k, v in _declarations(chosen).items() if k != "color-scheme"}

    assert system == choice
    assert "--figure-ink" in choice


def test_an_explicit_light_theme_draws_the_browsers_own_controls_light() -> None:
    """Radios, select lists and scroll bars follow color-scheme, not the tokens."""
    assert _declarations(':root[data-theme="light"] {') == {"color-scheme": "light"}
    assert _declarations(':root[data-theme="dark"] {')["color-scheme"] == "dark"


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


def test_jarvis_stays_dark_after_every_dark_block() -> None:
    """Jarvis wins in either theme only because it comes after the dark blocks."""
    jarvis = STYLESHEET.index(':root[data-palette="jarvis"] {')
    for dark in (
        ':root:not([data-theme="light"]) {',
        ':root[data-theme="dark"] {',
        ':root[data-palette="velin"][data-theme="dark"] {',
    ):
        assert STYLESHEET.index(dark) < jarvis, dark
    assert _declarations(':root[data-palette="jarvis"] {')["color-scheme"] == "dark"
