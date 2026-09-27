"""The catalogues stay in step with the source and Czech stays complete."""

from __future__ import annotations

from pathlib import Path
from typing import Final

import pytest
from babel.messages.extract import extract_from_dir
from babel.messages.pofile import read_po

from app.i18n import LOCALES_DIR, TRANSLATED_LANGUAGES

ADDON_DIR: Final[Path] = Path(__file__).resolve().parent.parent
POT_FILE: Final[Path] = LOCALES_DIR / "messages.pot"

METHOD_MAP: Final[list[tuple[str, str]]] = [
    ("app/**.py", "python"),
    ("app/templates/**.html", "jinja2"),
]
OPTIONS_MAP: Final[dict[str, dict[str, str]]] = {
    "app/templates/**.html": {"extensions": "jinja2.ext.i18n"},
}
# ngettext takes two source strings, the singular and the plural; without it
# here every {% trans %}{% pluralize %} block would look like a message the
# catalogue had invented.
KEYWORDS: Final[dict[str, object]] = {
    "_": None,
    "gettext": None,
    "N_": None,
    "ngettext": (1, 2),
}


def _source_messages() -> set[str]:
    extracted = extract_from_dir(
        ADDON_DIR,
        method_map=METHOD_MAP,
        options_map=OPTIONS_MAP,
        keywords=KEYWORDS,
    )
    messages: set[str] = set()
    for _filename, _lineno, message, _comments, _context in extracted:
        if isinstance(message, str):
            messages.add(message)
        elif isinstance(message, tuple):
            messages.update(part for part in message if isinstance(part, str))
    return messages


def _incomplete(translation: str | tuple[str, ...]) -> bool:
    """Whether anything is still to be translated, plural forms included."""
    if isinstance(translation, tuple):
        return not all(translation)
    return not translation


def _catalogue_messages(path: Path) -> set[str]:
    """Every source string in a catalogue, plural forms counted one by one."""
    with path.open("rb") as handle:
        catalogue = read_po(handle)
    messages: set[str] = set()
    for message in catalogue:
        if not message.id:
            continue
        if isinstance(message.id, tuple):
            messages.update(str(part) for part in message.id)
        else:
            messages.add(str(message.id))
    return messages


def test_template_matches_the_source() -> None:
    assert _catalogue_messages(POT_FILE) == _source_messages(), (
        "messages.pot is out of date, run scripts/update-translations.sh"
    )


@pytest.mark.parametrize("language", TRANSLATED_LANGUAGES)
def test_catalogue_covers_every_message(language: str) -> None:
    path = LOCALES_DIR / language / "LC_MESSAGES" / "messages.po"

    assert _catalogue_messages(path) == _catalogue_messages(POT_FILE), (
        f"the {language} catalogue is out of date, run scripts/update-translations.sh"
    )


@pytest.mark.parametrize("language", TRANSLATED_LANGUAGES)
def test_catalogue_has_no_gaps(language: str) -> None:
    path = LOCALES_DIR / language / "LC_MESSAGES" / "messages.po"
    with path.open("rb") as handle:
        catalogue = read_po(handle)

    missing = sorted(
        str(message.id) for message in catalogue if message.id and _incomplete(message.string)
    )
    fuzzy = sorted(str(message.id) for message in catalogue if message.id and message.fuzzy)

    assert not missing, f"untranslated {language} strings: {missing}"
    assert not fuzzy, f"fuzzy {language} strings: {fuzzy}"


@pytest.mark.parametrize("language", TRANSLATED_LANGUAGES)
def test_a_plural_carries_every_form_the_language_has(language: str) -> None:
    """Czech has three forms. Two filled in and one empty reads like a child."""
    path = LOCALES_DIR / language / "LC_MESSAGES" / "messages.po"
    with path.open("rb") as handle:
        catalogue = read_po(handle)
    expected = catalogue.num_plurals

    short = {
        str(message.id): message.string
        for message in catalogue
        if message.id and message.pluralizable and len(message.string) != expected
    }

    assert not short, f"{language} plurals with the wrong number of forms: {short}"
