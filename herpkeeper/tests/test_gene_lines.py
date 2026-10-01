"""The lines of a gene: what is shipped, what a pairing makes of them, and what is said.

A keeper buying a Desert Ghost male is buying a name several breeding projects
share. If his line is not the female's, the clutch is double hets that look like
normals, and nothing on the price list says so. These tests are about that
question being asked, answered when the data can answer it, and never turned
into a refusal.
"""

from __future__ import annotations

import json
import shutil
from http import HTTPStatus
from pathlib import Path
from typing import Any

import httpx2
import pytest
from alembic import command
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import lines
from app.db import get_engine, session_scope
from app.enums import Confidence, RecordSource, Sex, Zygosity
from app.genetics import cross
from app.i18n import gettext, set_language
from app.ingress import CSRF_COOKIE
from app.lines import (
    NO_RULES,
    WarningKind,
    load_rules,
    pairing_warnings,
    split_genes,
)
from app.migrate import build_config, upgrade_to_head
from app.models import Animal, AnimalGene, Gene, GeneLine, GeneLineCompatible, NamedCombo, Species
from app.morphs import CarriedGene, combo_lookup
from app.seeding import SEED_DIR, SeedError, load_seed
from tests.conftest import ClientFactory

PRECISION = 0.01
AXANTHICS = {
    "Axanthic (VPI)",
    "Axanthic (TSK)",
    "Axanthic (MJ)",
    "Axanthic (Jolliff)",
    "Axanthic (GCR)",
}


def _gene(session: Session, name: str) -> Gene:
    gene = session.scalar(select(Gene).where(Gene.name == name))
    assert gene is not None, f"the seed has no gene called {name}"
    return gene


def _line(session: Session, gene: str, name: str) -> GeneLine:
    line = session.scalar(
        select(GeneLine).where(GeneLine.gene_id == _gene(session, gene).id, GeneLine.name == name)
    )
    assert line is not None, f"{gene} has no line called {name}"
    return line


def _carry(
    session: Session,
    gene: str,
    zygosity: Zygosity = Zygosity.VISUAL,
    line: str | None = None,
    verified: bool = False,
) -> CarriedGene:
    return CarriedGene(
        gene=_gene(session, gene),
        zygosity=zygosity,
        line=_line(session, gene, line) if line else None,
        line_verified=verified,
    )


def _other_line(session: Session, gene: str, name: str = "Elsewhere") -> GeneLine:
    """A line of a gene that is on file as compatible with nothing."""
    line = GeneLine(gene_id=_gene(session, gene).id, name=name)
    session.add(line)
    session.flush()
    return line


def _by_name(result: list[Any]) -> dict[str, float]:
    return {outcome.name: outcome.percent for outcome in result}


def _kinds(found: list[Any]) -> list[WarningKind]:
    return [item.kind for item in found]


# What is shipped


def test_desert_ghost_ships_three_lines(seeded_session: Session) -> None:
    names = set(
        seeded_session.scalars(
            select(GeneLine.name).where(
                GeneLine.gene_id == _gene(seeded_session, "Desert Ghost").id
            )
        )
    )

    assert names == {"Bell", "Enhancer", "NERD"}


def test_every_shipped_pair_of_lines_says_how_firm_it_is_and_where_it_was_read(
    seeded_session: Session,
) -> None:
    pairs = list(seeded_session.scalars(select(GeneLineCompatible)))
    by_names = {
        frozenset(
            {
                seeded_session.get(GeneLine, pair.line_a_id).name,  # type: ignore[union-attr]
                seeded_session.get(GeneLine, pair.line_b_id).name,  # type: ignore[union-attr]
            }
        ): pair
        for pair in pairs
    }

    assert len(pairs) == 3
    assert by_names[frozenset({"Bell", "Enhancer"})].confidence is Confidence.MEDIUM
    assert by_names[frozenset({"Bell", "NERD"})].confidence is Confidence.LOW
    assert by_names[frozenset({"Enhancer", "NERD"})].confidence is Confidence.LOW
    for pair in pairs:
        assert pair.line_a_id < pair.line_b_id
        assert pair.sources
        assert all(source["url"].startswith("https://") for source in pair.sources)
        assert pair.source is RecordSource.BUILTIN


