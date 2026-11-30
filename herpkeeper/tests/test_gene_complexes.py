"""Allelic complexes and what the hobby reports about genotypes (T44b).

A complex is one locus with many alleles, and every mistake about it costs a
clutch: Spider Woma crossed as two genes promises a Spider Woma that cannot
hatch, and Lesser with Phantom read as two genes is sold as "Lesser Phantom"
instead of a BEL. What is reported about a genotype - Super Spider, Spider with
Champagne, a female Desert - is shown with how firmly it is backed, never used
to take an outcome out of the table.
"""

from __future__ import annotations

import json
from http import HTTPStatus
from pathlib import Path
from typing import Any

import pytest
import yaml
from alembic import command
from sqlalchemy import Connection, func, select, text
from sqlalchemy.orm import Session

from app import catalogue_keys
from app.catalogue_keys import sync_id_for
from app.catalogue_source import DATA_DIR, manifest
from app.db import get_engine, session_scope
from app.enums import Confidence, GenotypeIssue, Inheritance, Sex, Zygosity
from app.forms import AnimalForm, GeneEntry, validate_genes
from app.genetics import Outcome, cross
from app.genotype_issues import by_kind, clutch_issues, issues_for, load_issues, parent_issues
from app.ingress import CSRF_COOKIE
from app.migrate import build_config, upgrade_to_head
from app.models import Animal, AnimalGene, ComboWarning, Gene, GeneComplex, NamedCombo, Species
from app.morphs import CarriedGene, compose_morph_name, load_naming
from app.seeding import load_seed
from tests.conftest import ClientFactory

PRECISION = 0.01
NOW = "2026-01-01 00:00:00"


def _gene(session: Session, name: str) -> Gene:
    gene = session.scalar(select(Gene).where(Gene.name == name))
    assert gene is not None, f"the seed has no gene called {name}"
    return gene


def _carry(session: Session, *entries: tuple[str, Zygosity]) -> list[CarriedGene]:
    return [CarriedGene(gene=_gene(session, name), zygosity=zygosity) for name, zygosity in entries]


def _cross(session: Session, mother: list[CarriedGene], father: list[CarriedGene]) -> list[Outcome]:
    outcomes = cross(mother, father, load_naming(session))
    assert abs(sum(item.percent for item in outcomes) - 100) < PRECISION
    return outcomes


def _by_name(outcomes: list[Outcome]) -> dict[str, float]:
    return {outcome.name: round(outcome.percent, 2) for outcome in outcomes}


# The catalogue


def test_the_shipped_complexes_hold_the_alleles_the_sources_agree_on(
    seeded_session: Session,
) -> None:
    complexes = {
        row.catalog_key: row
        for row in seeded_session.scalars(
            select(GeneComplex).where(GeneComplex.source == "builtin")
        )
    }
    members: dict[str, set[str]] = {}
    for gene in seeded_session.scalars(select(Gene).where(Gene.complex_id.is_not(None))):
        owner = seeded_session.get(GeneComplex, gene.complex_id)
        assert owner is not None
        members.setdefault(str(owner.catalog_key), set()).add(gene.name)

    assert {"Spider", "Champagne", "Woma", "Hidden Gene Woma", "Black Head"} <= members[
        "python_regius.spider"
    ]
    assert {"Lesser", "Mojave", "Phantom", "Mystic", "Russo", "Butter"} <= members[
        "python_regius.bel"
    ]
    assert members["python_regius.eight_ball"] >= {"Cinnamon", "Black Pastel", "Enchi"}
    assert members["python_regius.superstripe"] == {
        "Yellow Belly",
        "Gravel",
        "Asphalt",
        "Spark",
        "Specter",
    }
    assert complexes["python_regius.superstripe"].locus == "EDNRB2"
    assert complexes["python_regius.bel"].pair_name == "BEL"
    assert complexes["python_regius.bel"].pair_includes_super is True
    for key, row in complexes.items():
        assert row.sync_id == sync_id_for("gene_complex", key)
        assert row.sources, key


def test_the_catalogue_ships_the_ball_python_genes_with_their_sources(
    seeded_session: Session,
) -> None:
    genes = list(seeded_session.scalars(select(Gene).where(Gene.source == "builtin")))
    names = {gene.name for gene in genes}

    assert len(genes) >= 200
    assert {"Normal", "Paradox", "Black Axanthic", "Enhancer"}.isdisjoint(names)
    assert all(gene.sources for gene in genes)
    assert all(gene.inheritance in set(Inheritance) for gene in genes)
    enchi = _gene(seeded_session, "Enchi")
    assert enchi.produced_year == 2002
    assert enchi.produced_by == "Sweball"


