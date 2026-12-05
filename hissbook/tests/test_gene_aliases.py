"""Aliases of genes, the card of a gene and the picker's suggestions (T44c)."""

from __future__ import annotations

import json
import shutil
import zipfile
from datetime import UTC, datetime
from http import HTTPStatus
from pathlib import Path
from typing import Any

import pytest
import yaml
from alembic import command
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import catalogue_bundle, catalogue_keys, gene_cards
from app.catalogue_keys import alias_code, fold, sync_id_for
from app.catalogue_source import DATA_DIR, manifest
from app.db import get_engine, session_scope
from app.enums import RecordSource, Sex, Zygosity
from app.migrate import build_config, upgrade_to_head
from app.models import Animal, AnimalGene, Gene, GeneAlias, GeneLine, Species
from app.seeding import SEED_DIR, load_seed
from tests.conftest import ClientFactory


def _catalogue() -> dict[str, Any]:
    return {
        name: yaml.safe_load((DATA_DIR / name).read_text(encoding="utf-8"))
        for name in manifest().data
    }


def _genes(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["code"]: row for row in data["genes.yaml"]["python_regius"]}


def _species(session: Session) -> Species:
    found = session.scalar(select(Species).where(Species.code == "python_regius"))
    assert found is not None
    return found


def _gene(session: Session, code: str) -> Gene:
    found = session.scalar(select(Gene).where(Gene.catalog_key == f"python_regius.{code}"))
    assert found is not None, code
    return found


# Folding and keys


@pytest.mark.parametrize(
    ("written", "folded"),
    [
        ("Black Axanthic", "black axanthic"),
        ("black-axanthic", "black axanthic"),
        ("  BLACK   Axanthic ", "black axanthic"),
        ("Oh F@#% Yeah", "oh f yeah"),
        ("Tyrosinase-positive (T+) Albino", "tyrosinase positive t albino"),
        ("Pastel Žlutý", "pastel zluty"),
        ("—", ""),
    ],
)
def test_a_name_folds_without_case_accents_or_punctuation(written: str, folded: str) -> None:
    assert fold(written) == folded


def test_an_alias_is_keyed_by_its_gene_and_its_folded_name() -> None:
    found = catalogue_keys.read(_catalogue())

    assert "python_regius.axanthic_tsk.black_axanthic" in found.keys("gene_alias")
    assert "python_regius.desert_ghost.bell_line_dg" in found.keys("gene_alias")
    assert "python_regius.ofy.oh_f_yeah" in found.keys("gene_alias")
    assert alias_code("Axanthic (NERD)") == "axanthic_nerd"


def test_the_shipped_aliases_have_no_problems_and_nerd_alone_is_not_one() -> None:
    data = _catalogue()
    found = catalogue_keys.read(data)

    assert found.problems == []
    names = {fold(record.body["name"]) for record in found.records["gene_alias"].values()}
    assert "nerd" not in names
    assert {"axanthic nerd", "nerd axanthic", "black axanthic"} <= names


def test_an_alias_that_could_mean_two_genes_is_refused() -> None:
    data = _catalogue()
    genes = _genes(data)
    genes["axanthic_vpi"]["aliases"].append("black-axanthic")
    genes["spider"]["aliases"] = ["Pastel", "Spider", {"name": "Bee", "line": "no_such_line"}]

    found = catalogue_keys.problems(data)

    assert any("names two genes" in problem and "axanthic_tsk" in problem for problem in found)
    assert any("'Pastel' is the name of the gene pastel" in problem for problem in found)
    assert any("'Spider' repeats the gene's own name" in problem for problem in found)
    assert any("gene_line python_regius.spider.no_such_line" in problem for problem in found)


def test_an_alias_of_no_name_or_an_aliases_field_that_is_no_list_is_refused() -> None:
    data = _catalogue()
    genes = _genes(data)
    genes["pastel"]["aliases"] = ["—", {"line": "x"}]
    genes["spider"]["aliases"] = "Bee"

    found = catalogue_keys.problems(data)

    assert sum("an alias needs a name" in problem for problem in found) == 2
    assert any("aliases is not a list" in problem for problem in found)


def test_a_withdrawn_alias_gives_its_name_up_to_another_gene() -> None:
    data = _catalogue()
    genes = _genes(data)
    genes["axanthic_tsk"]["aliases"] = [{"name": "Black Axanthic", "deprecated": True}]
    genes["axanthic_mj"]["aliases"] = ["Black Axanthic"]

    assert catalogue_keys.problems(data) == []


