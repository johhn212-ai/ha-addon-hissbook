"""Language negotiation and locale aware formatting."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.i18n import (
    format_datetime,
    format_money,
    gettext,
    negotiate_language,
    parse_accept_language,
    set_language,
)
from app.settings import get_settings
from tests.conftest import ClientFactory

# The heading of the first screen, in each language.
CZECH_LEAD = "Přehled"
ENGLISH_LEAD = "Overview"


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("cs,en;q=0.8", ["cs", "en"]),
        ("en;q=0.2,cs;q=0.9", ["cs", "en"]),
        ("en-GB,en;q=0.9", ["en-GB", "en"]),
        ("cs;q=0", []),
        ("", []),
        (None, []),
    ],
)
def test_accept_language_is_ordered_by_quality(header: str | None, expected: list[str]) -> None:
    assert parse_accept_language(header) == expected


def test_czech_browser_gets_czech(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/", headers={"Accept-Language": "cs-CZ,cs;q=0.9,en;q=0.5"})

    assert CZECH_LEAD in response.text
    assert 'lang="cs"' in response.text


def test_other_browsers_get_english(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/", headers={"Accept-Language": "de-DE,de;q=0.9"})

    assert ENGLISH_LEAD in response.text
    assert 'lang="en"' in response.text


def test_missing_header_gets_english(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/")

    assert ENGLISH_LEAD in response.text


def test_option_overrides_the_browser(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "cs"}) as client:
        response = client.get("/", headers={"Accept-Language": "en-US,en;q=0.9"})

    assert CZECH_LEAD in response.text


def test_option_wins_over_negotiation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HERPKEEPER_LANGUAGE", "en")
    get_settings.cache_clear()

    assert negotiate_language("cs") == "en"

    get_settings.cache_clear()


def test_money_uses_the_configured_currency(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HERPKEEPER_CURRENCY", "EUR")
    monkeypatch.setenv("HERPKEEPER_LANGUAGE", "cs")
    get_settings.cache_clear()
    set_language("cs")

    rendered = format_money(Decimal("1234.5"))

    assert "€" in rendered
    assert "1" in rendered

    get_settings.cache_clear()


def test_datetime_uses_the_configured_time_zone(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HERPKEEPER_TIMEZONE", "Europe/Prague")
    get_settings.cache_clear()
    set_language("en")

    rendered = format_datetime(datetime(2026, 6, 1, 10, 0, tzinfo=UTC), fmt="short")

    assert "12:00" in rendered

    get_settings.cache_clear()


@contextmanager
def _warnings_from_i18n() -> Iterator[list[str]]:
    """Collect what app.i18n warns about.

    The application's own logging setup clears the root handlers, so the
    handler has to sit on the module's logger rather than on the root.
    """
    recorded: list[str] = []

    class Collector(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            recorded.append(record.getMessage())

    logger = logging.getLogger("app.i18n")
    handler = Collector(level=logging.WARNING)
    logger.addHandler(handler)
    try:
        yield recorded
    finally:
        logger.removeHandler(handler)


def test_a_word_that_is_the_same_in_both_languages_is_not_reported_missing(
    build_client: ClientFactory,
) -> None:
    """Rack is Rack in Czech. The catalogue carries it, so nothing is missing."""
    with build_client(env={"HERPKEEPER_LANGUAGE": "cs"}), _warnings_from_i18n() as warnings:
        set_language("cs")

        assert gettext("Rack") == "Rack"

    assert warnings == []


def test_a_word_the_catalogue_does_not_carry_is_reported_once(
    build_client: ClientFactory,
) -> None:
    unwritten = "Nobody has ever written this string"
    with build_client(env={"HERPKEEPER_LANGUAGE": "cs"}), _warnings_from_i18n() as warnings:
        set_language("cs")

        assert gettext(unwritten) == unwritten
        gettext(unwritten)

    assert len(warnings) == 1
    assert unwritten in warnings[0]


def test_the_panel_follows_the_system_theme_unless_told_otherwise(
    build_client: ClientFactory,
) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        auto = client.get("/")
    with build_client(env={"HERPKEEPER_LANGUAGE": "en", "HERPKEEPER_THEME": "dark"}) as client:
        dark = client.get("/")
    with build_client(env={"HERPKEEPER_LANGUAGE": "en", "HERPKEEPER_THEME": "light"}) as client:
        light = client.get("/")

    assert 'data-theme="auto"' in auto.text
    assert 'data-theme="dark"' in dark.text
    assert 'data-theme="light"' in light.text