def test_powerball_is_withdrawn_in_favour_of_super_spotnose(seeded_session: Session) -> None:
    powerball = _gene(seeded_session, "Powerball")

    assert powerball.deprecated is True
    assert powerball.complex_id is None
    named = compose_morph_name(
        _carry(seeded_session, ("Spotnose", Zygosity.SUPER)), load_naming(seeded_session)
    )
    assert named == "Powerball"


def test_spider_and_champagne_are_alleles_of_one_incomplete_dominant_locus(
    seeded_session: Session,
) -> None:
    spider = _gene(seeded_session, "Spider")
    champagne = _gene(seeded_session, "Champagne")
    woma = _gene(seeded_session, "Woma")

    assert spider.inheritance is Inheritance.INCOMPLETE_DOMINANT
    assert spider.complex_id == champagne.complex_id == woma.complex_id is not None


def test_a_gene_naming_a_complex_that_is_not_there_is_refused() -> None:
    data = _catalogue()
    data["genes.yaml"]["python_regius"][0]["complex"] = "no_such_complex"

    found = catalogue_keys.problems(data)

    assert any("gene_complex python_regius.no_such_complex" in problem for problem in found)


def test_a_warning_naming_an_unknown_gene_or_three_genes_is_refused() -> None:
    data = _catalogue()
    warnings = data["combo_warnings.yaml"]["python_regius"]
    warnings[0]["genes"][0]["gene"] = "no_such_gene"
    warnings[1]["genes"] = [{"gene": "spider"}, {"gene": "woma"}, {"gene": "sable"}]

    found = catalogue_keys.problems(data)

    assert any("gene python_regius.no_such_gene" in problem for problem in found)
    assert any("must name one or two genes" in problem for problem in found)


def test_every_warning_is_sourced_and_translated() -> None:
    rows = _catalogue()["combo_warnings.yaml"]["python_regius"]

    assert rows
    for row in rows:
        assert row["text"]["cs"] and row["text"]["en"], row["code"]
        assert row["sources"], row["code"]
        assert GenotypeIssue(row["kind"])
        assert Confidence(row["confidence"])


def _catalogue() -> dict[str, Any]:
    return {
        name: yaml.safe_load((DATA_DIR / name).read_text(encoding="utf-8"))
        for name in manifest().data
    }


# The calculator


def test_spider_woma_by_a_normal_makes_spider_or_woma_and_never_both(
    seeded_session: Session,
) -> None:
    mother = _carry(seeded_session, ("Spider", Zygosity.SINGLE), ("Woma", Zygosity.SINGLE))

    result = _by_name(_cross(seeded_session, mother, []))

    assert result == {"Spider": 50.0, "Woma": 50.0}


def test_lesser_by_phantom_makes_a_bel_by_the_rule_of_the_complex(
    seeded_session: Session,
) -> None:
    mother = _carry(seeded_session, ("Lesser", Zygosity.SINGLE))
    father = _carry(seeded_session, ("Phantom", Zygosity.SINGLE))

    result = _by_name(_cross(seeded_session, mother, father))

    assert result == {"BEL": 25.0, "Lesser": 25.0, "Phantom": 25.0, "Normal": 25.0}


def test_a_named_pair_wins_over_the_name_of_the_complex(seeded_session: Session) -> None:
    mother = _carry(seeded_session, ("Mojave", Zygosity.SINGLE))
    father = _carry(seeded_session, ("Mystic", Zygosity.SINGLE))

    result = _by_name(_cross(seeded_session, mother, father))

    assert result["Mystic Potion"] == 25.0
    assert "BEL" not in result


def test_lesser_by_lesser_marks_the_super_lesser_with_its_eyes(seeded_session: Session) -> None:
    mother = _carry(seeded_session, ("Lesser", Zygosity.SINGLE))
    father = _carry(seeded_session, ("Lesser", Zygosity.SINGLE))
    rules = load_issues(seeded_session)

    outcomes = _cross(seeded_session, mother, father)
    supers = next(item for item in outcomes if item.name == "Super Lesser")
    found = issues_for(supers.carried, rules)

    assert round(supers.percent, 2) == 25.0
    assert [issue.kind for issue in found] == [GenotypeIssue.DEFECT]


