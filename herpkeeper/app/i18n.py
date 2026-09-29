"""Translation catalogues, language negotiation and locale-aware formatting."""

from __future__ import annotations

import logging
import os
import unicodedata
from contextvars import ContextVar
from datetime import date, datetime, tzinfo
from decimal import Decimal
from pathlib import Path
from typing import Final
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from babel import Locale
from babel.dates import format_date as _babel_format_date
from babel.dates import format_datetime as _babel_format_datetime
from babel.numbers import format_currency as _babel_format_currency
from babel.numbers import format_decimal as _babel_format_decimal
from babel.support import NullTranslations, Translations

from app.settings import get_settings

LOCALES_DIR: Final[Path] = Path(__file__).parent / "locales"
DOMAIN: Final[str] = "messages"
DEFAULT_LANGUAGE: Final[str] = "en"
SUPPORTED_LANGUAGES: Final[tuple[str, ...]] = ("en", "cs")
# English is the source language, so it needs no catalogue of its own.
TRANSLATED_LANGUAGES: Final[tuple[str, ...]] = ("cs",)

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

_current_language: ContextVar[str] = ContextVar("current_language", default=DEFAULT_LANGUAGE)
_catalogues: dict[str, NullTranslations] = {}
_missing_reported: set[str] = set()


def load_catalogues() -> None:
    """Load every compiled catalogue once, at start-up."""
    _catalogues.clear()
    for language in TRANSLATED_LANGUAGES:
        catalogue = Translations.load(LOCALES_DIR, [language], domain=DOMAIN)
        if isinstance(catalogue, Translations):
            _LOGGER.debug("Loaded translation catalogue for %s", language)
        else:
            _LOGGER.warning(
                "No compiled catalogue for %s, falling back to source strings", language
            )
        _catalogues[language] = catalogue


def parse_accept_language(header: str | None) -> list[str]:
    """Return the languages of an Accept-Language header, best match first."""
    if not header:
        return []
    weighted: list[tuple[float, int, str]] = []
    for position, part in enumerate(header.split(",")):
        pieces = part.strip().split(";")
        tag = pieces[0].strip()
        if not tag:
            continue
        quality = 1.0
        for piece in pieces[1:]:
            key, _, raw_value = piece.strip().partition("=")
            if key.strip() != "q":
                continue
            try:
                quality = float(raw_value)
            except ValueError:
                quality = 0.0
        if quality <= 0:
            continue
        weighted.append((quality, -position, tag))
    weighted.sort(reverse=True)
    return [tag for _, _, tag in weighted]


def negotiate_language(accept_language: str | None) -> str:
    """Pick the language to answer in, honouring the add-on option."""
    configured = get_settings().language
    if configured in SUPPORTED_LANGUAGES:
        return configured
    for tag in parse_accept_language(accept_language):
        primary = tag.replace("_", "-").split("-")[0].lower()
        if primary in SUPPORTED_LANGUAGES:
            return primary
    return DEFAULT_LANGUAGE


def set_language(language: str) -> None:
    """Set the language used by the current task."""
    _current_language.set(language if language in SUPPORTED_LANGUAGES else DEFAULT_LANGUAGE)


def get_language() -> str:
    """Return the language used by the current task."""
    return _current_language.get()


def get_locale() -> Locale:
    """Return the Babel locale used by the current task."""
    return Locale.parse(get_language())


def get_timezone() -> tzinfo:
    """Return the time zone days are counted and shown in.

    The option wins when it is set. Left empty, it is Home Assistant's own time
    zone, which the Supervisor hands every add-on as ``TZ``; outside Home
    Assistant with neither, it is UTC.
    """
    name = get_settings().timezone.strip() or os.environ.get("TZ", "").strip()
    if not name:
        return ZoneInfo("UTC")
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        _LOGGER.warning("Unknown time zone %r, using UTC", name)
        return ZoneInfo("UTC")


def local_day(moment: datetime) -> date:
    """Return the day an instant falls on in the configured time zone.

    A feeding at half past midnight in Prague is the next day's feeding, not
    the evening before, whatever UTC says.
    """
    return moment.astimezone(get_timezone()).date()


def local_today() -> date:
    """Return today in the configured time zone."""
    return datetime.now(get_timezone()).date()


