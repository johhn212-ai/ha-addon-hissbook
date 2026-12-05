"""The genetics engine, against the crosses the specification insists on.

Every one of these is a pairing a keeper would actually make, and the expected
answer is the one the hobby quotes. They are here because a calculator that is
subtly wrong is worse than none: nobody checks arithmetic they asked a machine
to do, and the mistake only shows up a year later in a clutch.

The figure worth understanding is 66%. Two het parents make a quarter visual,
and of the three that are not visual, two in three carry the gene. The hobby
says 66% poss het because it is conditioned on what is seen in the tub.
"""

from __future__ import annotations

from http import HTTPStatus

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import session_scope
from app.enums import Sex, Zygosity
from app.genetics import MAX_OUTCOMES, TooManyOutcomesError, cross
from app.models import Animal, AnimalGene, Gene, NamedCombo, Species
from app.morphs import CarriedGene, combo_lookup
from tests.conftest import ClientFactory


def _recorded(
    session: Session,
    uid: str,
    sex: Sex,
    genes: list[tuple[str, Zygosity]],
    code: str = "python_regius",
) -> int:
    """Put an animal with its genetics into the database and return its id."""
    species = session.scalar(select(Species).where(Species.code == code))
    assert species is not None
    animal = Animal(uid=uid, species_id=species.id, sex=sex)
    session.add(animal)
    session.flush()
    for name, zygosity in genes:
        gene = session.scalar(select(Gene).where(Gene.name == name))
        assert gene is not None
        session.add(AnimalGene(animal_id=animal.id, gene_id=gene.id, zygosity=zygosity))
    session.flush()
    return animal.id


PRECISION = 0.01


def _gene(session: Session, name: str) -> Gene:
    gene = session.scalar(select(Gene).where(Gene.name == name))
    assert gene is not None, f"the seed has no gene called {name}"
    return gene


def _combos(session: Session) -> dict[tuple[int, int], str]:
    return combo_lookup(list(session.scalars(select(NamedCombo))))


def _carry(
    session: Session, *entries: tuple[str, Zygosity] | tuple[str, Zygosity, int]
) -> list[CarriedGene]:
    carried: list[CarriedGene] = []
    for entry in entries:
        name, zygosity = entry[0], entry[1]
        probability = entry[2] if len(entry) > 2 else None
        carried.append(
            CarriedGene(gene=_gene(session, name), zygosity=zygosity, probability=probability)
        )
    return carried


def _by_name(outcomes: list) -> dict[str, float]:
    return {outcome.name: round(outcome.percent, 2) for outcome in outcomes}


def test_the_percentages_always_add_up(seeded_session: Session) -> None:
    result = cross(
        _carry(seeded_session, ("Pastel", Zygosity.SINGLE), ("Piebald", Zygosity.HET)),
        _carry(seeded_session, ("Pastel", Zygosity.SINGLE), ("Clown", Zygosity.HET)),
        _combos(seeded_session),
    )

    assert sum(outcome.percent for outcome in result) == pytest.approx(100, abs=PRECISION)


def test_pastel_dg_by_pastel_dg_het_pied(seeded_session: Session) -> None:
    """The first cross the specification names, from §7."""
    mother = _carry(seeded_session, ("Pastel", Zygosity.SINGLE), ("Desert Ghost", Zygosity.VISUAL))
    father = _carry(
        seeded_session,
        ("Pastel", Zygosity.SINGLE),
        ("Desert Ghost", Zygosity.VISUAL),
        ("Piebald", Zygosity.HET),
    )

    result = _by_name(cross(mother, father, _combos(seeded_session)))

    assert result == {
        "Super Pastel Desert Ghost 50% poss het Piebald": 25.0,
        "Pastel Desert Ghost 50% poss het Piebald": 50.0,
        "Desert Ghost 50% poss het Piebald": 25.0,
    }