def test_spider_by_spider_keeps_every_outcome_and_marks_the_super_as_reported_lethal(
    seeded_session: Session,
) -> None:
    mother = _carry(seeded_session, ("Spider", Zygosity.SINGLE))
    father = _carry(seeded_session, ("Spider", Zygosity.SINGLE))
    rules = load_issues(seeded_session)

    outcomes = _cross(seeded_session, mother, father)
    shares = clutch_issues(
        (outcome.probability, issues_for(outcome.carried, rules)) for outcome in outcomes
    )

    assert _by_name(outcomes) == {"Spider": 50.0, "Super Spider": 25.0, "Normal": 25.0}
    lethal = [share for share in shares if share.issue.kind is GenotypeIssue.LETHAL]
    assert [share.issue.key for share in lethal] == ["python_regius.super_spider"]
    assert round(lethal[0].percent, 2) == 25.0
    wobble = next(share for share in shares if share.issue.key == "python_regius.spider_wobble")
    assert round(wobble.percent, 2) == 75.0


def test_spider_by_champagne_marks_the_pair_of_alleles(seeded_session: Session) -> None:
    mother = _carry(seeded_session, ("Spider", Zygosity.SINGLE))
    father = _carry(seeded_session, ("Champagne", Zygosity.SINGLE))
    rules = load_issues(seeded_session)

    outcomes = _cross(seeded_session, mother, father)
    both = next(item for item in outcomes if len(item.carried) == 2)
    keys = {issue.key for issue in issues_for(both.carried, rules)}

    assert round(both.percent, 2) == 25.0
    assert "python_regius.spider_champagne" in keys
    assert issues_for(both.carried, rules)[0].kind is GenotypeIssue.LETHAL


def test_yellow_belly_by_gravel_makes_a_highway(seeded_session: Session) -> None:
    mother = _carry(seeded_session, ("Yellow Belly", Zygosity.SINGLE))
    father = _carry(seeded_session, ("Gravel", Zygosity.SINGLE))

    result = _by_name(_cross(seeded_session, mother, father))

    assert result == {"Highway": 25.0, "Yellow Belly": 25.0, "Gravel": 25.0, "Normal": 25.0}


def test_black_pastel_by_cinnamon_makes_an_eight_ball_with_its_defects(
    seeded_session: Session,
) -> None:
    mother = _carry(seeded_session, ("Black Pastel", Zygosity.SINGLE))
    father = _carry(seeded_session, ("Cinnamon", Zygosity.SINGLE))
    rules = load_issues(seeded_session)

    outcomes = _cross(seeded_session, mother, father)
    eight_ball = next(item for item in outcomes if item.name == "8 Ball")

    assert round(eight_ball.percent, 2) == 25.0
    assert [issue.kind for issue in issues_for(eight_ball.carried, rules)] == [GenotypeIssue.DEFECT]


def test_two_recessive_alleles_make_a_visual_compound(seeded_session: Session) -> None:
    mother = _carry(seeded_session, ("Albino", Zygosity.HET))
    father = _carry(seeded_session, ("Candy", Zygosity.HET))

    result = _by_name(_cross(seeded_session, mother, father))

    assert result == {"Candino": 25.0, "33% poss het Albino 33% poss het Candy": 75.0}


def test_a_recorded_compound_het_reads_as_its_visual(seeded_session: Session) -> None:
    carried = _carry(seeded_session, ("Albino", Zygosity.HET), ("Candy", Zygosity.HET))

    assert compose_morph_name(carried, load_naming(seeded_session)) == "Candino"


def test_lesser_pied_is_marked_but_lesser_het_pied_is_not(seeded_session: Session) -> None:
    mother = _carry(seeded_session, ("Lesser", Zygosity.SINGLE), ("Piebald", Zygosity.HET))
    father = _carry(seeded_session, ("Piebald", Zygosity.HET))
    rules = load_issues(seeded_session)

    outcomes = {outcome.name: outcome for outcome in _cross(seeded_session, mother, father)}
    pied = issues_for(outcomes["Lesser Piebald"].carried, rules)
    het = issues_for(outcomes["Lesser 66% poss het Piebald"].carried, rules)

    assert [issue.key for issue in pied] == ["python_regius.lesser_piebald_eyes"]
    assert pied[0].confidence is Confidence.MEDIUM
    assert het == []