def test_every_axanthic_is_a_gene_of_its_own_under_one_name(seeded_session: Session) -> None:
    genes = list(seeded_session.scalars(select(Gene).where(Gene.line_group == "axanthic")))

    assert {gene.name for gene in genes} == AXANTHICS
    for gene in genes:
        assert gene.complex_id is None
        assert gene.inheritance.value == "recessive"
    # Black Axanthic is the TSK gene (Morphpedia, RGI 2024), not one more.
    assert seeded_session.scalar(select(Gene).where(Gene.name.like("%Black Axanthic%"))) is None


def test_the_axanthics_have_no_lines_because_each_is_one(seeded_session: Session) -> None:
    ids = [gene.id for gene in seeded_session.scalars(select(Gene).where(Gene.name.in_(AXANTHICS)))]

    assert not list(seeded_session.scalars(select(GeneLine).where(GeneLine.gene_id.in_(ids))))


def test_a_second_seed_changes_nothing_about_the_lines(seeded_session: Session) -> None:
    report = load_seed(seeded_session)

    assert report.gene_lines_added == report.gene_lines_updated == 0
    assert report.line_pairs_added == report.line_pairs_updated == 0
    assert not report.changed


def test_a_line_a_keeper_edited_is_left_alone(seeded_session: Session) -> None:
    bell = _line(seeded_session, "Desert Ghost", "Bell")
    bell.note_i18n = {"en": "My own words."}
    bell.customised = True
    seeded_session.flush()

    load_seed(seeded_session)

    assert _line(seeded_session, "Desert Ghost", "Bell").note_i18n == {"en": "My own words."}


def _catalogue_copy(tmp_path: Path, lines: str) -> Path:
    directory = tmp_path / "catalogue"
    shutil.copytree(SEED_DIR, directory)
    (directory / "gene_lines.yaml").write_text(lines, encoding="utf-8")
    # The shipped lines are replaced, so the alias that names the Bell line
    # (Bell Line DG) names none here.
    genes = directory / "genes.yaml"
    genes.write_text(
        genes.read_text(encoding="utf-8").replace("    line: bell\n", "", 1), encoding="utf-8"
    )
    return directory


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        (
            "python_regius:\n  lines:\n    - gene: nonexistent\n      code: x\n      name: X\n",
            "unknown gene",
        ),
        (
            "python_regius:\n  lines:\n    - gene: desert_ghost\n      code: a\n      name: A\n"
            "  compatible:\n    - gene: desert_ghost\n      lines: [a, a]\n",
            "two different lines",
        ),
        (
            "python_regius:\n  lines:\n    - gene: desert_ghost\n      code: a\n      name: A\n"
            "  compatible:\n    - gene: desert_ghost\n      lines: [a, missing]\n",
            "unknown gene_line python_regius.desert_ghost.missing",
        ),
        (
            "python_regius:\n  lines:\n    - gene: desert_ghost\n      code: a\n      name: A\n"
            "    - gene: desert_ghost\n      code: b\n      name: B\n"
            "  compatible:\n    - gene: desert_ghost\n      lines: [a, b]\n"
            "      confidence: certain\n",
            "confidence",
        ),
        (
            "python_regius:\n  lines:\n    - gene: desert_ghost\n      name: A\n",
            "no code",
        ),
    ],
)
def test_a_catalogue_that_describes_its_lines_wrongly_is_refused(
    isolated_database: Path, tmp_path: Path, lines: str, message: str
) -> None:
    upgrade_to_head()
    directory = _catalogue_copy(tmp_path, lines)

    with session_scope() as session, pytest.raises(SeedError, match=message):
        load_seed(session, directory)


