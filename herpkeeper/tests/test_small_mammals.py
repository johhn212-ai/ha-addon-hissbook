"""The second wave of species, small caged mammals among them.

The keeper asked for mammals as people keep them in a cage or a tank - no
dogs, no cats, no birds - so the group is pinned to exactly those. The rest
checks what the second wave promises on top of the first: every species has
its warmth, its menu and its floor, the guinea pig is told about vitamin C
and nobody else is, and a listing a keeper might misread is explained.
"""

from __future__ import annotations

from http import HTTPStatus

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import session_scope
from app.enums import FoodGroup, SpeciesGroup, SupplementAdvice, SupplementTopic
from app.models import ClimateTarget, HousingRule, Species, SpeciesDiet, SpeciesSupplement
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
CZECH = {"HERPKEEPER_LANGUAGE": "cs"}
CAGED = {
    "meriones_unguiculatus",
    "mesocricetus_auratus",
    "octodon_degus",
    "chinchilla_lanigera",
    "cavia_porcellus",
    "atelerix_albiventris",
}
WAVE_TWO = CAGED | {
    "heterodon_nasicus",
    "lampropeltis_triangulum_campbelli",
    "epicrates_cenchria",
    "morelia_spilota",
    "antaresia_childreni",
    "hemitheconyx_caudicinctus",
    "phelsuma_grandis",
    "furcifer_pardalis",
    "varanus_acanthurus",
    "uromastyx_geyri",
    "sternotherus_odoratus",
    "bombina_orientalis",
    "dendrobates_tinctorius",
    "brachypelma_hamorii",
    "caribena_versicolor",
    "pandinus_imperator",
    "lissachatina_fulica",
    "extatosoma_tiaratum",
}


def _species(session: Session, code: str) -> Species:
    found = session.scalar(select(Species).where(Species.code == code))
    assert found is not None, code
    return found


def test_the_mammals_are_the_ones_kept_in_a_cage(seeded_session: Session) -> None:
    mammals = set(
        seeded_session.scalars(select(Species.code).where(Species.group == SpeciesGroup.MAMMAL))
    )

    assert mammals == CAGED
    for code in mammals:
        species = _species(seeded_session, code)
        assert not species.sheds, code
        assert species.feed_interval_adult_days >= 1, code


def test_every_new_species_has_its_warmth_menu_and_floor(seeded_session: Session) -> None:
    assert len(WAVE_TWO) == 24
    for code in sorted(WAVE_TWO):
        species = _species(seeded_session, code)
        climate = seeded_session.scalars(
            select(ClimateTarget).where(ClimateTarget.species_id == species.id)
        ).all()
        menu = seeded_session.scalars(
            select(SpeciesDiet).where(SpeciesDiet.species_id == species.id)
        ).all()
        rules = seeded_session.scalars(
            select(HousingRule).where(HousingRule.species_id == species.id)
        ).all()
        assert climate, code
        assert menu, code
        assert rules, code
        assert species.name_i18n["cs"] and species.name_i18n["en"], code


def test_seed_eaters_are_given_seeds_in_their_place(seeded_session: Session) -> None:
    eaters = set(
        seeded_session.scalars(
            select(Species.code)
            .join(SpeciesDiet, SpeciesDiet.species_id == Species.id)
            .where(SpeciesDiet.food_group == FoodGroup.SEED)
        )
    )

    assert {"meriones_unguiculatus", "mesocricetus_auratus"} <= eaters


def test_only_the_guinea_pig_is_told_about_vitamin_c(seeded_session: Session) -> None:
    lines = seeded_session.scalars(
        select(SpeciesSupplement).where(SpeciesSupplement.topic == SupplementTopic.VITAMIN_C)
    ).all()

    assert len(lines) == 1
    line = lines[0]
    assert line.species_id == _species(seeded_session, "cavia_porcellus").id
    assert line.advice is SupplementAdvice.GIVE
    assert len(line.sources) >= 2
    for language in ("cs", "en"):
        assert line.young_i18n[language] and line.adult_i18n[language], language
        assert line.breeding_i18n[language] and line.note_i18n[language], language


def test_a_pet_chinchilla_is_told_it_needs_no_papers(seeded_session: Session) -> None:
    chinchilla = _species(seeded_session, "chinchilla_lanigera")

    assert chinchilla.legal_i18n is not None
    assert "domesticated form" in chinchilla.legal_i18n["en"]
    assert "domestikované formy" in chinchilla.legal_i18n["cs"]


def test_the_catalogue_shelves_the_small_mammals(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        page = client.get("/catalogue?group=mammal")

    assert page.status_code == HTTPStatus.OK
    assert "Drobný savec" in page.text
    for name in ("Morče", "Činčila vlnatá", "Pískomil mongolský"):
        assert name in page.text, name
    assert "Krajta Childrenova" not in page.text


def test_a_mammal_is_not_asked_whether_it_sheds(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            guinea_pig = _species(session, "cavia_porcellus").id
            python = _species(session, "antaresia_childreni").id
        mammal = client.get(f"/catalogue/{guinea_pig}")
        snake = client.get(f"/catalogue/{python}")

    assert mammal.status_code == HTTPStatus.OK
    assert "Sheds its skin" not in mammal.text
    assert "Vitamin C" in mammal.text
    assert "Sheds its skin" in snake.text