def test_every_alias_in_the_bundle_carries_its_key(tmp_path: Path) -> None:
    target = catalogue_bundle.build(tmp_path)
    with zipfile.ZipFile(target) as archive:
        document = json.loads(archive.read(catalogue_bundle.JSON_NAME))
    genes = {row["code"]: row for row in document["data"]["genes"]["python_regius"]}

    assert genes["210_hypo"]["aliases"] == [
        {"name": "Hollywood", "key": "python_regius.210_hypo.hollywood"}
    ]
    assert genes["desert_ghost"]["aliases"][0]["line"] == "bell"
    assert genes["desert_ghost"]["aliases"][0]["key"] == "python_regius.desert_ghost.bell_line_dg"


# The seed


def test_the_seed_brings_every_alias_with_its_key_and_identity(seeded_session: Session) -> None:
    shipped = catalogue_keys.read(_catalogue()).keys("gene_alias")
    rows = list(seeded_session.scalars(select(GeneAlias)))

    assert {row.catalog_key for row in rows} == shipped
    for row in rows:
        assert row.source is RecordSource.BUILTIN
        assert row.sync_id == sync_id_for("gene_alias", str(row.catalog_key))
        assert row.folded == fold(row.name)
    bell = next(row for row in rows if row.name == "Bell Line DG")
    line = seeded_session.get(GeneLine, bell.line_id)
    assert line is not None
    assert line.name == "Bell"


def test_a_second_seed_changes_no_alias(seeded_session: Session) -> None:
    report = load_seed(seeded_session)

    assert report.aliases_added == 0
    assert report.aliases_updated == 0


def test_desert_ghost_carries_its_dispute_with_sources(seeded_session: Session) -> None:
    gene = _gene(seeded_session, "desert_ghost")

    assert gene.dispute_i18n is not None
    assert "DGa" in gene.dispute_i18n["en"]
    assert "sporná" in gene.dispute_i18n["cs"]
    assert gene.dispute_sources is not None
    assert len(gene.dispute_sources) >= 2
    assert _gene(seeded_session, "pastel").dispute_i18n is None


def test_two_live_aliases_of_one_name_are_refused_by_the_database(
    seeded_session: Session,
) -> None:
    species = _species(seeded_session)
    gene = _gene(seeded_session, "pastel")
    seeded_session.add(
        GeneAlias(
            species_id=species.id, gene_id=gene.id, name="BLACK axanthic", folded="black axanthic"
        )
    )

    with pytest.raises(IntegrityError):
        seeded_session.flush()


def test_a_withdrawn_alias_does_not_hold_its_name(seeded_session: Session) -> None:
    species = _species(seeded_session)
    gene = _gene(seeded_session, "pastel")
    seeded_session.add(
        GeneAlias(
            species_id=species.id,
            gene_id=gene.id,
            name="Black Axanthic",
            folded="black axanthic",
            deprecated=True,
        )
    )

    seeded_session.flush()


def test_a_keepers_own_alias_holds_its_name_against_a_new_edition(
    seeded_session: Session, tmp_path: Path
) -> None:
    species = _species(seeded_session)
    seeded_session.add(
        GeneAlias(
            species_id=species.id,
            gene_id=_gene(seeded_session, "pastel").id,
            name="Morning Glory Keeper",
            folded="morning glory keeper",
        )
    )
    seeded_session.flush()
    directory = tmp_path / "catalogue"
    shutil.copytree(SEED_DIR, directory)
    path = directory / "genes.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    for row in data["python_regius"]:
        if row["code"] == "spider":
            row["aliases"] = ["Morning Glory Keeper"]
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")

    report = load_seed(seeded_session, directory)

    assert report.aliases_added == 0
    holder = seeded_session.scalar(
        select(GeneAlias).where(GeneAlias.folded == "morning glory keeper")
    )
    assert holder is not None
    assert holder.source is RecordSource.OWN


# Finding a gene


def test_an_alias_finds_its_gene(seeded_session: Session) -> None:
    species = _species(seeded_session)

    found = gene_cards.resolve(seeded_session, species.id, "black-AXANTHIC")
    by_line = gene_cards.resolve(seeded_session, species.id, "bell line dg")
    by_name = gene_cards.resolve(seeded_session, species.id, "Desert Ghost")
    by_abbrev = gene_cards.resolve(seeded_session, species.id, "DG")

    assert found is not None
    assert found.gene.catalog_key == "python_regius.axanthic_tsk"
    assert by_line is not None
    assert by_line.gene.catalog_key == "python_regius.desert_ghost"
    assert by_line.line is not None
    assert by_line.line.name == "Bell"
    assert by_name is not None
    assert by_name.line is None
    assert by_abbrev is not None
    assert by_abbrev.gene.id == by_name.gene.id
    assert gene_cards.resolve(seeded_session, species.id, "NERD") is None
    assert gene_cards.resolve(seeded_session, species.id, "   ") is None