def test_the_database_keeps_a_pair_once_and_in_order(seeded_session: Session) -> None:
    bell = _line(seeded_session, "Desert Ghost", "Bell")
    enhancer = _line(seeded_session, "Desert Ghost", "Enhancer")
    low, high = sorted((bell.id, enhancer.id))

    with pytest.raises(IntegrityError):
        seeded_session.add(GeneLineCompatible(line_a_id=low, line_b_id=high))
        seeded_session.flush()
    seeded_session.rollback()

    other = _other_line(seeded_session, "Desert Ghost")
    with pytest.raises(IntegrityError):
        seeded_session.add(GeneLineCompatible(line_a_id=other.id, line_b_id=bell.id))
        seeded_session.flush()


# The schema


def _tables(engine: Any) -> set[str]:  # noqa: ANN401
    with engine.connect() as connection:
        return {
            row[0]
            for row in connection.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))
        }


def test_an_animal_written_before_the_lines_keeps_its_genes_through_the_upgrade(
    isolated_database: Path,
) -> None:
    engine = get_engine()
    command.upgrade(build_config(engine), "0016")
    now = "2026-01-01 00:00:00"
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO species (id, code, name_i18n, latin, uid_prefix,"
                " feed_interval_juvenile_days, feed_interval_adult_days, created_at, updated_at)"
                " VALUES (1, 'x', :name, 'X', 'X', 7, 14, :now, :now)"
            ),
            {"name": json.dumps({"en": "X"}), "now": now},
        )
        connection.execute(
            text(
                "INSERT INTO gene (id, species_id, name, inheritance, wobble, super_wobble,"
                " created_at, updated_at, source, customised)"
                " VALUES (1, 1, 'Desert Ghost', 'recessive', 0, 0, :now, :now, 'builtin', 0)"
            ),
            {"now": now},
        )
        connection.execute(
            text(
                "INSERT INTO animal (id, uid, species_id, sex, hatch_precision, origin, status,"
                " version, created_at, updated_at)"
                " VALUES (1, 'X-0001', 1, 'F', 'unknown', 'own', 'breeding', 1, :now, :now)"
            ),
            {"now": now},
        )
        connection.execute(
            text(
                "INSERT INTO animal_gene (animal_id, gene_id, zygosity, created_at, updated_at)"
                " VALUES (1, 1, 'visual', :now, :now)"
            ),
            {"now": now},
        )

    upgrade_to_head()

    with engine.connect() as connection:
        kept = connection.execute(
            text("SELECT zygosity, line_id, line_verified FROM animal_gene")
        ).all()
        group = connection.execute(text("SELECT line_group FROM gene")).scalar()
    assert kept == [("visual", None, 0)]
    assert group is None
    assert {"gene_line", "gene_line_compatible"} <= _tables(engine)


