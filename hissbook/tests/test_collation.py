"""Names sorted the way a reader of the language expects, and never shown blank."""

from __future__ import annotations

import pytest

from app.i18n import collation_key, local_text, set_language


def _czech(names: list[str]) -> list[str]:
    return sorted(names, key=lambda name: collation_key(name, "cs"))


def test_ch_is_a_letter_of_its_own_after_h() -> None:
    """A Czech keeper looks for the chameleon after the boa, not after the axolotl."""
    assert _czech(["Korálovka", "Chameleon", "Hroznýš", "Axolotl"]) == [
        "Axolotl",
        "Hroznýš",
        "Chameleon",
        "Korálovka",
    ]


def test_the_czech_letters_of_their_own_follow_their_base() -> None:
    assert _czech(["Želva", "Zmije", "Šváb", "Sklípkan", "Čolek", "Cvrček", "Řasa", "Rosnice"]) == [
        "Cvrček",
        "Čolek",
        "Rosnice",
        "Řasa",
        "Sklípkan",
        "Šváb",
        "Zmije",
        "Želva",
    ]


def test_any_other_accent_sorts_with_its_letter() -> None:
    assert _czech(["Užovka", "Úhoř", "Tilikva"]) == ["Tilikva", "Úhoř", "Užovka"]


def test_english_ignores_accents_and_knows_nothing_of_ch() -> None:
    names = ["Chameleon", "Boa", "Écrevisse", "Dragon"]

    assert sorted(names, key=lambda name: collation_key(name, "en")) == [
        "Boa",
        "Chameleon",
        "Dragon",
        "Écrevisse",
    ]


@pytest.mark.parametrize("language", ["cs", "en"])
def test_a_name_written_in_one_language_is_shown_in_the_other(language: str) -> None:
    """A species a keeper wrote down in Czech alone still has a label in English."""
    set_language(language)
    try:
        assert local_text({"cs": "Užovka"}) == "Užovka"
        assert local_text({"en": "Corn snake"}) == "Corn snake"
    finally:
        set_language("en")