def test_the_suggestions_rank_names_before_lines_and_aliases(seeded_session: Session) -> None:
    species = _species(seeded_session)

    nerd = gene_cards.suggest(seeded_session, species.id, "nerd")
    bell = gene_cards.suggest(seeded_session, species.id, "bell")
    axanthic = gene_cards.suggest(seeded_session, species.id, "axanthic")

    assert [(item.gene_name, item.line_name, item.alias) for item in nerd] == [
        ("Desert Ghost", "NERD", None),
        ("Axanthic (VPI)", None, "NERD Axanthic"),
    ]
    assert (bell[0].gene_name, bell[0].line_name) == ("Desert Ghost", "Bell")
    names = [item.gene_name for item in axanthic]
    assert names[:5] == [
        "Axanthic (GCR)",
        "Axanthic (Jolliff)",
        "Axanthic (MJ)",
        "Axanthic (TSK)",
        "Axanthic (VPI)",
    ]
    assert len(names) == len(set(names))


def test_a_withdrawn_gene_is_never_suggested(seeded_session: Session) -> None:
    species = _species(seeded_session)

    found = gene_cards.suggest(seeded_session, species.id, "powerball")

    assert found == []
    assert gene_cards.suggest(seeded_session, species.id, "") == []
    assert len(gene_cards.suggest(seeded_session, species.id, "a")) == gene_cards.SUGGESTIONS