def test_the_schema_goes_back_to_before_the_lines_and_forward_again(
    isolated_database: Path,
) -> None:
    upgrade_to_head()
    engine = get_engine()
    config = build_config(engine)
    now = "2026-01-01 00:00:00"
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO species (id, code, name_i18n, latin, uid_prefix,"
                " feed_interval_juvenile_days, feed_interval_adult_days, created_at, updated_at,"
                " sync_id) VALUES (1, 'x', :name, 'X', 'X', 7, 14, :now, :now, 's-1')"
            ),
            {"name": json.dumps({"en": "X"}), "now": now},
        )
        connection.execute(
            text(
                "INSERT INTO gene (id, species_id, name, inheritance,"
                " line_group, created_at, updated_at, source, customised, sync_id)"
                " VALUES (1, 1, 'G', 'recessive', 'g', :now, :now, 'own', 0, 'g-1')"
            ),
            {"now": now},
        )
        connection.execute(
            text(
                "INSERT INTO gene_line (id, gene_id, name, source, customised, created_at,"
                " updated_at, sync_id) VALUES (1, 1, 'A', 'own', 0, :now, :now, 'l-1')"
            ),
            {"now": now},
        )
        connection.execute(
            text(
                "INSERT INTO animal (id, uid, species_id, sex, hatch_precision, origin, status,"
                " version, created_at, updated_at, sync_id)"
                " VALUES (1, 'X-0001', 1, 'F', 'unknown', 'own', 'breeding', 1, :now, :now, 'a-1')"
            ),
            {"now": now},
        )
        connection.execute(
            text(
                "INSERT INTO animal_gene (animal_id, gene_id, zygosity, line_id, line_verified,"
                " created_at, updated_at, sync_id)"
                " VALUES (1, 1, 'visual', 1, 1, :now, :now, 'ag-1')"
            ),
            {"now": now},
        )

    command.downgrade(config, "0016")
    with engine.connect() as connection:
        columns = {row[1] for row in connection.execute(text("PRAGMA table_info(animal_gene)"))}
        gene_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(gene)"))}
        kept = connection.execute(text("SELECT gene_id, zygosity FROM animal_gene")).all()
    assert {"line_id", "line_verified"}.isdisjoint(columns)
    assert "line_group" not in gene_columns
    assert kept == [(1, "visual")]
    assert not {"gene_line", "gene_line_compatible"} & _tables(engine)

    upgrade_to_head()
    assert {"gene_line", "gene_line_compatible"} <= _tables(engine)


# What a pairing makes of the lines


def test_two_animals_of_one_line_say_nothing_when_both_are_verified(
    seeded_session: Session,
) -> None:
    found = pairing_warnings(
        [_carry(seeded_session, "Desert Ghost", line="Bell", verified=True)],
        [_carry(seeded_session, "Desert Ghost", line="Bell", verified=True)],
        load_rules(seeded_session),
    )

    assert found == []


def test_a_line_nobody_wrote_down_is_the_question_to_ask_the_seller(
    seeded_session: Session,
) -> None:
    rules = load_rules(seeded_session)
    both = pairing_warnings(
        [_carry(seeded_session, "Desert Ghost")], [_carry(seeded_session, "Desert Ghost")], rules
    )
    female_only = pairing_warnings(
        [_carry(seeded_session, "Desert Ghost")],
        [_carry(seeded_session, "Desert Ghost", line="Bell")],
        rules,
    )
    male_only = pairing_warnings(
        [_carry(seeded_session, "Desert Ghost", line="Bell")],
        [_carry(seeded_session, "Desert Ghost")],
        rules,
    )

    assert _kinds(both) == _kinds(female_only) == _kinds(male_only) == [WarningKind.UNKNOWN_LINE]
    assert "either parent" in both[0].text
    assert "female's" in female_only[0].text
    assert "male's" in male_only[0].text
    assert all(item.is_warning for item in (*both, *female_only, *male_only))


def test_a_line_that_is_known_but_not_verified_is_said_to_be_unverified(
    seeded_session: Session,
) -> None:
    rules = load_rules(seeded_session)
    verified = _carry(seeded_session, "Desert Ghost", line="Bell", verified=True)
    unverified = _carry(seeded_session, "Desert Ghost", line="Bell")

    neither = pairing_warnings([unverified], [unverified], rules)
    male = pairing_warnings([verified], [unverified], rules)
    female = pairing_warnings([unverified], [verified], rules)

    assert _kinds(neither) == _kinds(male) == _kinds(female) == [WarningKind.UNVERIFIED]
    assert "Neither" in neither[0].text
    assert "male's" in male[0].text
    assert "female's" in female[0].text