def test_lesser_pinstripe_clown_by_ghi_dg_het_clown(seeded_session: Session) -> None:
    """The second cross from §7: two recessives behaving differently at once."""
    mother = _carry(
        seeded_session,
        ("Lesser", Zygosity.SINGLE),
        ("Pinstripe", Zygosity.SINGLE),
        ("Clown", Zygosity.VISUAL),
    )
    father = _carry(
        seeded_session,
        ("GHI", Zygosity.SINGLE),
        ("Desert Ghost", Zygosity.VISUAL),
        ("Clown", Zygosity.HET),
    )

    outcomes = cross(mother, father, _combos(seeded_session))
    result = _by_name(outcomes)

    # Clown: visual against het, so half the clutch is visual and half carries.
    visual_clown = sum(
        share for name, share in result.items() if "Clown" in name and "het Clown" not in name
    )
    het_clown = sum(share for name, share in result.items() if "het Clown" in name)
    assert visual_clown == pytest.approx(50, abs=PRECISION)
    assert het_clown == pytest.approx(50, abs=PRECISION)

    # Desert Ghost: visual against wild type, so every animal carries one copy.
    assert all("het Desert Ghost" in name for name in result)

    for visible in ("Lesser", "Pinstripe", "GHI"):
        share = sum(value for name, value in result.items() if visible in name)
        assert share == pytest.approx(50, abs=PRECISION), visible


def test_lesser_by_mojave_makes_a_quarter_blue_eyed_lucy(seeded_session: Session) -> None:
    """The third cross from §7: two genes of one complex have a name together."""
    result = _by_name(
        cross(
            _carry(seeded_session, ("Lesser", Zygosity.SINGLE)),
            _carry(seeded_session, ("Mojave", Zygosity.SINGLE)),
            _combos(seeded_session),
        )
    )

    assert result["BEL"] == pytest.approx(25, abs=PRECISION)
    assert result["Lesser"] == pytest.approx(25, abs=PRECISION)
    assert result["Mojave"] == pytest.approx(25, abs=PRECISION)
    assert result["Normal"] == pytest.approx(25, abs=PRECISION)


def test_het_by_het_makes_a_quarter_visual_and_the_rest_sixty_six(
    seeded_session: Session,
) -> None:
    """The fourth cross from §7, and the reason the hobby says 66 and not 50."""
    result = _by_name(
        cross(
            _carry(seeded_session, ("Piebald", Zygosity.HET)),
            _carry(seeded_session, ("Piebald", Zygosity.HET)),
            _combos(seeded_session),
        )
    )

    assert result == {"66% poss het Piebald": 75.0, "Piebald": 25.0}


def test_a_visual_by_a_wild_type_makes_every_offspring_a_full_het(
    seeded_session: Session,
) -> None:
    result = _by_name(
        cross(
            _carry(seeded_session, ("Piebald", Zygosity.VISUAL)),
            [],
            _combos(seeded_session),
        )
    )

    assert result == {"het Piebald": 100.0}


def test_a_super_by_a_wild_type_makes_every_offspring_single(
    seeded_session: Session,
) -> None:
    result = _by_name(
        cross(
            _carry(seeded_session, ("Pastel", Zygosity.SUPER)),
            [],
            _combos(seeded_session),
        )
    )

    assert result == {"Pastel": 100.0}


def test_a_possible_het_parent_halves_what_it_passes_on(seeded_session: Session) -> None:
    """A parent that is 50% poss het makes offspring that are 25% poss het."""
    result = _by_name(
        cross(
            _carry(seeded_session, ("Piebald", Zygosity.POSSIBLE_HET, 50)),
            [],
            _combos(seeded_session),
        )
    )

    assert result == {"25% poss het Piebald": 100.0}


def test_two_wild_types_make_normals(seeded_session: Session) -> None:
    assert _by_name(cross([], [], _combos(seeded_session))) == {"Normal": 100.0}


def test_a_dominant_gene_does_not_have_a_super_form_in_the_name(
    seeded_session: Session,
) -> None:
    """Pinstripe by Pinstripe: a quarter carry two copies and still read the same."""
    result = _by_name(
        cross(
            _carry(seeded_session, ("Pinstripe", Zygosity.SINGLE)),
            _carry(seeded_session, ("Pinstripe", Zygosity.SINGLE)),
            _combos(seeded_session),
        )
    )

    assert sum(result.values()) == pytest.approx(100, abs=PRECISION)
    assert result["Normal"] == pytest.approx(25, abs=PRECISION)


