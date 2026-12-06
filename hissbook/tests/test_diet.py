"""What a species eats, and what a feed may therefore say it ate.

The tests use the shipped diet, because the point of it is that the shipped
diet keeps a mouse off a tortoise's menu - and a test against a synthetic diet
could pass while the real one offered pinkies.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import diet
from app import species as catalogue
from app.db import session_scope
from app.enums import (
    ColonyKind,
    DietRole,
    EventType,
    FeederKind,
    FoodGroup,
    PreyState,
    RecordSource,
)
from app.events import REASON_COUNT, REASON_DIET, REASON_FEEDER, EventError, validate_payload
from app.i18n import gettext
from app.migrate import upgrade_to_head
from app.models import (
    ClimateTarget,
    Colony,
    FeederItem,
    FeederSpecies,
    HousingRule,
    SeedDismissal,
    Species,
    SpeciesDiet,
)
from app.seeding import SEED_DIR, load_seed


def _species(session: Session, code: str) -> Species:
    found = session.scalar(select(Species).where(Species.code == code))
    assert found is not None
    return found


def _item(session: Session, feeder_code: str, size_code: str) -> FeederItem:
    feeder = session.scalar(select(FeederSpecies).where(FeederSpecies.code == feeder_code))
    assert feeder is not None
    item = session.scalar(
        select(FeederItem).where(
            FeederItem.species_id == feeder.id, FeederItem.size_code == size_code
        )
    )
    assert item is not None
    return item


def _own_species(session: Session, code: str = "own_gecko", prefix: str = "OG") -> Species:
    species = Species(
        code=code,
        name_i18n={"en": "A gecko of our own"},
        latin="Gekko proprius",
        uid_prefix=prefix,
        feed_interval_juvenile_days=3,
        feed_interval_adult_days=7,
    )
    session.add(species)
    session.flush()
    return species


def _feed(session: Session, code: str, **given: Any) -> dict[str, Any]:  # noqa: ANN401
    prepared = diet.prepare_feed(session, _species(session, code), given)
    return validate_payload(EventType.FEED, prepared)


def test_every_shipped_species_has_a_staple(seeded_session: Session) -> None:
    for species in seeded_session.scalars(select(Species)):
        roles = {line.role for line in diet.diet_of(seeded_session, species)}
        assert DietRole.STAPLE in roles, species.code


def test_every_shipped_note_fits_the_form(seeded_session: Session) -> None:
    """A note longer than the form takes would stop the menu being saved unchanged."""
    for line in seeded_session.scalars(select(SpeciesDiet)):
        for text in (line.note_i18n or {}).values():
            assert len(text) <= diet.MAX_NOTE, text


def test_a_tortoise_is_not_offered_a_mouse(seeded_session: Session) -> None:
    menu = diet.menu_for(seeded_session, _species(seeded_session, "testudo_hermanni"))

    assert FoodGroup.RODENT not in menu.groups
    assert FoodGroup.GREENS in menu.groups
    assert menu.default is FoodGroup.GREENS
    assert menu.feeders == []
    assert not menu.prey
    assert not menu.insects
    assert not menu.counted


def test_a_ball_python_is_offered_rodents_and_only_the_rodent_feeders(
    seeded_session: Session,
) -> None:
    menu = diet.menu_for(seeded_session, _species(seeded_session, "python_regius"))

    assert menu.groups == {FoodGroup.RODENT}
    # Nothing is kept yet, so every rodent is offered, and nothing else.
    assert {choice.species.code for choice in menu.feeders} == {
        "mastomys_natalensis",
        "mus_musculus",
        "oryctolagus_cuniculus",
        "rattus_norvegicus",
    }
    assert menu.prey
    assert not menu.insects
    assert menu.most == 20


def test_a_bearded_dragon_is_offered_insects_and_salad_staples_first(
    seeded_session: Session,
) -> None:
    menu = diet.menu_for(seeded_session, _species(seeded_session, "pogona_vitticeps"))

    roles = [offer.role for offer in menu.offers]
    assert roles == sorted(roles, key=list(DietRole).index)
    assert menu.insects
    assert menu.most == 200
    offered = {choice.species.food_group for choice in menu.feeders}
    assert offered <= menu.groups
    assert {"blaptica_dubia", "cricket", "acheta_domesticus"} <= {
        choice.species.code for choice in menu.feeders
    }


def test_once_a_feeder_is_kept_the_form_offers_what_is_kept(seeded_session: Session) -> None:
    dubia = seeded_session.scalar(
        select(FeederSpecies).where(FeederSpecies.code == "blaptica_dubia")
    )
    assert dubia is not None
    seeded_session.add(
        Colony(name="Roach bin", kind=ColonyKind.ROACH, species_id=dubia.id, active=True)
    )
    seeded_session.flush()

    dragon = diet.menu_for(seeded_session, _species(seeded_session, "pogona_vitticeps"))
    python = diet.menu_for(seeded_session, _species(seeded_session, "python_regius"))

    assert [choice.species.code for choice in dragon.feeders] == ["blaptica_dubia"]
    # A snake's rodents are not kept, so it is still offered all of them.
    assert len(python.feeders) == 4


def test_never_is_left_off_the_menu(seeded_session: Session) -> None:
    menu = diet.menu_for(seeded_session, _species(seeded_session, "eublepharis_macularius"))

    assert FoodGroup.GREENS not in menu.groups


def test_a_species_nobody_has_written_a_diet_for_is_offered_everything(
    seeded_session: Session,
) -> None:
    menu = diet.menu_for(seeded_session, _own_species(seeded_session))

    assert menu.groups == set(FoodGroup)
    assert menu.default is None
    assert not menu.known
    # Every feeder that has a size to name; the silkworm has none written down.
    assert len(menu.feeders) == seeded_session.scalar(
        select(func.count(func.distinct(FeederItem.species_id)))
    )


def test_one_tap_records_the_staple_and_assumes_no_prey_state(seeded_session: Session) -> None:
    assert _feed(seeded_session, "python_regius", accepted="true") == {
        "accepted": True,
        "food_group": "rodent",
        "count": 1,
    }


@pytest.mark.parametrize("usual", list(PreyState))
def test_one_tap_offers_whole_prey_the_usual_way(seeded_session: Session, usual: PreyState) -> None:
    prepared = diet.prepare_feed(
        seeded_session, _species(seeded_session, "python_regius"), {"accepted": "true"}, usual=usual
    )

    assert prepared["prey_state"] == usual.value


def test_a_prey_state_given_beats_the_usual_one(seeded_session: Session) -> None:
    prepared = diet.prepare_feed(
        seeded_session,
        _species(seeded_session, "python_regius"),
        {"accepted": "true", "prey_state": "frozen_thawed"},
        usual=PreyState.LIVE,
    )

    assert prepared["prey_state"] == "frozen_thawed"


@pytest.mark.parametrize(
    "code",
    [
        "python_regius",
        "pantherophis_guttatus",
        "lampropeltis_californiae",
        "boa_constrictor_imperator",
    ],
)
def test_a_snake_care_sheet_does_not_say_thawed_only(seeded_session: Session, code: str) -> None:
    """Every source read offers pre-killed prey alongside thawed, never thawed alone."""
    care = _species(seeded_session, code).care_i18n
    assert care is not None

    assert "usmrcen" in care["cs"]["diet"] + care["cs"]["health"]
    assert "killed" in care["en"]["diet"] + care["en"]["health"]


def test_a_salad_takes_no_usual_prey_state(seeded_session: Session) -> None:
    prepared = diet.prepare_feed(
        seeded_session,
        _species(seeded_session, "testudo_hermanni"),
        {"accepted": "true"},
        usual=PreyState.LIVE,
    )

    assert "prey_state" not in prepared


def test_a_salad_carries_no_count_and_no_prey_state_but_keeps_its_calcium(
    seeded_session: Session,
) -> None:
    payload = _feed(
        seeded_session,
        "testudo_hermanni",
        food_group="greens",
        count="3",
        prey_state="live",
        dusted=["calcium"],
    )

    assert payload == {"accepted": True, "food_group": "greens", "dusted": ["calcium"]}


def test_insects_are_counted_in_dozens_and_may_be_dusted(seeded_session: Session) -> None:
    payload = _feed(
        seeded_session,
        "pogona_vitticeps",
        food_group="insect_hard",
        count="60",
        prey_state="live",
        dusted=["calcium", "calcium", "d3"],
    )

    assert payload == {
        "accepted": True,
        "food_group": "insect_hard",
        "count": 60,
        "dusted": ["calcium", "d3"],
    }


@pytest.mark.parametrize(
    ("code", "group", "count"),
    [
        ("python_regius", "rodent", "21"),
        ("pogona_vitticeps", "insect_hard", "201"),
        ("pogona_vitticeps", "insect_hard", "0"),
        ("python_regius", "rodent", "many"),
    ],
)
def test_a_count_no_feeding_can_be_is_refused(
    seeded_session: Session, code: str, group: str, count: str
) -> None:
    with pytest.raises(EventError) as refused:
        diet.prepare_feed(
            seeded_session, _species(seeded_session, code), {"food_group": group, "count": count}
        )

    assert refused.value.reason == REASON_COUNT


@pytest.mark.parametrize(
    ("code", "group"),
    [
        # Not on a tortoise's menu at all.
        ("testudo_hermanni", "rodent"),
        # On a leopard gecko's, as never.
        ("eublepharis_macularius", "greens"),
        # Not a group anyone knows.
        ("python_regius", "cake"),
    ],
)
def test_a_feed_the_diet_rules_out_is_refused(
    seeded_session: Session, code: str, group: str
) -> None:
    with pytest.raises(EventError) as refused:
        diet.prepare_feed(seeded_session, _species(seeded_session, code), {"food_group": group})

    assert refused.value.reason == REASON_DIET


def test_a_size_decides_the_group(seeded_session: Session) -> None:
    item = _item(seeded_session, "mastomys_natalensis", "fuzzy")

    payload = _feed(seeded_session, "python_regius", feeder_item_id=str(item.id), count="2")

    assert payload["food_group"] == "rodent"
    assert payload["feeder_item_id"] == item.id
    assert payload["count"] == 2


def test_a_size_that_is_not_of_the_group_named_is_refused(seeded_session: Session) -> None:
    item = _item(seeded_session, "blaptica_dubia", "l")
    lizard = _species(seeded_session, "pogona_vitticeps")

    with pytest.raises(EventError) as refused:
        diet.prepare_feed(
            seeded_session, lizard, {"food_group": "greens", "feeder_item_id": str(item.id)}
        )

    assert refused.value.reason == REASON_FEEDER


def test_a_size_a_species_does_not_eat_is_refused(seeded_session: Session) -> None:
    item = _item(seeded_session, "mastomys_natalensis", "pinky")
    tortoise = _species(seeded_session, "testudo_hermanni")

    with pytest.raises(EventError) as refused:
        diet.prepare_feed(seeded_session, tortoise, {"feeder_item_id": str(item.id)})

    assert refused.value.reason == REASON_DIET


@pytest.mark.parametrize("raw", ["999999", "abc"])
def test_a_size_that_does_not_exist_is_refused(seeded_session: Session, raw: str) -> None:
    with pytest.raises(EventError) as refused:
        diet.prepare_feed(
            seeded_session, _species(seeded_session, "python_regius"), {"feeder_item_id": raw}
        )

    assert refused.value.reason == REASON_FEEDER


def test_a_feeder_nobody_has_placed_is_only_offered_where_no_diet_is_written(
    seeded_session: Session,
) -> None:
    feeder = FeederSpecies(
        code="mystery_worm", kind=FeederKind.ROACH, name_i18n={"en": "Mystery worm"}
    )
    seeded_session.add(feeder)
    seeded_session.flush()
    item = FeederItem(species_id=feeder.id, size_code="m", name_i18n={"en": "M"})
    seeded_session.add(item)
    seeded_session.flush()
    own = _own_species(seeded_session)

    python_menu = diet.menu_for(seeded_session, _species(seeded_session, "python_regius"))
    own_menu = diet.menu_for(seeded_session, own)

    assert "mystery_worm" not in {choice.species.code for choice in python_menu.feeders}
    assert "mystery_worm" in {choice.species.code for choice in own_menu.feeders}
    with pytest.raises(EventError) as refused:
        diet.prepare_feed(
            seeded_session,
            _species(seeded_session, "python_regius"),
            {"feeder_item_id": str(item.id)},
        )
    assert refused.value.reason == REASON_FEEDER
    assert diet.prepare_feed(seeded_session, own, {"feeder_item_id": str(item.id)}) == {
        "feeder_item_id": str(item.id)
    }


def test_where_a_feed_came_from_is_never_taken_from_the_form(seeded_session: Session) -> None:
    payload = _feed(seeded_session, "python_regius", colony_id="3", litter_id="7")

    assert "colony_id" not in payload
    assert "litter_id" not in payload


def test_a_feed_for_a_species_with_no_diet_is_stored_as_given(seeded_session: Session) -> None:
    own = _own_species(seeded_session)

    prepared = diet.prepare_feed(seeded_session, own, {"accepted": "true", "count": "2"})

    assert validate_payload(EventType.FEED, prepared) == {"accepted": True, "count": 2}


def test_changing_one_line_leaves_the_rest_to_the_seed(seeded_session: Session) -> None:
    dragon = _species(seeded_session, "pogona_vitticeps")
    form = diet.form_of(seeded_session, dragon, "en")
    data = _as_posted(form)
    data["role_fruit"] = "occasional"

    changed = diet.save_diet(seeded_session, dragon, diet.parse_diet_form(data), "en")

    lines = {line.food_group: line for line in diet.diet_of(seeded_session, dragon)}
    assert changed == 1
    assert lines[FoodGroup.FRUIT].role is DietRole.OCCASIONAL
    assert lines[FoodGroup.FRUIT].customised
    assert not lines[FoodGroup.GREENS].customised


def test_a_line_the_keeper_changed_survives_the_seed(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
        dragon = _species(session, "pogona_vitticeps")
        data = _as_posted(diet.form_of(session, dragon, "en"))
        data["role_fruit"] = "never"
        diet.save_diet(session, dragon, diet.parse_diet_form(data), "en")

    with session_scope() as session:
        report = load_seed(session)
        line = session.scalar(
            select(SpeciesDiet)
            .where(SpeciesDiet.food_group == FoodGroup.FRUIT)
            .join(Species)
            .where(Species.code == "pogona_vitticeps")
        )

    assert not report.changed
    assert line is not None
    assert line.role is DietRole.NEVER


def test_a_line_taken_off_stays_off(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
        snake = _species(session, "pantherophis_guttatus")
        data = _as_posted(diet.form_of(session, snake, "en"))
        data["role_egg"] = ""
        data["note_egg"] = ""
        diet.save_diet(session, snake, diet.parse_diet_form(data), "en")

    with session_scope() as session:
        report = load_seed(session)
        snake = _species(session, "pantherophis_guttatus")
        groups = {line.food_group for line in diet.diet_of(session, snake)}

    assert FoodGroup.EGG not in groups
    assert report.diet_added == 0


def test_a_line_added_by_the_keeper_is_theirs(seeded_session: Session) -> None:
    python = _species(seeded_session, "python_regius")
    data = _as_posted(diet.form_of(seeded_session, python, "en"))
    data["role_bird"] = "treat"
    data["note_bird"] = "Quail chicks, now and then."

    diet.save_diet(seeded_session, python, diet.parse_diet_form(data), "en")

    line = next(
        line for line in diet.diet_of(seeded_session, python) if line.food_group is FoodGroup.BIRD
    )
    assert line.source is RecordSource.OWN
    assert line.note_i18n == {"en": "Quail chicks, now and then."}
    assert FoodGroup.BIRD in diet.menu_for(seeded_session, python).groups


def test_a_note_is_changed_in_one_language_only(seeded_session: Session) -> None:
    python = _species(seeded_session, "python_regius")
    data = _as_posted(diet.form_of(seeded_session, python, "cs"))
    data["note_rodent"] = "Rozmražené myši."

    diet.save_diet(seeded_session, python, diet.parse_diet_form(data), "cs")

    line = diet.diet_of(seeded_session, python)[0]
    assert line.note_i18n is not None
    assert line.note_i18n["cs"] == "Rozmražené myši."
    assert line.note_i18n["en"].startswith("Pre-killed or thawed mice")


def test_saving_the_form_unchanged_changes_nothing(seeded_session: Session) -> None:
    dragon = _species(seeded_session, "pogona_vitticeps")
    data = _as_posted(diet.form_of(seeded_session, dragon, "en"))

    assert diet.save_diet(seeded_session, dragon, diet.parse_diet_form(data), "en") == 0
    assert not any(line.customised for line in diet.diet_of(seeded_session, dragon))


@pytest.mark.parametrize(
    ("data", "error"),
    [
        ({"note_fruit": "Figs."}, diet.ERROR_NOTE_WITHOUT_ROLE),
        ({"role_fruit": "sometimes"}, diet.ERROR_NOT_A_ROLE),
        ({"role_fruit": "treat", "note_fruit": "x" * 301}, diet.ERROR_NOTE_TOO_LONG),
    ],
)
def test_the_diet_form_refuses_what_it_cannot_store(data: dict[str, str], error: str) -> None:
    form = diet.parse_diet_form(data)

    assert form.errors == {FoodGroup.FRUIT: gettext(error)}


def test_a_shipped_species_taken_away_stays_away(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
        assert catalogue.delete(session, _species(session, "testudo_graeca"))

    with session_scope() as session:
        report = load_seed(session)
        back = session.scalar(select(Species).where(Species.code == "testudo_graeca"))
        dismissed = session.scalar(select(func.count()).select_from(SeedDismissal))

    assert back is None
    assert not report.changed
    assert dismissed == 1


def test_a_species_taken_away_takes_its_housing_climate_and_diet_with_it(
    seeded_session: Session,
) -> None:
    tortoise = _species(seeded_session, "testudo_graeca")
    species_id = tortoise.id

    assert catalogue.delete(seeded_session, tortoise)

    for model in (SpeciesDiet, HousingRule, ClimateTarget):
        left = seeded_session.scalar(
            select(func.count()).select_from(model).where(model.species_id == species_id)
        )
        assert left == 0, model.__name__


def test_an_own_species_taken_away_leaves_nothing_behind(seeded_session: Session) -> None:
    own = _own_species(seeded_session)

    assert catalogue.delete(seeded_session, own)
    assert seeded_session.scalar(select(func.count()).select_from(SeedDismissal)) == 0


def test_a_shipped_feeder_taken_away_stays_away(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
        cricket = session.scalar(select(FeederSpecies).where(FeederSpecies.code == "cricket"))
        assert cricket is not None
        assert catalogue.delete_feeder(session, cricket)

    with session_scope() as session:
        report = load_seed(session)
        back = session.scalar(select(FeederSpecies).where(FeederSpecies.code == "cricket"))

    assert back is None
    assert not report.changed


def test_a_shipped_species_waits_while_a_keeper_holds_its_prefix(
    isolated_database: Path, tmp_path: Path
) -> None:
    """A new edition of the seed must not stop the add-on starting."""
    upgrade_to_head()
    directory = tmp_path / "seed"
    directory.mkdir()
    for name in SEED_DIR.glob("*.yaml"):
        (directory / name.name).write_text(name.read_text(encoding="utf-8"), encoding="utf-8")
    shipped = yaml.safe_load((directory / "species.yaml").read_text(encoding="utf-8"))
    newcomer = {**shipped[0], "code": "newcomer", "uid_prefix": "NEW"}
    (directory / "species.yaml").write_text(
        yaml.safe_dump([*shipped, newcomer], allow_unicode=True), encoding="utf-8"
    )
    diets = yaml.safe_load((directory / "species_diet.yaml").read_text(encoding="utf-8"))
    diets["newcomer"] = [{"group": "rodent", "role": "staple"}]
    (directory / "species_diet.yaml").write_text(
        yaml.safe_dump(diets, allow_unicode=True), encoding="utf-8"
    )

    with session_scope() as session:
        load_seed(session)
        _own_species(session, code="mine", prefix="NEW")
    with session_scope() as session:
        load_seed(session, directory)
        newcomer_row = session.scalar(select(Species).where(Species.code == "newcomer"))
        mine = session.scalar(select(Species).where(Species.code == "mine"))

    assert newcomer_row is None
    assert mine is not None
    assert mine.source is RecordSource.OWN


def _as_posted(form: diet.DietForm) -> dict[str, str]:
    """Turn a filled diet form back into what the browser would post."""
    data: dict[str, str] = {}
    for line in form.lines:
        data[f"role_{line.group.value}"] = line.role.value if line.role else ""
        data[f"note_{line.group.value}"] = line.note
    return data