def test_lines_that_breeders_report_as_compatible_are_called_reported_and_not_proven(
    seeded_session: Session,
) -> None:
    rules = load_rules(seeded_session)

    medium = pairing_warnings(
        [_carry(seeded_session, "Desert Ghost", line="Bell", verified=True)],
        [_carry(seeded_session, "Desert Ghost", line="Enhancer", verified=True)],
        rules,
    )
    low = pairing_warnings(
        [_carry(seeded_session, "Desert Ghost", line="Bell", verified=True)],
        [_carry(seeded_session, "Desert Ghost", line="NERD", verified=True)],
        rules,
    )

    assert _kinds(medium) == _kinds(low) == [WarningKind.REPORTED]
    assert not medium[0].is_warning
    assert "Breeders report" in medium[0].text
    assert "One breeder reports" in low[0].text


def test_lines_not_known_to_be_one_gene_are_an_incompatibility(seeded_session: Session) -> None:
    other = _other_line(seeded_session, "Desert Ghost")
    rules = load_rules(seeded_session)
    bell = _carry(seeded_session, "Desert Ghost", line="Bell", verified=True)
    elsewhere = CarriedGene(
        gene=_gene(seeded_session, "Desert Ghost"),
        zygosity=Zygosity.VISUAL,
        line=other,
        line_verified=True,
    )

    found = pairing_warnings([bell], [elsewhere], rules)

    assert _kinds(found) == [WarningKind.INCOMPATIBLE]
    assert "Bell" in found[0].text
    assert "Elsewhere" in found[0].text
    assert "double hets" in found[0].text


def test_an_axanthic_has_no_lines_so_only_its_verification_is_in_question(
    seeded_session: Session,
) -> None:
    rules = load_rules(seeded_session)
    unverified = _carry(seeded_session, "Axanthic (VPI)")
    verified = _carry(seeded_session, "Axanthic (VPI)", verified=True)

    assert _kinds(pairing_warnings([unverified], [verified], rules)) == [WarningKind.UNVERIFIED]
    assert pairing_warnings([verified], [verified], rules) == []


def test_two_different_axanthics_are_said_to_make_only_double_hets(
    seeded_session: Session,
) -> None:
    found = pairing_warnings(
        [_carry(seeded_session, "Axanthic (VPI)", verified=True)],
        [_carry(seeded_session, "Axanthic (TSK)", verified=True)],
        load_rules(seeded_session),
    )

    assert _kinds(found) == [WarningKind.DIFFERENT_GENES]
    assert not found[0].is_warning
    assert "Axanthic (VPI)" in found[0].text
    assert "Axanthic (TSK)" in found[0].text


def test_a_warning_comes_before_a_note(seeded_session: Session) -> None:
    rules = load_rules(seeded_session)
    female = [
        _carry(seeded_session, "Axanthic (VPI)", verified=True),
        _carry(seeded_session, "Desert Ghost"),
    ]
    male = [
        _carry(seeded_session, "Axanthic (TSK)", verified=True),
        _carry(seeded_session, "Desert Ghost"),
    ]

    found = pairing_warnings(female, male, rules)

    assert _kinds(found) == [WarningKind.UNKNOWN_LINE, WarningKind.DIFFERENT_GENES]


def test_nothing_is_said_where_the_origin_makes_no_difference(seeded_session: Session) -> None:
    rules = load_rules(seeded_session)

    assert (
        pairing_warnings(
            [_carry(seeded_session, "Piebald")], [_carry(seeded_session, "Piebald")], rules
        )
        == []
    )
    # One parent without the gene: there is nothing to match.
    assert pairing_warnings([_carry(seeded_session, "Desert Ghost")], [], rules) == []
    assert pairing_warnings([], [], rules) == []


def test_a_het_counts_as_carrying_the_gene_for_the_question_of_its_line(
    seeded_session: Session,
) -> None:
    found = pairing_warnings(
        [_carry(seeded_session, "Desert Ghost", Zygosity.HET)],
        [_carry(seeded_session, "Desert Ghost", Zygosity.HET)],
        load_rules(seeded_session),
    )

    assert _kinds(found) == [WarningKind.UNKNOWN_LINE]