def test_a_female_desert_is_reported_on_the_pair_and_a_male_is_not(
    seeded_session: Session,
) -> None:
    desert = _carry(seeded_session, ("Desert", Zygosity.SINGLE))
    rules = load_issues(seeded_session)

    female = parent_issues(desert, [], rules)
    male = parent_issues([], desert, rules)

    assert [(sex, issue.kind) for sex, issue in female] == [(Sex.FEMALE, GenotypeIssue.FERTILITY)]
    assert male == []
    assert issues_for(desert, rules, Sex.MALE) == []
    unknown = issues_for(desert, rules)
    assert [issue.sex for issue in unknown] == [Sex.FEMALE]


def test_a_possible_het_is_not_a_copy(seeded_session: Session) -> None:
    carried = [
        CarriedGene(
            gene=_gene(seeded_session, "Piebald"), zygosity=Zygosity.POSSIBLE_HET, probability=66
        ),
        *_carry(seeded_session, ("Lesser", Zygosity.SINGLE)),
    ]

    assert issues_for(carried, load_issues(seeded_session)) == []


# The record of an animal


def _form(session: Session, *entries: tuple[str, Zygosity]) -> AnimalForm:
    species = session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    form = AnimalForm(species_id=species.id)
    form.genes = [
        GeneEntry(gene_id=_gene(session, name).id, zygosity=zygosity) for name, zygosity in entries
    ]
    return form


def test_three_alleles_of_one_complex_are_refused(seeded_session: Session) -> None:
    form = _form(
        seeded_session,
        ("Lesser", Zygosity.SINGLE),
        ("Mojave", Zygosity.SINGLE),
        ("Phantom", Zygosity.SINGLE),
    )
    genes = {gene.id: gene for gene in seeded_session.scalars(select(Gene))}

    validate_genes(form, genes, {})

    assert "gene_id.2" in form.errors


def test_a_visual_and_a_het_of_one_recessive_complex_are_refused(seeded_session: Session) -> None:
    form = _form(seeded_session, ("Albino", Zygosity.VISUAL), ("Candy", Zygosity.HET))
    genes = {gene.id: gene for gene in seeded_session.scalars(select(Gene))}

    validate_genes(form, genes, {})

    assert "gene_id.1" in form.errors


def test_the_gene_picker_leaves_out_withdrawn_genes(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            species = session.scalar(select(Species).where(Species.code == "python_regius"))
            assert species is not None
            species_id = species.id
        page = client.get(f"/animals/new?species_id={species_id}")

    assert page.status_code == HTTPStatus.OK
    assert "Spotnose (Spider)" in page.text
    assert "Powerball" not in page.text


def _recorded(session: Session, uid: str, sex: Sex, genes: list[tuple[str, Zygosity]]) -> int:
    species = session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    animal = Animal(uid=uid, species_id=species.id, sex=sex)
    session.add(animal)
    session.flush()
    for name, zygosity in genes:
        session.add(
            AnimalGene(animal_id=animal.id, gene_id=_gene(session, name).id, zygosity=zygosity)
        )
    session.flush()
    return animal.id


def test_the_calculator_marks_a_reported_lethal_outcome_and_keeps_it(
    build_client: ClientFactory,
) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            sire = _recorded(session, "PR-9101", Sex.MALE, [("Spider", Zygosity.SINGLE)])
            dam = _recorded(session, "PR-9102", Sex.FEMALE, [("Spider", Zygosity.SINGLE)])

        page = client.get(f"/genetics?sire_id={sire}&dam_id={dam}")

    assert page.status_code == HTTPStatus.OK
    assert "Super Spider" in page.text
    assert "Reported lethal" in page.text
    assert "25.00 % of the clutch" in page.text
    assert "Nothing is taken out of the table" in page.text


def test_the_calculator_says_a_desert_female_is_reported_infertile(
    build_client: ClientFactory,
) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "cs"}) as client:
        with session_scope() as session:
            sire = _recorded(session, "PR-9103", Sex.MALE, [])
            dam = _recorded(session, "PR-9104", Sex.FEMALE, [("Desert", Zygosity.SINGLE)])

        page = client.get(f"/genetics?sire_id={sire}&dam_id={dam}")

    assert "Samice Desert mají podle hlášení potíže s plodností" in page.text
    assert "Samice:" in page.text


def test_the_animal_page_shows_what_is_reported_for_its_genotype(
    build_client: ClientFactory,
) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            animal = _recorded(session, "PR-9105", Sex.MALE, [("Spider", Zygosity.SINGLE)])

        page = client.get(f"/animals/{animal}")

    assert "Reported for this genotype" in page.text
    assert "wobble syndrome" in page.text
    assert '<td class="muted">Spider</td>' in page.text


