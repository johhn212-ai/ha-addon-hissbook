"""What the floor of a box is covered with, and what each species makes of it.

The domain half runs against the shipped catalogue, because the point of it is
that a ball python's tub of sand is called out - and a synthetic catalogue could
pass while the shipped one said nothing. The places and animals are invented.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app import places, substrates
from app.db import get_engine, session_scope
from app.diet import MAX_NOTE
from app.enums import EnclosureKind, MaintenanceKind, RecordSource, SubstrateRating
from app.i18n import gettext
from app.migrate import build_config, upgrade_to_head
from app.models import (
    Animal,
    Enclosure,
    MaintenanceItem,
    SeedDismissal,
    Species,
    SpeciesSubstrate,
    Substrate,
)
from app.seeding import load_seed


def _species(session: Session, code: str) -> Species:
    found = session.scalar(select(Species).where(Species.code == code))
    assert found is not None
    return found


def _substrate(session: Session, code: str) -> Substrate:
    found = session.scalar(select(Substrate).where(Substrate.code == code))
    assert found is not None
    return found


def _place(session: Session, *codes: str) -> Enclosure:
    """A terrarium with one invented animal of each species named."""
    place = Enclosure(name="Terrarium 1", kind=EnclosureKind.TERRARIUM)
    session.add(place)
    session.flush()
    for number, code in enumerate(codes, start=1):
        session.add(
            Animal(
                uid=f"T-{number:04d}",
                name="Test",
                species_id=_species(session, code).id,
                enclosure_id=place.id,
            )
        )
    session.flush()
    return place


def _part(session: Session, place: Enclosure, code: str) -> MaintenanceItem:
    return places.save_part(
        session,
        place,
        {"kind": "substrate", "substrate_id": str(_substrate(session, code).id)},
    )


def test_the_catalogue_ships_with_cedar_and_pine_wrong_for_everything(
    seeded_session: Session,
) -> None:
    ratings = {
        substrate.code: substrate.default_rating for substrate in substrates.every(seeded_session)
    }

    assert ratings["cedar"] is SubstrateRating.NEVER
    assert ratings["pine_shavings"] is SubstrateRating.NEVER
    assert {code for code, rating in ratings.items() if rating is not None} == {
        "cedar",
        "pine_shavings",
    }


def test_every_shipped_note_fits_the_form(seeded_session: Session) -> None:
    notes = [line.note_i18n for line in seeded_session.scalars(select(SpeciesSubstrate))]
    notes += [substrate.note_i18n for substrate in seeded_session.scalars(select(Substrate))]
    for note in notes:
        for value in (note or {}).values():
            assert len(value) <= MAX_NOTE, value


def test_a_ball_python_is_best_kept_on_what_the_sources_name(seeded_session: Session) -> None:
    found = substrates.verdicts(seeded_session, _species(seeded_session, "python_regius"))
    by_code = {verdict.substrate.code: verdict for verdict in found}

    assert by_code["coco_chips"].rating is SubstrateRating.RECOMMENDED
    assert by_code["sand"].rating is SubstrateRating.NEVER
    assert by_code["cedar"].rating is SubstrateRating.NEVER
    assert by_code["cedar"].general
    assert not by_code["sand"].general
    ratings = [verdict.rating for verdict in found]
    assert ratings == sorted(ratings, key=list(SubstrateRating).index)  # type: ignore[arg-type]


def test_a_substrate_nobody_corroborated_is_not_rated(seeded_session: Session) -> None:
    """Coconut husk chips for a bearded dragon: one source, so no verdict."""
    dragon = _species(seeded_session, "pogona_vitticeps")

    verdict = substrates.verdict_on(
        seeded_session, dragon.id, _substrate(seeded_session, "coco_chips")
    )

    assert verdict.rating is None


def test_a_place_says_when_its_substrate_is_wrong_for_who_lives_there(
    seeded_session: Session,
) -> None:
    place = _place(seeded_session, "python_regius")
    sand = _part(seeded_session, place, "sand")
    pine = _part(seeded_session, place, "pine_shavings")
    _part(seeded_session, place, "aspen")

    found = substrates.clashes(seeded_session, place.id)

    assert set(found) == {sand.id, pine.id}
    assert found[sand.id][0].species.code == "python_regius"
    assert found[sand.id][0].note_i18n is not None


def test_a_place_nobody_lives_in_is_not_judged(seeded_session: Session) -> None:
    place = _place(seeded_session)
    _part(seeded_session, place, "cedar")

    assert substrates.clashes(seeded_session, place.id) == {}


def test_a_substrate_not_rated_for_the_occupant_is_not_called_wrong(
    seeded_session: Session,
) -> None:
    place = _place(seeded_session, "testudo_hermanni")
    _part(seeded_session, place, "coco_chips")

    assert substrates.clashes(seeded_session, place.id) == {}


def test_the_part_form_offers_the_worst_verdict_among_the_occupants(
    seeded_session: Session,
) -> None:
    place = _place(seeded_session, "python_regius", "pogona_vitticeps")

    worst = {
        choice.substrate.code: choice.worst
        for choice in substrates.choices_for(seeded_session, place.id)
    }

    # Sand is usable for the dragon and never for the python.
    assert worst["sand"] is SubstrateRating.NEVER
    assert worst["cedar"] is SubstrateRating.NEVER
    # Coco chips are recommended for the python and not rated for the dragon.
    assert worst["coco_chips"] is SubstrateRating.RECOMMENDED


def test_the_part_form_puts_the_best_first_and_the_wrong_last(seeded_session: Session) -> None:
    place = _place(seeded_session, "python_regius")

    offered = [choice.worst for choice in substrates.choices_for(seeded_session, place.id)]
    rank = {SubstrateRating.RECOMMENDED: 0, SubstrateRating.USABLE: 1, None: 2}
    order = [rank.get(worst, 3) for worst in offered]

    assert offered[0] is SubstrateRating.RECOMMENDED
    assert offered[-1] is SubstrateRating.NEVER
    assert order == sorted(order)


def test_only_a_substrate_part_is_made_of_a_substrate(seeded_session: Session) -> None:
    place = _place(seeded_session, "python_regius")
    cedar = _substrate(seeded_session, "cedar")

    lamp = places.save_part(seeded_session, place, {"kind": "lamp", "substrate_id": str(cedar.id)})

    assert lamp.substrate_id is None
    assert lamp.kind is MaintenanceKind.LAMP


@pytest.mark.parametrize("raw", ["99999", "cedar", "-1"])
def test_a_substrate_the_catalogue_does_not_have_is_refused(
    seeded_session: Session, raw: str
) -> None:
    place = _place(seeded_session)

    with pytest.raises(places.PlaceError) as refused:
        places.save_part(seeded_session, place, {"kind": "substrate", "substrate_id": raw})

    assert refused.value.reason == places.REASON_SUBSTRATE


def test_a_substrate_in_use_cannot_be_taken_away(seeded_session: Session) -> None:
    place = _place(seeded_session)
    _part(seeded_session, place, "aspen")

    assert not substrates.delete(seeded_session, _substrate(seeded_session, "aspen"))


def test_a_shipped_substrate_taken_away_stays_away(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
        assert substrates.delete(session, _substrate(session, "moss"))

    with session_scope() as session:
        report = load_seed(session)
        back = session.scalar(select(Substrate).where(Substrate.code == "moss"))

    assert back is None
    assert not report.changed


def test_changing_one_rating_leaves_the_rest_to_the_seed(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
        python = _species(session, "python_regius")
        form = substrates.ratings_form_of(session, python, "en")
        data = _as_posted(form)
        moss = _substrate(session, "moss")
        aspen = _substrate(session, "aspen")
        data[f"rating_{moss.id}"] = "recommended"
        data[f"rating_{aspen.id}"] = ""
        changed = substrates.save_ratings(
            session, python, substrates.parse_ratings_form(data, substrates.every(session)), "en"
        )
        assert changed == 2

    with session_scope() as session:
        report = load_seed(session)
        python = _species(session, "python_regius")
        found = {
            verdict.substrate.code: verdict for verdict in substrates.verdicts(session, python)
        }
        dismissed = {row.key for row in session.scalars(select(SeedDismissal))}

    assert not report.changed
    assert found["moss"].rating is SubstrateRating.RECOMMENDED
    assert "aspen" not in found
    assert found["coco_chips"].rating is SubstrateRating.RECOMMENDED
    assert dismissed == {"python_regius.aspen"}


def test_a_rating_of_its_own_overrides_the_substrates(seeded_session: Session) -> None:
    python = _species(seeded_session, "python_regius")
    cedar = _substrate(seeded_session, "cedar")
    data = _as_posted(substrates.ratings_form_of(seeded_session, python, "en"))
    data[f"rating_{cedar.id}"] = "usable"
    data[f"note_{cedar.id}"] = "Invented for a test."

    substrates.save_ratings(
        seeded_session,
        python,
        substrates.parse_ratings_form(data, substrates.every(seeded_session)),
        "en",
    )

    verdict = substrates.verdict_on(seeded_session, python.id, cedar)
    assert verdict.rating is SubstrateRating.USABLE
    assert not verdict.general
    line = seeded_session.scalar(
        select(SpeciesSubstrate).where(
            SpeciesSubstrate.species_id == python.id, SpeciesSubstrate.substrate_id == cedar.id
        )
    )
    assert line is not None
    assert line.source is RecordSource.OWN


def test_the_ratings_form_refuses_what_it_cannot_store(seeded_session: Session) -> None:
    moss = _substrate(seeded_session, "moss")
    every = substrates.every(seeded_session)

    unknown = substrates.parse_ratings_form({f"rating_{moss.id}": "sometimes"}, every)
    orphan = substrates.parse_ratings_form({f"note_{moss.id}": "A note."}, every)

    assert unknown.errors == {moss.id: gettext(substrates.ERROR_NOT_A_RATING)}
    assert list(orphan.errors) == [moss.id]


@pytest.mark.parametrize(
    ("data", "field"),
    [
        ({"name_en": "Beech chips"}, "code"),
        ({"code": "Beech Chips", "name_en": "Beech chips"}, "code"),
        ({"code": "beech_chips"}, "name_cs"),
        ({"code": "beech_chips", "name_en": "Beech", "default_rating": "maybe"}, "default_rating"),
    ],
)
def test_the_substrate_form_refuses_what_it_cannot_store(data: dict[str, str], field: str) -> None:
    assert field in substrates.parse_substrate_form(data).errors


def test_the_substrate_of_a_part_can_be_taken_back_out_of_the_schema(
    isolated_database: Path,
) -> None:
    """The downgrade rebuilds the table the column was added to, checks and all."""
    upgrade_to_head()
    engine = get_engine()

    command.downgrade(build_config(engine), "0007")
    with engine.connect() as connection:
        columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(maintenance_item)"))
        }
        schema = connection.execute(
            text("SELECT sql FROM sqlite_master WHERE name = 'maintenance_item'")
        ).scalar_one()
    upgrade_to_head()
    with session_scope() as session:
        tables = session.execute(
            text("SELECT count(*) FROM sqlite_master WHERE name = 'species_substrate'")
        ).scalar_one()

    assert "substrate_id" not in columns
    assert "ck_maintenance_item_single_place" in schema
    assert tables == 1


def _as_posted(form: substrates.RatingsForm) -> dict[str, str]:
    """Turn a filled ratings form back into what the browser would post."""
    data: dict[str, str] = {}
    for line in form.lines:
        data[f"rating_{line.substrate.id}"] = line.rating.value if line.rating else ""
        data[f"note_{line.substrate.id}"] = line.note
    return data