# What the calculator counts


def _combos(session: Session) -> dict[tuple[int, int], str]:
    return combo_lookup(list(session.scalars(select(NamedCombo))))


def test_lines_known_to_be_one_gene_cross_as_one_gene(seeded_session: Session) -> None:
    result = _by_name(
        cross(
            [_carry(seeded_session, "Desert Ghost", line="Bell")],
            [_carry(seeded_session, "Desert Ghost", line="Enhancer")],
            _combos(seeded_session),
            load_rules(seeded_session),
        )
    )

    assert result == {"Desert Ghost": pytest.approx(100, abs=PRECISION)}


def test_a_line_nobody_wrote_down_crosses_as_before(seeded_session: Session) -> None:
    het = Zygosity.HET
    result = _by_name(
        cross(
            [_carry(seeded_session, "Desert Ghost", het)],
            [_carry(seeded_session, "Desert Ghost", het)],
            _combos(seeded_session),
            load_rules(seeded_session),
        )
    )

    assert result["Desert Ghost"] == pytest.approx(25, abs=PRECISION)


def test_lines_not_known_to_be_one_gene_cross_as_two_genes(seeded_session: Session) -> None:
    other = _other_line(seeded_session, "Desert Ghost")
    gene = _gene(seeded_session, "Desert Ghost")
    mother = [
        CarriedGene(
            gene=gene, zygosity=Zygosity.HET, line=_line(seeded_session, "Desert Ghost", "Bell")
        )
    ]
    father = [CarriedGene(gene=gene, zygosity=Zygosity.HET, line=other)]
    combos = _combos(seeded_session)

    unknown = [CarriedGene(gene=gene, zygosity=Zygosity.HET)]
    as_one = _by_name(cross(unknown, unknown, combos))
    as_two = _by_name(cross(mother, father, combos, load_rules(seeded_session)))

    assert as_one["Desert Ghost"] == pytest.approx(25, abs=PRECISION)
    assert "Desert Ghost" not in as_two
    assert sum(as_two.values()) == pytest.approx(100, abs=PRECISION)
    assert any("Desert Ghost (Bell)" in name for name in as_two)
    assert any("Desert Ghost (Elsewhere)" in name for name in as_two)


def test_two_visuals_of_lines_that_do_not_match_make_double_hets_and_no_visual(
    seeded_session: Session,
) -> None:
    other = _other_line(seeded_session, "Desert Ghost")
    gene = _gene(seeded_session, "Desert Ghost")
    mother = [
        CarriedGene(
            gene=gene, zygosity=Zygosity.VISUAL, line=_line(seeded_session, "Desert Ghost", "Bell")
        )
    ]
    father = [CarriedGene(gene=gene, zygosity=Zygosity.VISUAL, line=other)]

    result = _by_name(cross(mother, father, _combos(seeded_session), load_rules(seeded_session)))

    assert list(result.values()) == [pytest.approx(100, abs=PRECISION)]
    (name,) = result
    assert name == "het Desert Ghost (Bell) het Desert Ghost (Elsewhere)"


def test_the_split_follows_the_rules_it_is_given(seeded_session: Session) -> None:
    other = _other_line(seeded_session, "Desert Ghost")
    gene = _gene(seeded_session, "Desert Ghost")
    bell = CarriedGene(
        gene=gene, zygosity=Zygosity.VISUAL, line=_line(seeded_session, "Desert Ghost", "Bell")
    )
    elsewhere = CarriedGene(gene=gene, zygosity=Zygosity.VISUAL, line=other)

    assert split_genes([bell], [elsewhere], load_rules(seeded_session)) == {gene.id}
    assert split_genes([bell], [elsewhere], NO_RULES) == {gene.id}
    assert split_genes([bell], [bell], NO_RULES) == frozenset()
    # An unrecorded line is never a reason to split: that is what the warning is for.
    unknown = CarriedGene(gene=gene, zygosity=Zygosity.VISUAL)
    assert split_genes([bell], [unknown], load_rules(seeded_session)) == frozenset()


