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


# Words a label table and a screen both ask for where both uses genuinely mean
# the same thing: a heading over the weights is the same word as the name of a
# weighing, a filter offering "Male" means the sex it is filtering on, and the
# column over the substrate catalogue names what a substrate part is made of. A
# word that is not on this list and is used twice is a mistake waiting to be
# translated wrongly.
SAME_MEANING: Final[frozenset[str]] = frozenset(
    {
        # The tab of the card and the kind of record: both are the animal's health.
        "Health",
        "Breeding season",
        "Female",
        # A feeding recorded on an animal and the heading of how it is fed.
        "Feeding",
        "Incubator",
        # A length measured on an animal and the length of a feeder size.
        "Length",
        "Male",
        "Not known",
        "Note",
        "Pairing",
        "Rack",
        "Shed",
        "Substrate",
        "Supplement",
        "Terrarium",
        "Weight",
    }
)


def _label_messages() -> set[str]:
    """Every string a label table in app/labels.py offers for translation."""
    extracted = extract_from_dir(
        ADDON_DIR,
        method_map=[("app/labels.py", "python")],
        keywords=KEYWORDS,
    )
    return {message for _f, _l, message, _c, _x in extracted if isinstance(message, str)}


def _template_messages() -> set[str]:
    """Every string the screens ask for directly."""
    extracted = extract_from_dir(
        ADDON_DIR,
        method_map=[("app/templates/**.html", "jinja2")],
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


def test_no_english_word_carries_two_meanings() -> None:
    """One msgid, one translation: a word used for two things gets one of them.

    This has been wrong twice in a running Home Assistant. `Breeding` was a
    status and a section of the menu, and the menu came out reading `Chovné`.
    `Filter` was a part that wears out and the button on the animal list, and
    the part came out reading `Filtrovat` — the verb.

    A word a label table offers is a name for one thing. If a screen asks for
    the same word on its own, one of the two ends up translated as the other.
    """
    shared = _label_messages() & _template_messages() - SAME_MEANING

    assert not shared, (
        "these words are both a label and a word on a screen, so one translation"
        " has to serve both meanings. If both uses do mean the same thing, add the"
        " word to SAME_MEANING; if they do not, reword one of them:"
        f" {sorted(shared)}"
    )
