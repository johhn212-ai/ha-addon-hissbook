"""The Czech of the panel speaks to the keeper as "ty", everywhere.

The screens, the option descriptions and the catalogue's care sheets were
written by different hands over time, and the formal "vy" crept in beside the
informal "ty". These checks keep one voice: no formal pronoun, and no verb in
the second person plural, in any Czech text the add-on ships.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml
from babel.messages.pofile import read_po

from app.catalogue_source import DATA_DIR

APP = Path(__file__).resolve().parents[1] / "app"
ADDON = APP.parent

# Second person plural: the imperative (držte, nechte) and the present tense
# (máte, víte, najdete), and the formal pronouns. Words that only end the same
# way are listed apart: "zvířete" is a genitive, "čte" a third person.
FORMAL = re.compile(r"\b(\w+te|[Vv]aš\w*|[Vv]ám|[Vv]ás|[Vv]ámi|abyste)\b")
NOT_FORMAL = frozenset(
    {
        "zvířete",
        "čte",
        "přečte",
        "načte",
        "roste",
        "nedoroste",
        "kvete",
        "poté",
        "dospěte",
        "neroste",
        "phosphate",
        # A gene of the ball python, named in English.
        "chocolate",
    }
)


def _formal_words(text: str) -> list[str]:
    return [word for word in FORMAL.findall(text) if word.lower() not in NOT_FORMAL]


def _czech_strings(node: object, inside_czech: bool = False) -> list[str]:
    if isinstance(node, dict):
        found: list[str] = []
        for key, value in node.items():
            found += _czech_strings(value, inside_czech or key == "cs")
        return found
    if isinstance(node, list):
        return [text for item in node for text in _czech_strings(item, inside_czech)]
    return [node] if inside_czech and isinstance(node, str) else []


def test_the_screens_speak_to_the_keeper_informally() -> None:
    with (APP / "locales" / "cs" / "LC_MESSAGES" / "messages.po").open("rb") as handle:
        catalogue = read_po(handle)

    formal = {}
    for message in catalogue:
        if not message.id:
            continue
        strings = message.string if isinstance(message.string, tuple) else (message.string,)
        for text in strings:
            if words := _formal_words(text or ""):
                formal[str(message.id)] = words

    assert formal == {}


def test_the_option_descriptions_speak_informally() -> None:
    options = yaml.safe_load((ADDON / "translations" / "cs.yaml").read_text(encoding="utf-8"))
    texts = [
        str(value) for option in options["configuration"].values() for value in option.values()
    ]

    assert [word for text in texts for word in _formal_words(text)] == []


@pytest.mark.parametrize("seed", sorted(DATA_DIR.glob("*.yaml")), ids=lambda path: path.name)
def test_the_catalogue_speaks_informally(seed: Path) -> None:
    data = yaml.safe_load(seed.read_text(encoding="utf-8"))

    assert [word for text in _czech_strings(data) for word in _formal_words(text)] == []


def test_the_formal_forms_are_what_the_check_looks_for() -> None:
    """The check itself: it catches the formal forms and lets the ordinary words be."""
    assert _formal_words("Vyhřívané místo držte na 30 °C a nechte ho vychladnout.") == [
        "držte",
        "nechte",
    ]
    assert _formal_words("Vaše data, pokud víte, kde jste.") == ["Vaše", "víte", "jste"]
    assert _formal_words("Karta zvířete, kterou čte a přečte.") == []