def test_a_pairing_too_large_to_read_is_refused_rather_than_printed(
    seeded_session: Session,
) -> None:
    many = [
        CarriedGene(gene=gene, zygosity=Zygosity.HET)
        for gene in seeded_session.scalars(select(Gene).limit(12))
    ]

    with pytest.raises(TooManyOutcomesError):
        cross(many, many, _combos(seeded_session))

    assert MAX_OUTCOMES > 0


def test_the_calculator_asks_for_a_pair_before_it_says_anything(
    build_client: ClientFactory,
) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        page = client.get("/genetics")

    assert page.status_code == HTTPStatus.OK
    assert "Pick a pair" in page.text


def test_the_calculator_works_out_a_clutch_from_two_records(
    build_client: ClientFactory,
) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            sire = _recorded(session, "PR-8001", Sex.MALE, [("Piebald", Zygosity.HET)])
            dam = _recorded(session, "PR-8002", Sex.FEMALE, [("Piebald", Zygosity.HET)])

        page = client.get(f"/genetics?sire_id={sire}&dam_id={dam}")

    assert page.status_code == HTTPStatus.OK
    assert "66% poss het Piebald" in page.text
    assert "75.00 %" in page.text
    assert "25.00 %" in page.text


def test_two_different_species_are_refused(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            sire = _recorded(session, "PR-8003", Sex.MALE, [], code="python_regius")
            dam = _recorded(session, "PV-8004", Sex.FEMALE, [], code="pogona_vitticeps")

        page = client.get(f"/genetics?sire_id={sire}&dam_id={dam}")

    assert "different species" in page.text


def test_a_gene_with_a_warning_is_flagged_in_the_clutch(build_client: ClientFactory) -> None:
    """Spider is the reason this column exists."""
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            sire = _recorded(session, "PR-8005", Sex.MALE, [("Spider", Zygosity.SINGLE)])
            dam = _recorded(session, "PR-8006", Sex.FEMALE, [])

        page = client.get(f"/genetics?sire_id={sire}&dam_id={dam}")

    assert "Spider" in page.text
    assert "wobble" in page.text


def _dragon_gene(session: Session, name: str) -> Gene:
    species = session.scalar(select(Species).where(Species.code == "pogona_vitticeps"))
    assert species is not None
    gene = session.scalar(select(Gene).where(Gene.species_id == species.id, Gene.name == name))
    assert gene is not None, f"the seed has no bearded dragon gene called {name}"
    return gene


def test_a_coral_trans_dragon_is_named_and_its_colour_is_not_crossed(
    seeded_session: Session,
) -> None:
    from app.enums import Inheritance
    from app.genetics import line_bred
    from app.morphs import compose_morph_name

    coral = _dragon_gene(seeded_session, "Coral")
    trans = _dragon_gene(seeded_session, "Translucent")
    hypo = _dragon_gene(seeded_session, "Hypo")
    assert coral.inheritance is Inheritance.POLYGENIC
    naming = _combos(seeded_session)
    dam = [
        CarriedGene(gene=coral, zygosity=Zygosity.VISUAL),
        CarriedGene(gene=trans, zygosity=Zygosity.VISUAL),
    ]
    sire = [CarriedGene(gene=hypo, zygosity=Zygosity.HET)]

    assert compose_morph_name(dam, naming) == "Coral Translucent"
    outcomes = _by_name(cross(dam, sire, naming))
    assert outcomes == {"het Translucent 50% poss het Hypo": 100.0}
    assert line_bred(dam, sire) == [("Coral", "dam")]


def test_two_leatherbacks_make_a_silkback_and_wero_is_named(seeded_session: Session) -> None:
    leather = _dragon_gene(seeded_session, "Leatherback")
    single = CarriedGene(gene=leather, zygosity=Zygosity.SINGLE)
    outcomes = _by_name(cross([single], [single], _combos(seeded_session)))

    assert outcomes["Silkback"] == 25.0
    assert outcomes["Leatherback"] == 50.0
    names = {combo.name for combo in seeded_session.scalars(select(NamedCombo))}
    assert {"Silkback", "Wero"} <= names