def test_the_suggestions_come_as_a_fragment_of_the_form(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            species_id = _species(session).id
            tsk = _gene(session, "axanthic_tsk").id
        page = client.get(f"/catalogue/{species_id}/genes/suggest", params={"q": "black axan"})
        empty = client.get(f"/catalogue/{species_id}/genes/suggest", params={"q": "zzzz"})
        missing = client.get("/catalogue/99999/genes/suggest", params={"q": "a"})
        too_long = client.get(f"/catalogue/{species_id}/genes/suggest", params={"q": "a" * 65})

    assert page.status_code == HTTPStatus.OK
    assert f'data-gene="{tsk}"' in page.text
    assert "sold as Black Axanthic" in page.text
    assert "<html" not in page.text
    assert "No gene answers to that" in empty.text
    assert missing.status_code == HTTPStatus.NOT_FOUND
    assert too_long.status_code == HTTPStatus.BAD_REQUEST


def test_the_animal_form_offers_the_search(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            species_id = _species(session).id
        page = client.get(f"/animals/new?species_id={species_id}")

    assert page.status_code == HTTPStatus.OK
    assert f'data-suggest-url="/catalogue/{species_id}/genes/suggest"' in page.text
    assert "data-gene-search" in page.text


# The list and the card


def test_the_list_finds_a_gene_by_an_alias_and_shows_the_withdrawn_by_name(
    build_client: ClientFactory,
) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            species_id = _species(session).id
        overview = client.get("/catalogue/genes")
        found = client.get(f"/catalogue/{species_id}/genes", params={"q": "Black Axanthic"})
        withdrawn = client.get(f"/catalogue/{species_id}/genes", params={"q": "powerball"})
        everything = client.get(f"/catalogue/{species_id}/genes")

    assert overview.status_code == HTTPStatus.OK
    assert f"/catalogue/{species_id}/genes" in overview.text
    assert "Axanthic (TSK)" in found.text
    assert "1 gene found" in found.text
    assert "Powerball" in withdrawn.text
    assert "Withdrawn" in withdrawn.text
    assert "One source" in everything.text


def test_the_card_of_desert_ghost_says_its_genetics_is_disputed(
    build_client: ClientFactory,
) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            gene_id = _gene(session, "desert_ghost").id
        page = client.get(f"/catalogue/genes/{gene_id}")

    assert page.status_code == HTTPStatus.OK
    text_ = page.text
    assert "Disputed genetics" in text_
    assert "DGa" in text_
    assert "Bell Line DG" in text_
    assert "the Bell line" in text_
    for line in ("Bell", "Enhancer", "NERD"):
        assert line in text_
    assert "Reptile Industries" in text_
    assert "2003" in text_
    assert "https://www.morphmarket.com/morphpedia/ball-pythons/desert-ghost/" in text_
    assert "https://www.worldofballpythons.com/morphs/desert-ghost/" in text_
    assert "One source" not in text_


def test_the_card_of_spider_shows_its_complex_pairs_and_issues(
    build_client: ClientFactory,
) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            gene_id = _gene(session, "spider").id
        page = client.get(f"/catalogue/genes/{gene_id}")

    assert page.status_code == HTTPStatus.OK
    assert "Spider complex" in page.text
    assert "Champagne" in page.text
    assert "Super Spider" in page.text
    assert "Reported lethal" in page.text
    assert "Spider \N{MULTIPLICATION SIGN} Champagne" in page.text


def test_the_card_of_an_axanthic_names_the_other_axanthics(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            gene_id = _gene(session, "axanthic_tsk").id
        page = client.get(f"/catalogue/genes/{gene_id}")

    assert "Black Axanthic" in page.text
    assert "One source" in page.text
    assert "Sold under the same name" in page.text
    assert "Axanthic (VPI)" in page.text
    assert "https://www.morphmarket.com/morphpedia/ball-pythons/black-axanthic/" in page.text


def test_the_card_lists_the_keepers_animals_with_the_gene(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            species = _species(session)
            gene = _gene(session, "desert_ghost")
            line = session.scalar(select(GeneLine).where(GeneLine.gene_id == gene.id))
            assert line is not None
            kept = Animal(uid="PR-0501", name="Ghost", species_id=species.id, sex=Sex.MALE)
            gone = Animal(uid="PR-0502", species_id=species.id, sex=Sex.FEMALE)
            session.add_all([kept, gone])
            session.flush()
            session.add_all(
                [
                    AnimalGene(
                        animal_id=kept.id,
                        gene_id=gene.id,
                        zygosity=Zygosity.VISUAL,
                        line_id=line.id,
                        line_verified=True,
                    ),
                    AnimalGene(animal_id=gone.id, gene_id=gene.id, zygosity=Zygosity.HET),
                ]
            )
            gone.deleted_at = datetime.now(UTC)
            gene_id = gene.id
        page = client.get(f"/catalogue/genes/{gene_id}")

    assert "PR-0501" in page.text
    assert "Ghost" in page.text
    assert "PR-0502" not in page.text


def test_the_card_of_a_withdrawn_gene_says_so_and_an_unknown_one_is_not_found(
    build_client: ClientFactory,
) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            gene_id = _gene(session, "powerball").id
        page = client.get(f"/catalogue/genes/{gene_id}")
        missing = client.get("/catalogue/genes/999999")

    assert "This gene is withdrawn from the catalogue" in page.text
    assert missing.status_code == HTTPStatus.NOT_FOUND


def test_the_card_reads_in_czech(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "cs"}) as client:
        with session_scope() as session:
            gene_id = _gene(session, "desert_ghost").id
        page = client.get(f"/catalogue/genes/{gene_id}")

    assert "Sporná genetika" in page.text
    assert "Recesivní" in page.text
    assert "Genetika Desert Ghostu je sporná" in page.text


def test_an_animals_gene_links_to_its_card(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            species = _species(session)
            gene = _gene(session, "pastel")
            animal = Animal(uid="PR-0601", species_id=species.id, sex=Sex.MALE)
            session.add(animal)
            session.flush()
            session.add(AnimalGene(animal_id=animal.id, gene_id=gene.id, zygosity=Zygosity.SINGLE))
            animal_id, gene_id = animal.id, gene.id
        page = client.get(f"/animals/{animal_id}")

    assert f'href="/catalogue/genes/{gene_id}"' in page.text


# The migration


def test_an_empty_file_gets_the_aliases_table_and_its_partial_index(
    isolated_database: Path,
) -> None:
    upgrade_to_head()

    with get_engine().connect() as connection:
        index = connection.exec_driver_sql(
            "SELECT sql FROM sqlite_master WHERE name = 'uq_gene_alias_folded'"
        ).scalar()
        columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(gene)")}

    assert index is not None
    assert "WHERE deprecated = 0" in index
    assert {"dispute_i18n", "dispute_sources"} <= columns


def test_the_aliases_go_back_to_0019_and_come_again(seeded_database: Path) -> None:
    engine = get_engine()
    with session_scope() as session:
        species = _species(session)
        animal = Animal(uid="PR-0701", species_id=species.id, sex=Sex.FEMALE)
        session.add(animal)
        session.flush()
        session.add(
            AnimalGene(
                animal_id=animal.id,
                gene_id=_gene(session, "axanthic_tsk").id,
                zygosity=Zygosity.HET,
            )
        )
        before = {row.catalog_key: row.sync_id for row in session.scalars(select(GeneAlias))}

    command.downgrade(build_config(engine), "0019")

    with engine.connect() as connection:
        tables = {
            row[0]
            for row in connection.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))
        }
        columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(gene)")}
        carried = connection.exec_driver_sql("SELECT COUNT(*) FROM animal_gene").scalar()
    assert "gene_alias" not in tables
    assert {"dispute_i18n", "dispute_sources"}.isdisjoint(columns)
    assert carried == 1

    upgrade_to_head()
    with session_scope() as session:
        report = load_seed(session)
        after = {row.catalog_key: row.sync_id for row in session.scalars(select(GeneAlias))}
        dispute = _gene(session, "desert_ghost").dispute_i18n

    assert report.aliases_added == len(before)
    assert after == before
    assert dispute is not None