def test_two_axanthic_lines_already_cross_as_two_genes(seeded_session: Session) -> None:
    result = _by_name(
        cross(
            [_carry(seeded_session, "Axanthic (VPI)")],
            [_carry(seeded_session, "Axanthic (TSK)")],
            _combos(seeded_session),
            load_rules(seeded_session),
        )
    )

    assert result == {"het Axanthic (TSK) het Axanthic (VPI)": pytest.approx(100, abs=PRECISION)}


# The form and the screens

Payload = dict[str, Any]


def _post(client: httpx2.Client, url: str, payload: Payload) -> httpx2.Response:
    client.get("/")
    token = client.cookies[CSRF_COOKIE]
    return client.post(url, data={**payload, "csrf_token": token}, follow_redirects=False)


def _ids() -> dict[str, int]:
    with session_scope() as session:
        found = {gene.name: gene.id for gene in session.scalars(select(Gene))}
        found.update({f"line:{line.name}": line.id for line in session.scalars(select(GeneLine))})
        found["species"] = session.scalars(
            select(Species.id).where(Species.code == "python_regius")
        ).one()
    return found


def _form(species_id: int, rows: list[tuple[int, str, str, str, str]], **overrides: str) -> Payload:
    """Build an animal form; a row is gene, zygosity, probability, line and verified."""
    payload: Payload = {
        "species_id": str(species_id),
        "name": "Clever",
        "sex": Sex.FEMALE.value,
        "status": "breeding",
        "hatch_precision": "unknown",
        "origin": "own",
        "gene_id": [str(row[0]) for row in rows],
        "zygosity": [row[1] for row in rows],
        "probability": [row[2] for row in rows],
        "line_id": [row[3] for row in rows],
        "line_verified": [row[4] for row in rows],
    }
    payload.update(overrides)
    return payload


def test_an_animal_is_saved_with_its_line_and_the_screens_show_it(
    build_client: ClientFactory,
) -> None:
    ids = _ids()
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        response = _post(
            client,
            "/animals",
            _form(
                ids["species"],
                [(ids["Desert Ghost"], "visual", "", str(ids["line:Bell"]), "1")],
            ),
        )
        assert response.status_code == HTTPStatus.SEE_OTHER
        detail = client.get(response.headers["location"])
        edit = client.get(f"{response.headers['location']}/edit")

    with session_scope() as session:
        row = session.scalars(select(AnimalGene)).one()
        assert (row.line_id, row.line_verified) == (ids["line:Bell"], True)
    assert "Bell" in detail.text
    assert "verified" in detail.text
    assert f'value="{ids["line:Bell"]}" selected' in edit.text


def test_an_axanthic_can_be_marked_verified_without_a_line(build_client: ClientFactory) -> None:
    ids = _ids()
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        response = _post(
            client,
            "/animals",
            _form(ids["species"], [(ids["Axanthic (VPI)"], "visual", "", "", "1")]),
        )

    assert response.status_code == HTTPStatus.SEE_OTHER
    with session_scope() as session:
        row = session.scalars(select(AnimalGene)).one()
        assert row.line_id is None
        assert row.line_verified is True


@pytest.mark.parametrize(
    ("gene", "line", "verified", "message"),
    [
        ("Piebald", "line:Bell", "0", "belongs to another gene"),
        ("Axanthic (VPI)", "line:Bell", "0", "belongs to another gene"),
        ("Desert Ghost", "999999", "0", "does not exist"),
        ("Desert Ghost", "", "1", "Pick the line that is verified"),
    ],
)
def test_a_line_that_cannot_be_the_genes_is_refused_at_its_field(
    build_client: ClientFactory, gene: str, line: str, verified: str, message: str
) -> None:
    ids = _ids()
    line_id = str(ids[line]) if line.startswith("line:") else line
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        response = _post(
            client,
            "/animals",
            _form(ids["species"], [(ids[gene], "visual", "", line_id, verified)]),
        )

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert message in response.text
    with session_scope() as session:
        assert session.scalars(select(Animal)).first() is None


