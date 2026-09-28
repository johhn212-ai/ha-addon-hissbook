"""The shipped reference data loads once and stays put."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import session_scope
from app.enums import Inheritance
from app.migrate import upgrade_to_head
from app.models import Gene, NamedCombo, Species
from app.seeding import SeedError, load_seed


def test_seed_populates_the_reference_data(seeded_session: Session) -> None:
    assert seeded_session.scalar(select(func.count()).select_from(Species)) == 21
    assert seeded_session.scalar(select(func.count()).select_from(Gene)) > 30
    assert seeded_session.scalar(select(func.count()).select_from(NamedCombo)) > 5


def test_seed_is_idempotent(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        first = load_seed(session)
    with session_scope() as session:
        second = load_seed(session)

    assert first.changed
    assert not second.changed

    with session_scope() as session:
        assert session.scalar(select(func.count()).select_from(Gene)) == (
            first.genes_added + second.genes_added
        )


def test_species_carry_both_languages(seeded_session: Session) -> None:
    species = seeded_session.scalar(select(Species).where(Species.code == "python_regius"))

    assert species is not None
    assert species.latin == "Python regius"
    assert species.uid_prefix == "PR"
    assert species.name_i18n["en"] == "Ball python"
    assert species.name_i18n["cs"] == "Krajta královská"


@pytest.mark.parametrize(
    ("name", "inheritance", "complex_name"),
    [
        ("Clown", Inheritance.RECESSIVE, "clown"),
        ("Cryptic", Inheritance.RECESSIVE, "clown"),
        ("Piebald", Inheritance.RECESSIVE, None),
        ("Lesser", Inheritance.INCOMPLETE_DOMINANT, "bel"),
        ("Yellow Belly", Inheritance.INCOMPLETE_DOMINANT, "superstripe"),
        ("Pinstripe", Inheritance.DOMINANT, None),
        ("Spider", Inheritance.DOMINANT, "spider"),
    ],
)
def test_genes_have_the_expected_shape(
    seeded_session: Session, name: str, inheritance: Inheritance, complex_name: str | None
) -> None:
    gene = seeded_session.scalar(select(Gene).where(Gene.name == name))

    assert gene is not None
    assert gene.inheritance == inheritance
    assert gene.complex == complex_name


def test_wobble_genes_are_marked(seeded_session: Session) -> None:
    spider = seeded_session.scalar(select(Gene).where(Gene.name == "Spider"))
    sable = seeded_session.scalar(select(Gene).where(Gene.name == "Sable"))

    assert spider is not None
    assert spider.wobble
    assert sable is not None
    assert sable.super_wobble


def test_desert_carries_a_translated_warning(seeded_session: Session) -> None:
    desert = seeded_session.scalar(select(Gene).where(Gene.name == "Desert"))

    assert desert is not None
    assert desert.warning_i18n is not None
    assert "infertile" in desert.warning_i18n["en"]
    assert "neplodné" in desert.warning_i18n["cs"]


def test_named_combos_point_at_real_genes(seeded_session: Session) -> None:
    lesser = seeded_session.scalar(select(Gene).where(Gene.name == "Lesser"))
    mojave = seeded_session.scalar(select(Gene).where(Gene.name == "Mojave"))
    assert lesser is not None
    assert mojave is not None
    pair = sorted((lesser.id, mojave.id))

    combo = seeded_session.scalar(
        select(NamedCombo).where(NamedCombo.gene_a_id == pair[0], NamedCombo.gene_b_id == pair[1])
    )

    assert combo is not None
    assert combo.name == "BEL"


def test_super_forms_are_recorded_as_a_gene_paired_with_itself(seeded_session: Session) -> None:
    yellow_belly = seeded_session.scalar(select(Gene).where(Gene.name == "Yellow Belly"))
    assert yellow_belly is not None

    combo = seeded_session.scalar(
        select(NamedCombo).where(
            NamedCombo.gene_a_id == yellow_belly.id, NamedCombo.gene_b_id == yellow_belly.id
        )
    )

    assert combo is not None
    assert combo.name == "Ivory"


def test_a_gene_for_an_unknown_species_is_refused(isolated_database: Path, tmp_path: Path) -> None:
    upgrade_to_head()
    directory = tmp_path / "seed"
    directory.mkdir()
    (directory / "species.yaml").write_text("[]", encoding="utf-8")
    (directory / "genes.yaml").write_text(
        "nonexistent_species:\n  - name: X\n    inheritance: dom\n", encoding="utf-8"
    )
    (directory / "named_combos.yaml").write_text("{}", encoding="utf-8")

    with session_scope() as session, pytest.raises(SeedError, match="unknown species"):
        load_seed(session, directory)
