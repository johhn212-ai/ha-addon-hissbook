"""The shipped reference data loads once and stays put."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import session_scope
from app.enums import GenotypeIssue, Inheritance, IssueZygosity, Sex
from app.migrate import upgrade_to_head
from app.models import ComboWarning, Gene, GeneComplex, NamedCombo, Species
from app.seeding import SeedError, load_seed


def test_seed_populates_the_reference_data(seeded_session: Session) -> None:
    assert seeded_session.scalar(select(func.count()).select_from(Species)) == 45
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
        # An incomplete dominant allele of its complex, as Morphpedia has it.
        ("Spider", Inheritance.INCOMPLETE_DOMINANT, "spider"),
    ],
)
def test_genes_have_the_expected_shape(
    seeded_session: Session, name: str, inheritance: Inheritance, complex_name: str | None
) -> None:
    gene = seeded_session.scalar(select(Gene).where(Gene.name == name))

    assert gene is not None
    assert gene.inheritance == inheritance
    if complex_name is None:
        assert gene.complex_id is None
    else:
        found = seeded_session.get(GeneComplex, gene.complex_id)
        assert found is not None
        assert found.catalog_key == f"python_regius.{complex_name}"


def _issues(session: Session, name: str) -> list[ComboWarning]:
    gene = session.scalar(select(Gene).where(Gene.name == name))
    assert gene is not None
    return list(
        session.scalars(
            select(ComboWarning).where(
                ComboWarning.gene_a_id == gene.id, ComboWarning.gene_b_id.is_(None)
            )
        )
    )


def test_wobble_genes_are_marked(seeded_session: Session) -> None:
    spider = _issues(seeded_session, "Spider")
    sable = _issues(seeded_session, "Sable")

    assert [(row.kind, row.zygosity_a) for row in spider if row.kind is GenotypeIssue.WOBBLE] == [
        (GenotypeIssue.WOBBLE, IssueZygosity.ANY)
    ]
    assert (GenotypeIssue.WOBBLE, IssueZygosity.SUPER) in {
        (row.kind, row.zygosity_a) for row in sable
    }


def test_desert_carries_a_translated_warning_for_females(seeded_session: Session) -> None:
    (desert,) = _issues(seeded_session, "Desert")

    assert desert.kind is GenotypeIssue.FERTILITY
    assert desert.sex is Sex.FEMALE
    assert "fertility" in desert.text_i18n["en"]
    assert "plodností" in desert.text_i18n["cs"]
    assert len(desert.sources or []) >= 2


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