def _pair(session: Session, *, line: str | None, verified: bool = False) -> tuple[int, int]:
    """A Desert Ghost male and female, with the line of each given or not."""
    gene = _gene(session, "Desert Ghost")
    species = session.scalars(select(Species.id).where(Species.code == "python_regius")).one()
    made: list[int] = []
    for uid, sex in (("PR-9001", Sex.MALE), ("PR-9002", Sex.FEMALE)):
        animal = Animal(uid=uid, species_id=species, sex=sex)
        session.add(animal)
        session.flush()
        session.add(
            AnimalGene(
                animal_id=animal.id,
                gene_id=gene.id,
                zygosity=Zygosity.VISUAL,
                line_id=_line(session, "Desert Ghost", line).id if line else None,
                line_verified=verified,
            )
        )
        made.append(animal.id)
    session.flush()
    return made[0], made[1]


def test_the_calculator_asks_about_a_line_nobody_recorded(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            sire, dam = _pair(session, line=None)

        page = client.get(f"/genetics?sire_id={sire}&dam_id={dam}")

    assert page.status_code == HTTPStatus.OK
    assert "not recorded for either parent" in page.text
    assert 'role="alert"' in page.text


def test_the_calculator_says_it_in_czech_too(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "cs"}) as client:
        with session_scope() as session:
            sire, dam = _pair(session, line=None)

        page = client.get(f"/genetics?sire_id={sire}&dam_id={dam}")

    assert "není u žádného z rodičů zapsaná linie" in page.text
    assert "dvojití heti" in page.text
    set_language("en")


def test_the_calculator_is_quiet_about_verified_lines_of_one_gene(
    build_client: ClientFactory,
) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            sire, dam = _pair(session, line="Bell", verified=True)

        page = client.get(f"/genetics?sire_id={sire}&dam_id={dam}")

    assert "double hets" not in page.text
    assert "100.00 %" in page.text


def test_a_pairing_in_doubt_opens_on_what_is_in_doubt(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            sire, dam = _pair(session, line=None)

        response = _post(
            client,
            "/breeding/pairings",
            {"male_id": str(sire), "female_id": str(dam), "season": "2026/27"},
        )
        page = client.get(response.headers["location"])
        season = client.get("/breeding?season=2026/27")

    assert "/breeding/pairings/" in response.headers["location"]
    assert "not recorded for either parent" in page.text
    assert "The lines of this pair are in doubt" in season.text


def test_a_pairing_with_nothing_in_doubt_goes_back_to_the_season(
    build_client: ClientFactory,
) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            sire, dam = _pair(session, line="Bell", verified=True)

        response = _post(
            client,
            "/breeding/pairings",
            {"male_id": str(sire), "female_id": str(dam), "season": "2026/27"},
        )
        season = client.get(response.headers["location"])

    assert response.headers["location"].startswith("/breeding")
    assert "/breeding/pairings/" not in response.headers["location"]
    assert "The lines of this pair are in doubt" not in season.text


@pytest.mark.parametrize(
    ("who", "expected"),
    [
        (lines.BOTH, "U žádného z rodičů není linie Desert Ghost ověřená"),
        (lines.FEMALE, "Linie Desert Ghost u samice není ověřená"),
        (lines.MALE, "Linie Desert Ghost u samce není ověřená"),
    ],
)
def test_an_unverified_line_reads_as_czech(who: str, expected: str) -> None:
    """The line is what is unverified, and Czech says so in the line's gender."""
    set_language("cs")

    said = gettext(lines._UNVERIFIED[who]).format(gene="Desert Ghost")

    assert said.startswith(expected)
