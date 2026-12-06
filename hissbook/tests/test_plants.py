"""The plant catalogue: what the seed ships, what each species makes of a plant,
and what the feed form suggests. Every animal here is invented."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app import diet, plants
from app.db import get_engine, session_scope
from app.enums import PLANT_GROUPS, DietRole, FoodGroup, PlantVerdict, RecordSource
from app.i18n import gettext
from app.migrate import build_config, upgrade_to_head
from app.models import Plant, SeedDismissal, Species, SpeciesDiet, SpeciesPlant
from app.seeding import load_seed


def _species(session: Session, code: str) -> Species:
    found = session.scalar(select(Species).where(Species.code == code))
    assert found is not None
    return found


def _plant(session: Session, code: str) -> Plant:
    found = session.scalar(select(Plant).where(Plant.code == code))
    assert found is not None
    return found


def _verdicts(session: Session, code: str) -> dict[str, PlantVerdict]:
    return {
        line.plant.code: line.verdict for line in plants.verdicts(session, _species(session, code))
    }


def test_the_catalogue_ships_what_to_feed_and_what_to_keep_out(seeded_session: Session) -> None:
    every = plants.every(seeded_session)
    poisonous = {plant.code for plant in plants.poisonous(seeded_session)}

    assert len(every) >= 80
    assert {"digitalis_purpurea", "taxus_baccata", "convallaria_majalis"} <= poisonous
    assert "taraxacum_officinale" not in poisonous
    assert all(plant.food_group in PLANT_GROUPS for plant in every)


def test_every_shipped_plant_names_its_sources_and_speaks_both_languages(
    seeded_session: Session,
) -> None:
    for plant in plants.every(seeded_session):
        assert len(plant.sources or []) >= 2, plant.code
        assert set(plant.name_i18n) == {"cs", "en"}, plant.code
        assert plant.note_i18n is not None, plant.code
        assert set(plant.note_i18n) == {"cs", "en"}, plant.code


def test_every_shipped_note_fits_the_form(seeded_session: Session) -> None:
    for plant in plants.every(seeded_session):
        for text_in_one_language in (plant.note_i18n or {}).values():
            assert len(text_in_one_language) <= diet.MAX_NOTE, plant.code
        for parts in (plant.parts_i18n or {}).values():
            assert len(parts) <= plants.MAX_PARTS, plant.code


def test_a_poisonous_plant_is_never_food_for_anything(seeded_session: Session) -> None:
    lines = seeded_session.execute(
        select(SpeciesPlant, Plant)
        .join(Plant, Plant.id == SpeciesPlant.plant_id)
        .where(Plant.toxic.is_(True))
    ).all()

    assert lines
    assert all(line.verdict is PlantVerdict.NEVER for line, _plant_row in lines)


def test_a_tortoise_is_fed_dandelion_and_kept_away_from_buttercups(
    seeded_session: Session,
) -> None:
    hermanni = _verdicts(seeded_session, "testudo_hermanni")
    sulcata = _verdicts(seeded_session, "centrochelys_sulcata")

    assert hermanni["taraxacum_officinale"] is PlantVerdict.FREELY
    assert hermanni["ranunculus_spp"] is PlantVerdict.NEVER
    assert hermanni["lactuca_sativa_capitata"] is PlantVerdict.NEVER
    # No fruit for either kind of tortoise: the sources split, and the stricter
    # side is kept.
    assert hermanni["malus_domestica"] is PlantVerdict.NEVER
    assert sulcata["malus_domestica"] is PlantVerdict.NEVER


@pytest.mark.parametrize(
    "code",
    ["stigmochelys_pardalis", "centrochelys_sulcata", "testudo_hermanni", "testudo_graeca"],
)
def test_a_tortoise_menu_agrees_with_its_plants_about_fruit(
    seeded_session: Session, code: str
) -> None:
    """Fruit is never for a tortoise on its menu, as it is plant by plant."""
    tortoise = _species(seeded_session, code)
    line = seeded_session.scalar(
        select(SpeciesDiet).where(
            SpeciesDiet.species_id == tortoise.id, SpeciesDiet.food_group == FoodGroup.FRUIT
        )
    )
    fruit = [
        verdict
        for plant_code, verdict in _verdicts(seeded_session, code).items()
        if _plant(seeded_session, plant_code).food_group is FoodGroup.FRUIT
    ]

    assert line is not None
    assert line.role is DietRole.NEVER
    assert fruit
    assert set(fruit) == {PlantVerdict.NEVER}


@pytest.mark.parametrize("code", ["testudo_hermanni", "testudo_graeca"])
def test_a_mediterranean_care_sheet_blames_fruit_only_for_what_sources_say(
    seeded_session: Session, code: str
) -> None:
    """Sugar, diarrhoea and gut parasites have sources; pyramiding from fruit has none."""
    care = _species(seeded_session, code).care_i18n or {}
    english = care["en"]["diet"]

    assert "Fruit does not belong" in english
    assert "Sources disagree" in english
    assert "Fruit and any animal protein" not in english


def test_a_snake_has_no_verdict_on_any_plant(seeded_session: Session) -> None:
    python = _species(seeded_session, "python_regius")

    assert plants.verdicts(seeded_session, python) == []
    menu = diet.menu_for(seeded_session, python)
    assert plants.for_feeding(seeded_session, python, menu.groups) == []


def test_the_feed_form_suggests_only_what_the_species_may_have(seeded_session: Session) -> None:
    hermanni = _species(seeded_session, "testudo_hermanni")
    menu = diet.menu_for(seeded_session, hermanni)

    offered = {plant.code for plant in plants.for_feeding(seeded_session, hermanni, menu.groups)}

    assert "taraxacum_officinale" in offered
    assert "hibiscus_syriacus" in offered
    assert "ranunculus_spp" not in offered
    assert "lactuca_sativa_capitata" not in offered
    # Rated for the dragon only: not known for the tortoise, and not poisonous,
    # so it is offered rather than hidden from the keeper.
    assert "eruca_vesicaria_sativa" in offered


def test_a_leopard_tortoise_is_offered_lambs_lettuce_and_chinese_cabbage(
    seeded_session: Session,
) -> None:
    leopard = _species(seeded_session, "stigmochelys_pardalis")
    menu = diet.menu_for(seeded_session, leopard)

    offered = {plant.code for plant in plants.for_feeding(seeded_session, leopard, menu.groups)}

    assert "valerianella_locusta" in offered
    assert "brassica_rapa_pekinensis" in offered
    assert "spinacia_oleracea" not in offered


def test_a_species_with_no_verdicts_is_offered_what_is_not_poisonous(
    seeded_session: Session,
) -> None:
    skink = _species(seeded_session, "tiliqua_scincoides")
    menu = diet.menu_for(seeded_session, skink)

    offered = plants.for_feeding(seeded_session, skink, menu.groups)
    codes = {plant.code for plant in offered}

    assert "taraxacum_officinale" in codes
    assert not any(plant.toxic for plant in offered)
    # The skink's menu has no flowers, so none is suggested.
    assert not any(plant.food_group is FoodGroup.FLOWER for plant in offered)


def test_the_card_groups_the_verdicts_freest_first(seeded_session: Session) -> None:
    groups = plants.grouped(seeded_session, _species(seeded_session, "pogona_vitticeps"))

    assert [group.verdict for group in groups] == list(plants.VERDICTS)
    assert all(group.lines for group in groups)


def test_a_plant_card_lists_the_species_that_rate_it(seeded_session: Session) -> None:
    rated = plants.rated_for(seeded_session, _plant(seeded_session, "malus_domestica"))

    codes = {entry.species.code for entry in rated}
    assert codes == {
        "testudo_hermanni",
        "testudo_graeca",
        "centrochelys_sulcata",
        "stigmochelys_pardalis",
        "pogona_vitticeps",
    }


def test_the_seed_is_idempotent_for_plants(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        first = load_seed(session)
    with session_scope() as session:
        second = load_seed(session)
        count = session.scalar(select(func.count()).select_from(SpeciesPlant))

    assert first.plants_added >= 80
    assert first.plant_verdicts_added == count
    assert not second.changed


def test_a_shipped_plant_taken_away_stays_away(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
        plants.delete(session, _plant(session, "rosa_spp"))

    with session_scope() as session:
        report = load_seed(session)
        back = session.scalar(select(Plant).where(Plant.code == "rosa_spp"))
        lines = session.scalar(
            select(func.count())
            .select_from(SpeciesPlant)
            .join(Plant, Plant.id == SpeciesPlant.plant_id)
            .where(Plant.code == "rosa_spp")
        )

    assert back is None
    assert lines == 0
    assert not report.changed


def test_a_changed_plant_is_the_keepers(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
        rose = _plant(session, "rosa_spp")
        form = plants.form_of_plant(rose, "en")
        form.note = "Invented for a test."
        plants.write_plant(rose, form, "en")

    with session_scope() as session:
        load_seed(session)
        rose = _plant(session, "rosa_spp")

    assert rose.customised
    assert rose.note_i18n is not None
    assert rose.note_i18n["en"] == "Invented for a test."
    assert rose.note_i18n["cs"]


def test_changing_one_verdict_leaves_the_rest_to_the_seed(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
        dragon = _species(session, "pogona_vitticeps")
        data = _as_posted(plants.verdicts_form_of(session, dragon, "en"))
        rose = _plant(session, "rosa_spp")
        kale = _plant(session, "brassica_oleracea_sabellica")
        data[f"verdict_{rose.id}"] = "never"
        data[f"verdict_{kale.id}"] = ""
        changed = plants.save_verdicts(
            session, dragon, plants.parse_verdicts_form(data, plants.every(session)), "en"
        )
        assert changed == 2

    with session_scope() as session:
        report = load_seed(session)
        found = _verdicts(session, "pogona_vitticeps")
        dismissed = {row.key for row in session.scalars(select(SeedDismissal))}
        rose_line = session.scalar(
            select(SpeciesPlant)
            .join(Plant, Plant.id == SpeciesPlant.plant_id)
            .where(
                Plant.code == "rosa_spp",
                SpeciesPlant.species_id == _species(session, "pogona_vitticeps").id,
            )
        )

    assert not report.changed
    assert found["rosa_spp"] is PlantVerdict.NEVER
    assert "brassica_oleracea_sabellica" not in found
    assert found["taraxacum_officinale"] is PlantVerdict.FREELY
    assert dismissed == {"pogona_vitticeps.brassica_oleracea_sabellica"}
    assert rose_line is not None
    assert rose_line.customised


def test_a_verdict_the_keeper_adds_is_their_own(seeded_session: Session) -> None:
    skink = _species(seeded_session, "tiliqua_scincoides")
    dandelion = _plant(seeded_session, "taraxacum_officinale")
    data = _as_posted(plants.verdicts_form_of(seeded_session, skink, "en"))
    data[f"verdict_{dandelion.id}"] = "freely"
    data[f"note_{dandelion.id}"] = "Invented for a test."

    plants.save_verdicts(
        seeded_session, skink, plants.parse_verdicts_form(data, plants.every(seeded_session)), "en"
    )

    line = seeded_session.scalar(
        select(SpeciesPlant).where(
            SpeciesPlant.species_id == skink.id, SpeciesPlant.plant_id == dandelion.id
        )
    )
    assert line is not None
    assert line.source is RecordSource.OWN
    assert line.note_i18n == {"en": "Invented for a test."}
    # One verdict does not close the list: the skink is still offered every
    # plant that is not poisonous, and never one that is.
    menu = diet.menu_for(seeded_session, skink)
    offered = {plant.code for plant in plants.for_feeding(seeded_session, skink, menu.groups)}
    assert "taraxacum_officinale" in offered
    assert "valerianella_locusta" in offered
    assert "ranunculus_spp" not in offered


def test_the_verdicts_form_refuses_what_it_cannot_store(seeded_session: Session) -> None:
    rose = _plant(seeded_session, "rosa_spp")
    every = plants.every(seeded_session)

    unknown = plants.parse_verdicts_form({f"verdict_{rose.id}": "sometimes"}, every)
    orphan = plants.parse_verdicts_form({f"note_{rose.id}": "A note."}, every)
    long_note = plants.parse_verdicts_form(
        {f"verdict_{rose.id}": "never", f"note_{rose.id}": "x" * (diet.MAX_NOTE + 1)}, every
    )

    assert unknown.errors == {rose.id: gettext(plants.ERROR_NOT_A_VERDICT)}
    assert list(orphan.errors) == [rose.id]
    assert list(long_note.errors) == [rose.id]


@pytest.mark.parametrize(
    ("data", "field"),
    [
        ({"name_en": "Beech", "food_group": "greens"}, "code"),
        ({"code": "Fagus Sylvatica", "name_en": "Beech", "food_group": "greens"}, "code"),
        ({"code": "fagus_sylvatica", "food_group": "greens"}, "name_cs"),
        ({"code": "fagus_sylvatica", "name_en": "Beech"}, "food_group"),
        ({"code": "fagus_sylvatica", "name_en": "Beech", "food_group": "rodent"}, "food_group"),
        (
            {
                "code": "fagus_sylvatica",
                "name_en": "Beech",
                "food_group": "greens",
                "latin": "F" * 97,
            },
            "latin",
        ),
        (
            {
                "code": "fagus_sylvatica",
                "name_en": "Beech",
                "food_group": "greens",
                "note": "x" * 301,
            },
            "note",
        ),
    ],
)
def test_the_plant_form_refuses_what_it_cannot_store(data: dict[str, str], field: str) -> None:
    assert field in plants.parse_plant_form(data).errors


def test_the_plant_form_reads_what_it_can(seeded_session: Session) -> None:
    form = plants.parse_plant_form(
        {
            "code": "fagus_sylvatica",
            "name_en": "Beech",
            "name_cs": "Buk lesní",
            "latin": "Fagus sylvatica",
            "food_group": "greens",
            "toxic": "1",
            "parts": "leaves",
            "sources_text": "A book\nA site | https://example.org/beech",
        }
    )

    assert form.valid
    assert form.toxic
    assert form.food_group is FoodGroup.GREENS
    assert form.sources == [
        {"title": "A book"},
        {"title": "A site", "url": "https://example.org/beech"},
    ]


def test_the_plants_can_be_taken_back_out_of_the_schema(isolated_database: Path) -> None:
    upgrade_to_head()
    engine = get_engine()

    command.downgrade(build_config(engine), "0008")
    with engine.connect() as connection:
        gone = connection.execute(
            text("SELECT count(*) FROM sqlite_master WHERE name IN ('plant', 'species_plant')")
        ).scalar_one()
    upgrade_to_head()
    with engine.connect() as connection:
        back = connection.execute(
            text("SELECT count(*) FROM sqlite_master WHERE name IN ('plant', 'species_plant')")
        ).scalar_one()

    assert gone == 0
    assert back == 2


def _as_posted(form: plants.VerdictsForm) -> dict[str, str]:
    """Turn a filled verdicts form back into what the browser would post."""
    data: dict[str, str] = {}
    for line in form.lines:
        data[f"verdict_{line.plant.id}"] = line.verdict.value if line.verdict else ""
        data[f"note_{line.plant.id}"] = line.note
    return data