def _catalogue() -> NullTranslations:
    return _catalogues.get(get_language(), NullTranslations())


def N_(message: str) -> str:  # noqa: N802
    """Mark a string for extraction without translating it at import time."""
    return message


def _is_in_catalogue(catalogue: NullTranslations, message: str) -> bool:
    """Whether the catalogue actually carries this message.

    A word can be the same in both languages — Rack is Rack in Czech — so a
    translation that equals its own source is not evidence of a missing entry.
    The catalogue is asked instead of the strings being compared.
    """
    entries = getattr(catalogue, "_catalog", None)
    if entries is None:
        return False
    return message in entries


def gettext(message: str) -> str:
    """Translate a message into the language of the current task."""
    catalogue = _catalogue()
    translated = catalogue.gettext(message)
    if get_language() != DEFAULT_LANGUAGE and not _is_in_catalogue(catalogue, message):
        key = f"{get_language()}:{message}"
        if key not in _missing_reported:
            _missing_reported.add(key)
            _LOGGER.warning("Missing %s translation for %r", get_language(), message)
    return translated


def ngettext(singular: str, plural: str, count: int) -> str:
    """Translate a message with a plural form."""
    return _catalogue().ngettext(singular, plural, count)


def local_text(mapping: dict[str, str] | None) -> str:
    """Return a stored translated name in the current language.

    Species, genes, housing rules and feeder sizes carry their names in the
    database rather than in a catalogue, because a keeper can add their own.
    English is the fallback, and a name that is missing altogether is empty
    rather than a raised exception: a name is a label on a screen, and a screen
    that will not render is worse than one that is missing a word.
    """
    if not mapping:
        return ""
    # A keeper can now write a species down in one language only, and a name
    # in Czech is a better label on the English screen than no label at all.
    return (
        mapping.get(get_language())
        or mapping.get(DEFAULT_LANGUAGE)
        or next((value for value in mapping.values() if value), "")
    )


# Czech keeps four letters of its own after their base letter, and "ch" as one
# letter between h and i. A Czech keeper looks for the veiled chameleon under
# Ch, after the boa, not under C. Every other diacritic sorts with its base
# letter. Placing the letter just after its base is done by appending a
# character that sorts after everything a name contains.
_AFTER: Final[str] = chr(0xFFFF)
_CZECH_OWN: Final[dict[str, str]] = {"č": "c", "ř": "r", "š": "s", "ž": "z"}


def _bare(character: str) -> str:
    return "".join(
        part for part in unicodedata.normalize("NFKD", character) if not unicodedata.combining(part)
    )


def collation_key(text: str, language: str | None = None) -> tuple[str, str]:
    """Return a key that sorts names the way a reader of the language expects.

    The second half of the key breaks ties by the folded original, so two
    names that differ only in an accent still come out in the same order
    every time.
    """
    folded = text.casefold()
    if (language or get_language()) != "cs":
        return ("".join(_bare(character) for character in folded), folded)

    parts: list[str] = []
    index = 0
    while index < len(folded):
        if folded.startswith("ch", index):
            parts.append("h" + _AFTER)
            index += 2
            continue
        character = folded[index]
        own = _CZECH_OWN.get(character)
        parts.append(own + _AFTER if own is not None else _bare(character))
        index += 1
    return ("".join(parts), folded)


def format_date(value: date, fmt: str = "medium") -> str:
    """Format a date for the current locale."""
    return _babel_format_date(value, format=fmt, locale=get_locale())


def format_datetime(value: datetime, fmt: str = "medium") -> str:
    """Format an instant in the configured time zone and current locale."""
    return _babel_format_datetime(value, format=fmt, tzinfo=get_timezone(), locale=get_locale())


def format_day(value: datetime, fmt: str = "medium") -> str:
    """Format the day an instant falls on in the configured time zone."""
    return format_date(value.astimezone(get_timezone()).date(), fmt)


def format_decimal(value: Decimal | float, fmt: str | None = None) -> str:
    """Format a number for the current locale."""
    return _babel_format_decimal(value, format=fmt, locale=get_locale())


def format_money(value: Decimal | float) -> str:
    """Format an amount in the configured currency."""
    return _babel_format_currency(value, get_settings().currency, locale=get_locale())


_ = gettext
