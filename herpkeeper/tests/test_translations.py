"""The catalogues stay in step with the source and Czech stays complete."""

from __future__ import annotations

from pathlib import Path
from typing import Final

import pytest
from babel.messages.extract import extract_from_dir
from babel.messages.pofile import read_po

from app.i18n import DEFAULT_LANGUAGE, LOCALES_DIR, SUPPORTED_LANGUAGES

ADDON_DIR: Final[Path] = Path(__file__).resolve().parent.parent
POT_FILE: Final[Path] = LOCALES_DIR / "messages.pot"

METHOD_MAP: Final[list[tuple[str, str]]] = [
    ("app/**.py", "python"),
    ("app/templates/**.html", "jinja2"),
]
OPTIONS_MAP: Final[dict[str, dict[str, str]]] = {
    "app/templates/**.html": {"extensions": "jinja2.ext.i18n"},
}
KEYWORDS: Final[dict[str, None]] = {"_": None, "gettext": None, "N_": None}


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


def _catalogue_messages(path: Path) -> set[str]:
    with path.open("rb") as handle:
        catalogue = read_po(handle)
    return {str(message.id) for message in catalogue if message.id}


def test_template_matches_the_source() -> None:
    assert _catalogue_messages(POT_FILE) == _source_messages(), (
        "messages.pot is out of date, run scripts/update-translations.sh"
    )


@pytest.mark.parametrize("language", SUPPORTED_LANGUAGES)
def test_catalogue_covers_every_message(language: str) -> None:
    path = LOCALES_DIR / language / "LC_MESSAGES" / "messages.po"

    assert _catalogue_messages(path) == _catalogue_messages(POT_FILE), (
        f"the {language} catalogue is out of date, run scripts/update-translations.sh"
    )


@pytest.mark.parametrize(
    "language", [code for code in SUPPORTED_LANGUAGES if code != DEFAULT_LANGUAGE]
)
def test_catalogue_has_no_gaps(language: str) -> None:
    path = LOCALES_DIR / language / "LC_MESSAGES" / "messages.po"
    with path.open("rb") as handle:
        catalogue = read_po(handle)

    missing = sorted(str(message.id) for message in catalogue if message.id and not message.string)
    fuzzy = sorted(str(message.id) for message in catalogue if message.id and message.fuzzy)

    assert not missing, f"untranslated {language} strings: {missing}"
    assert not fuzzy, f"fuzzy {language} strings: {fuzzy}"