def test_a_pairing_with_a_desert_female_opens_on_the_doubt(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            male = _recorded(session, "PR-9106", Sex.MALE, [])
            female = _recorded(session, "PR-9107", Sex.FEMALE, [("Desert", Zygosity.SINGLE)])
        page = client.get("/breeding")
        token = client.cookies[CSRF_COOKIE]
        answer = client.post(
            "/breeding/pairings",
            data={"male_id": str(male), "female_id": str(female), "csrf_token": token},
            follow_redirects=False,
        )
        detail = client.get(answer.headers["location"])

    assert page.status_code == HTTPStatus.OK
    assert "/breeding/pairings/" in answer.headers["location"]
    assert "Desert females are reported to have fertility problems" in detail.text


# The migration


def _gene_row(
    connection: Connection,
    row_id: int,
    name: str,
    complex_text: str | None,
    **extra: str | int | None,
) -> None:
    values = {
        "id": row_id,
        "name": name,
        "complex": complex_text,
        "wobble": 0,
        "super_wobble": 0,
        "warning": None,
        "source": "builtin",
        "key": None,
        "now": NOW,
        "sync": f"g-{row_id}",
        **extra,
    }
    connection.execute(
        text(
            "INSERT INTO gene (id, species_id, name, inheritance, complex, wobble, super_wobble,"
            " warning_i18n, source, customised, catalog_key, sync_id, created_at, updated_at)"
            " VALUES (:id, 1, :name, 'incdom', :complex, :wobble, :super_wobble, :warning,"
            " :source, 0, :key, :sync, :now, :now)"
        ),
        values,
    )


def _before_the_complexes(engine: Any) -> None:  # noqa: ANN401
    """Bring an empty file to 0018 and write what an install of then would hold."""
    command.upgrade(build_config(engine), "0018")
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO species (id, code, name_i18n, latin, uid_prefix,"
                " feed_interval_juvenile_days, feed_interval_adult_days, created_at, updated_at,"
                " source, customised, catalog_key, sync_id)"
                " VALUES (1, 'python_regius', :name, 'Python regius', 'PR', 7, 14, :now, :now,"
                " 'builtin', 0, 'python_regius', 's-1')"
            ),
            {"name": json.dumps({"en": "Ball python"}), "now": NOW},
        )
        _gene_row(connection, 1, "Lesser", "bel", key="python_regius.lesser")
        _gene_row(connection, 2, "Woma", "woma", key="python_regius.woma")
        _gene_row(connection, 3, "Cinnamon", "8ball", key="python_regius.cinnamon")
        _gene_row(connection, 4, "Powerball", "woma", key="python_regius.powerball")
        _gene_row(connection, 5, "Spotnose", "spider", key="python_regius.spotnose")
        _gene_row(
            connection,
            6,
            "Shaky",
            "bel",
            source="own",
            wobble=1,
            super_wobble=1,
            warning=json.dumps({"en": "Mine.", "cs": "Můj."}),
        )
        connection.execute(
            text(
                "INSERT INTO animal (id, uid, species_id, sex, hatch_precision, origin, status,"
                " version, created_at, updated_at, sync_id) VALUES"
                " (1, 'PR-0001', 1, 'F', 'unknown', 'own', 'breeding', 1, :now, :now, 'a-1'),"
                " (2, 'PR-0002', 1, 'M', 'unknown', 'own', 'breeding', 1, :now, :now, 'a-2')"
            ),
            {"now": NOW},
        )
        connection.execute(
            text(
                "INSERT INTO animal_gene (animal_id, gene_id, zygosity, line_verified, created_at,"
                " updated_at, sync_id) VALUES (1, 4, 'single', 0, :now, :now, 'ag-1'),"
                " (2, 4, 'single', 0, :now, :now, 'ag-2'), (2, 5, 'single', 0, :now, :now, 'ag-3')"
            ),
            {"now": NOW},
        )


