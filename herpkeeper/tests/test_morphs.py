"""Composing the readable morph name."""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import Zygosity
from app.models import Gene, NamedCombo
from app.morphs import CarriedGene, combo_lookup, compose_morph_name


def _gene(session: Session, name: str) -> Gene:
    gene = session.scalar(select(Gene).where(Gene.name == name))
    assert gene is not None
    return gene


def _combos(session: Session) -> dict[tuple[int, int], str]:
    return combo_lookup(list(session.scalars(select(NamedCombo))))


def _carried(session: Session, *entries: tuple[str, Zygosity, int | None]) -> list[CarriedGene]:
    return [
        CarriedGene(gene=_gene(session, name), zygosity=zygosity, probability=probability)
        for name, zygosity, probability in entries
    ]


def test_an_animal_without_genes_is_normal(seeded_session: Session) -> None:
    assert compose_morph_name([], _combos(seeded_session)) == "Normal"


def test_a_single_incomplete_dominant_is_named_plainly(seeded_session: Session) -> None:
    carried = _carried(seeded_session, ("Pastel", Zygosity.SINGLE, None))

    assert compose_morph_name(carried, _combos(seeded_session)) == "Pastel"


def test_a_super_uses_its_named_form(seeded_session: Session) -> None:
    carried = _carried(seeded_session, ("Pastel", Zygosity.SUPER, None))

    assert compose_morph_name(carried, _combos(seeded_session)) == "Super Pastel"


def test_two_genes_of_one_complex_use_the_hobby_name(seeded_session: Session) -> None:
    carried = _carried(
        seeded_session, ("Lesser", Zygosity.SINGLE, None), ("Mojave", Zygosity.SINGLE, None)
    )

    assert compose_morph_name(carried, _combos(seeded_session)) == "BEL"


def test_a_super_with_its_own_name_wins(seeded_session: Session) -> None:
    carried = _carried(seeded_session, ("Yellow Belly", Zygosity.SUPER, None))

    assert compose_morph_name(carried, _combos(seeded_session)) == "Ivory"


def test_a_complex_pair_without_a_name_lists_both(seeded_session: Session) -> None:
    carried = _carried(
        seeded_session, ("Spider", Zygosity.SINGLE, None), ("Spotnose", Zygosity.SINGLE, None)
    )

    name = compose_morph_name(carried, _combos(seeded_session))

    assert "Spider" in name
    assert "Spotnose" in name


def test_visual_recessive_follows_the_visible_genes(seeded_session: Session) -> None:
    carried = _carried(
        seeded_session, ("Clown", Zygosity.VISUAL, None), ("Pastel", Zygosity.SINGLE, None)
    )

    assert compose_morph_name(carried, _combos(seeded_session)) == "Pastel Clown"


def test_hets_come_after_the_visible_genes(seeded_session: Session) -> None:
    carried = _carried(
        seeded_session,
        ("Pastel", Zygosity.SINGLE, None),
        ("Piebald", Zygosity.HET, None),
    )

    assert compose_morph_name(carried, _combos(seeded_session)) == "Pastel het Piebald"


def test_possible_hets_come_last_and_carry_the_percentage(seeded_session: Session) -> None:
    carried = _carried(
        seeded_session,
        ("Pastel", Zygosity.SINGLE, None),
        ("Clown", Zygosity.VISUAL, None),
        ("Albino", Zygosity.HET, None),
        ("Piebald", Zygosity.POSSIBLE_HET, 66),
    )

    assert (
        compose_morph_name(carried, _combos(seeded_session))
        == "Pastel Clown het Albino 66% poss het Piebald"
    )


@pytest.mark.parametrize(
    ("first", "second"),
    [("Lesser", "Mojave"), ("Mojave", "Lesser")],
)
def test_the_order_of_a_pair_does_not_matter(
    seeded_session: Session, first: str, second: str
) -> None:
    carried = _carried(
        seeded_session, (first, Zygosity.SINGLE, None), (second, Zygosity.SINGLE, None)
    )

    assert compose_morph_name(carried, _combos(seeded_session)) == "BEL"


def test_a_line_bred_colour_is_only_ever_visual() -> None:
    from app.enums import Inheritance
    from app.forms import ERROR_POLYGENIC_VISUAL

    assert Inheritance("poly") is Inheritance.POLYGENIC
    assert "visual" in ERROR_POLYGENIC_VISUAL