def test_an_install_from_before_the_complexes_gets_them_by_migration(
    isolated_database: Path,
) -> None:
    engine = get_engine()
    _before_the_complexes(engine)

    upgrade_to_head()

    with engine.connect() as connection:
        complexes = connection.execute(
            text("SELECT id, name, catalog_key, source, sync_id FROM gene_complex ORDER BY id")
        ).all()
        genes = dict(connection.execute(text("SELECT id, complex_id FROM gene")).all())
        columns = {row[1] for row in connection.execute(text("PRAGMA table_info(gene)"))}
        own = connection.execute(
            text("SELECT kind, zygosity_a, text_i18n, source FROM combo_warning ORDER BY id")
        ).all()
        carried = connection.execute(
            text("SELECT animal_id, gene_id, zygosity FROM animal_gene ORDER BY animal_id")
        ).all()
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1

    keys = {row.catalog_key: row for row in complexes}
    assert set(keys) == {"python_regius.bel", "python_regius.spider", "python_regius.eight_ball"}
    for key, row in keys.items():
        assert row.source == "builtin"
        assert row.sync_id == sync_id_for("gene_complex", key)
    bel, spider = keys["python_regius.bel"].id, keys["python_regius.spider"].id
    assert genes[1] == genes[6] == bel
    assert genes[2] == genes[4] == genes[5] == spider
    assert {"complex", "wobble", "super_wobble", "warning_i18n"}.isdisjoint(columns)
    assert {"complex_id", "produced_by", "produced_year", "sources", "deprecated"} <= columns
    assert [(kind, zygosity, source) for kind, zygosity, _, source in own] == [
        ("wobble", "any", "own"),
        ("wobble", "super", "own"),
        ("note", "any", "own"),
    ]
    assert json.loads(own[2][2]) == {"en": "Mine.", "cs": "Můj."}
    assert carried == [(1, 5, "super"), (2, 5, "super")]


def test_the_complexes_go_back_and_come_again(isolated_database: Path) -> None:
    engine = get_engine()
    _before_the_complexes(engine)
    upgrade_to_head()

    command.downgrade(build_config(engine), "0018")

    with engine.connect() as connection:
        genes = connection.execute(
            text("SELECT id, complex, wobble, super_wobble, warning_i18n FROM gene ORDER BY id")
        ).all()
        tables = {
            row[0]
            for row in connection.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))
        }
        combo_columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(named_combo)"))
        }
        animals = connection.execute(text("SELECT COUNT(*) FROM animal")).scalar()
    assert {"gene_complex", "combo_warning"}.isdisjoint(tables)
    assert "sources" not in combo_columns
    by_id = {row.id: row for row in genes}
    assert by_id[1].complex == "bel"
    assert by_id[2].complex == "spider"
    assert by_id[3].complex == "eight_ball"
    assert (by_id[6].wobble, by_id[6].super_wobble) == (1, 1)
    assert json.loads(by_id[6].warning_i18n) == {"en": "Mine.", "cs": "Můj."}
    assert animals == 2

    upgrade_to_head()
    with engine.connect() as connection:
        again = connection.execute(text("SELECT COUNT(*) FROM gene_complex")).scalar()
    assert again == 3


def test_a_whole_catalogue_survives_going_back_and_forward(seeded_database: Path) -> None:
    """Down to 0018 and up again, the seed finds every shipped row where it was."""
    engine = get_engine()
    command.downgrade(build_config(engine), "0018")
    upgrade_to_head()

    with session_scope() as session:
        report = load_seed(session)
        complexes = session.scalar(select(func.count()).select_from(GeneComplex))
        warnings = session.scalar(select(func.count()).select_from(ComboWarning))
        combos = session.scalar(select(func.count()).select_from(NamedCombo))

    assert report.complexes_added == 0
    assert report.genes_added == 0
    assert complexes == sum(len(rows) for rows in _catalogue()["gene_complexes.yaml"].values())
    assert warnings == sum(len(rows) for rows in _catalogue()["combo_warnings.yaml"].values())
    assert combos == sum(len(rows) for rows in _catalogue()["named_combos.yaml"].values())


@pytest.mark.parametrize("name", ["gene_complexes.yaml", "combo_warnings.yaml"])
def test_the_new_files_are_in_the_manifest(name: str) -> None:
    assert name in manifest().data
    assert (DATA_DIR / name).is_file()


def test_an_outcome_is_marked_once_per_kind(seeded_session: Session) -> None:
    """Spider with Champagne is reported for two wobbles; the row says wobble once."""
    carried = _carry(seeded_session, ("Spider", Zygosity.SINGLE), ("Champagne", Zygosity.SINGLE))

    marks = by_kind(issues_for(carried, load_issues(seeded_session)))

    assert [kind for kind, _ in marks] == [GenotypeIssue.LETHAL, GenotypeIssue.WOBBLE]
    assert "Champagne" in marks[1][1]
    assert "Spider" in marks[1][1]
