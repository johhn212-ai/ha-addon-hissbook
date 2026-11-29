"""Moving an animal, and judging the place it is moving to.

The rule engine is the part worth testing hard, because it is the part that
will be wrong in a way nobody notices: a rule that answers "not known" for the
whole collection looks exactly like a rule that is satisfied.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import placement
from app.enums import EnclosureKind, EventType, PlacementReason
from app.models import Animal, Enclosure, Event, HousingRule, Placement, Rack, RackColumn, Species

NOW = datetime(2026, 9, 28, 9, 0, tzinfo=UTC)


def _species(session: Session) -> Species:
    species = session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    return species


def _animal(session: Session, uid: str = "PR-0001") -> Animal:
    animal = Animal(uid=uid, species_id=_species(session).id)
    session.add(animal)
    session.flush()
    return animal


def _place(session: Session, name: str, width: int | None, depth: int | None) -> Enclosure:
    place = Enclosure(
        name=name, kind=EnclosureKind.TERRARIUM, floor_width_mm=width, floor_depth_mm=depth
    )
    session.add(place)
    session.flush()
    return place


def _weigh(session: Session, animal: Animal, grams: int, at: datetime = NOW) -> None:
    session.add(Event(animal_id=animal.id, type=EventType.WEIGHT, ts=at, payload={"grams": grams}))
    session.flush()


def _measure(session: Session, animal: Animal, mm: int, at: datetime = NOW) -> None:
    session.add(
        Event(
            animal_id=animal.id,
            type=EventType.LENGTH,
            ts=at,
            payload={"mm": mm, "measure": "total"},
        )
    )
    session.flush()


def test_the_shipped_rules_cover_every_weight_from_nothing_upwards(
    seeded_session: Session,
) -> None:
    """Bands laid end to end must leave no gap, or an animal falls through."""
    for code in ("python_regius", "pogona_vitticeps", "stigmochelys_pardalis"):
        species = seeded_session.scalar(select(Species).where(Species.code == code))
        assert species is not None
        rules = list(
            seeded_session.scalars(select(HousingRule).where(HousingRule.species_id == species.id))
        )
        assert rules, code
        edges = sorted(
            {rule.weight_from_g or 0 for rule in rules}
            | {rule.weight_to_g for rule in rules if rule.weight_to_g}
        )
        for weight in [0, *edges, (edges[-1] if edges else 0) + 10_000]:
            assert placement.rule_for(seeded_session, species.id, weight, None) is not None, (
                code,
                weight,
            )


def test_a_band_is_chosen_by_the_weight_that_was_written_down(seeded_session: Session) -> None:
    species = _species(seeded_session)

    hatchling = placement.rule_for(seeded_session, species.id, 120, None)
    grown = placement.rule_for(seeded_session, species.id, 1800, None)

    assert hatchling is not None
    assert grown is not None
    assert hatchling.code == "hatchling"
    assert grown.code == "adult"


def test_the_top_of_a_band_belongs_to_the_next_one(seeded_session: Session) -> None:
    """Otherwise 800 g is in two bands at once and which one wins is luck."""
    species = _species(seeded_session)

    at_the_edge = placement.rule_for(seeded_session, species.id, 800, None)

    assert at_the_edge is not None
    assert at_the_edge.code == "subadult"


def test_without_a_weight_or_a_length_nothing_is_claimed(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    place = _place(seeded_session, "T1", 400, 300)

    verdict = placement.judge(seeded_session, animal, place)

    assert verdict.code == placement.NO_SIZE
    assert not verdict.fits
    assert not verdict.too_small
    assert not verdict.blocks


def test_a_box_that_is_big_enough_says_so(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    _weigh(seeded_session, animal, 200)
    place = _place(seeded_session, "T1", 400, 300)

    assert placement.judge(seeded_session, animal, place).fits


def test_an_animal_that_has_outgrown_its_box_is_told_so(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    _weigh(seeded_session, animal, 1800)
    place = _place(seeded_session, "T1", 400, 300)

    verdict = placement.judge(seeded_session, animal, place)

    assert verdict.too_small
    assert verdict.need.long_mm == 1200
    assert verdict.floor.long_mm == 400


def test_a_long_narrow_box_of_the_right_area_is_still_wrong(seeded_session: Session) -> None:
    """Area alone would pass a corridor. Both sides are checked."""
    animal = _animal(seeded_session)
    _weigh(seeded_session, animal, 1800)
    place = _place(seeded_session, "T1", 3600, 200)

    verdict = placement.judge(seeded_session, animal, place)

    assert verdict.floor.area_cm2 >= verdict.need.area_cm2  # type: ignore[operator]
    assert verdict.too_small


def test_a_place_whose_floor_is_not_measured_is_not_guessed_at(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    _weigh(seeded_session, animal, 1800)
    place = _place(seeded_session, "T1", None, None)

    assert placement.judge(seeded_session, animal, place).code == placement.NO_FLOOR


def test_a_box_in_a_rack_is_measured_by_the_column_it_sits_in(seeded_session: Session) -> None:
    """A box has no floor of its own; the column it slides into is the tub."""
    rack = Rack(name="R1", shelf_count=4, shelf_pitch_mm=120, shelf_thickness_mm=18)
    seeded_session.add(rack)
    seeded_session.flush()
    seeded_session.add(
        RackColumn(rack_id=rack.id, index=1, width_mm=250, box_width_mm=234, box_depth_mm=550)
    )
    box = Enclosure(name="R1-1A", kind=EnclosureKind.RACK_BOX, rack_id=rack.id, shelf=1, column=1)
    seeded_session.add(box)
    seeded_session.flush()

    floor = placement.floor_of(seeded_session, box)

    assert floor.width_mm == 234
    assert floor.depth_mm == 550
    assert floor.long_mm == 550


def test_a_factor_rule_uses_the_length_and_says_where_it_came_from(
    seeded_session: Session,
) -> None:
    species = _species(seeded_session)
    seeded_session.add(
        HousingRule(
            species_id=species.id,
            code="perimeter",
            name_i18n={"en": "Six by three"},
            length_factor_tenths=6,
            width_factor_tenths=3,
        )
    )
    animal = _animal(seeded_session, "PR-0002")
    _measure(seeded_session, animal, 1500)
    seeded_session.flush()

    rule = placement.rule_for(seeded_session, species.id, None, 1500)

    assert rule is not None
    assert rule.code == "perimeter"
    place = _place(seeded_session, "T9", 900, 450)
    verdict = placement.judge(seeded_session, animal, place)
    assert verdict.need.long_mm == 900
    assert verdict.need.short_mm == 450
    assert verdict.need.from_length
    assert verdict.fits


def test_where_a_rule_states_both_the_more_demanding_one_is_used(
    seeded_session: Session,
) -> None:
    species = _species(seeded_session)
    seeded_session.add(
        HousingRule(
            species_id=species.id,
            code="both",
            name_i18n={"en": "Both"},
            weight_from_g=1,
            min_width_mm=400,
            min_depth_mm=300,
            length_factor_tenths=10,
            width_factor_tenths=5,
        )
    )
    animal = _animal(seeded_session, "PR-0003")
    _weigh(seeded_session, animal, 1800)
    _measure(seeded_session, animal, 1500)
    seeded_session.flush()

    verdict = placement.judge(seeded_session, animal, _place(seeded_session, "T8", 400, 300))

    assert verdict.need.long_mm == 1500
    assert verdict.too_small


def test_a_strict_rule_refuses_and_an_ordinary_one_only_warns(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    _weigh(seeded_session, animal, 1800)
    place = _place(seeded_session, "T1", 400, 300)

    gentle = placement.judge(seeded_session, animal, place)
    assert gentle.too_small
    assert not gentle.blocks

    assert gentle.rule is not None
    gentle.rule.strict = True
    seeded_session.flush()

    firm = placement.judge(seeded_session, animal, place)
    assert firm.blocks


def test_the_newest_weight_is_the_one_that_counts(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    _weigh(seeded_session, animal, 1800, NOW)
    _weigh(seeded_session, animal, 180, NOW.replace(day=27))

    assert placement.latest_weight_g(seeded_session, animal.id) == 1800


def test_a_weighing_with_a_broken_payload_is_stepped_over(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    seeded_session.add(
        Event(animal_id=animal.id, type=EventType.WEIGHT, ts=NOW, payload={"grams": None})
    )
    _weigh(seeded_session, animal, 950, NOW.replace(hour=8))

    assert placement.latest_weight_g(seeded_session, animal.id) == 950


def test_a_move_is_written_down_and_the_animal_points_at_the_new_place(
    seeded_session: Session,
) -> None:
    animal = _animal(seeded_session)
    first = _place(seeded_session, "T1", 400, 300)
    second = _place(seeded_session, "T2", 1200, 600)
    placement.move(seeded_session, animal, first, PlacementReason.ARRIVAL, at=NOW)

    placement.move(seeded_session, animal, second, PlacementReason.GROWOUT, "grew out", NOW)

    assert animal.enclosure_id == second.id
    moves = placement.history(seeded_session, animal.id)
    assert [item.enclosure_id for item in moves] == [second.id, first.id]
    assert moves[0].reason is PlacementReason.GROWOUT
    assert moves[0].note == "grew out"


def test_taking_an_animal_out_of_the_housing_is_a_move_to_nowhere(
    seeded_session: Session,
) -> None:
    """A sale is a move, and the box it left must stop pointing at it."""
    animal = _animal(seeded_session)
    place = _place(seeded_session, "T1", 400, 300)
    placement.move(seeded_session, animal, place, at=NOW)

    placement.move(seeded_session, animal, None, PlacementReason.SALE, at=NOW)

    assert animal.enclosure_id is None
    assert placement.history(seeded_session, animal.id)[0].enclosure_id is None
    assert seeded_session.scalar(select(Placement).where(Placement.enclosure_id.is_(None)))


def test_an_empty_note_is_kept_as_nothing_rather_than_as_an_empty_string(
    seeded_session: Session,
) -> None:
    animal = _animal(seeded_session)
    record = placement.move(seeded_session, animal, None, note="", at=NOW)

    assert record.note is None


def test_who_lives_here_lists_only_the_animals_that_still_exist(
    seeded_session: Session,
) -> None:
    place = _place(seeded_session, "T1", 400, 300)
    kept = _animal(seeded_session, "PR-0001")
    gone = _animal(seeded_session, "PR-0002")
    placement.move(seeded_session, kept, place, at=NOW)
    placement.move(seeded_session, gone, place, at=NOW)
    gone.deleted_at = NOW
    seeded_session.flush()

    assert [animal.uid for animal in placement.occupants(seeded_session, place.id)] == ["PR-0001"]


def test_judging_every_place_at_once_agrees_with_judging_them_one_by_one(
    seeded_session: Session,
) -> None:
    animal = _animal(seeded_session)
    _weigh(seeded_session, animal, 1800)
    places = [
        _place(seeded_session, "T1", 400, 300),
        _place(seeded_session, "T2", 1200, 600),
        _place(seeded_session, "T3", None, None),
    ]

    batch = placement.judge_all(seeded_session, animal, places)

    for place in places:
        assert batch[place.id].code == placement.judge(seeded_session, animal, place).code
    assert batch[places[0].id].too_small
    assert batch[places[1].id].fits
    assert batch[places[2].id].code == placement.NO_FLOOR


def test_an_animal_grows_out_of_its_box_without_anybody_moving_it(
    seeded_session: Session,
) -> None:
    """Which is why the overview asks, rather than the move form."""
    animal = _animal(seeded_session)
    small = _place(seeded_session, "T1", 400, 300)
    placement.move(seeded_session, animal, small, at=NOW)
    _weigh(seeded_session, animal, 120)

    assert placement.outgrown(seeded_session) == []

    _weigh(seeded_session, animal, 1800, NOW.replace(hour=10))

    grown = placement.outgrown(seeded_session)
    assert len(grown) == 1
    assert grown[0].animal.uid == animal.uid
    assert grown[0].enclosure.name == "T1"


def test_a_deleted_animal_is_not_reported_as_outgrowing_anything(
    seeded_session: Session,
) -> None:
    animal = _animal(seeded_session)
    placement.move(seeded_session, animal, _place(seeded_session, "T1", 400, 300), at=NOW)
    _weigh(seeded_session, animal, 1800)
    animal.deleted_at = NOW
    seeded_session.flush()

    assert placement.outgrown(seeded_session) == []


@pytest.mark.parametrize(
    ("weight", "expected"),
    [(0, "hatchling"), (299, "hatchling"), (300, "juvenile"), (1499, "subadult"), (9999, "adult")],
)
def test_the_ball_python_bands_land_where_the_seed_says(
    seeded_session: Session, weight: int, expected: str
) -> None:
    rule = placement.rule_for(seeded_session, _species(seeded_session).id, weight, None)

    assert rule is not None
    assert rule.code == expected


def test_a_snout_vent_length_never_sizes_a_place(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    _measure(seeded_session, animal, 900, at=datetime(2026, 9, 1, tzinfo=UTC))
    for measure in ("svl", "other"):
        seeded_session.add(
            Event(
                animal_id=animal.id,
                type=EventType.LENGTH,
                ts=NOW,
                payload={"mm": 300, "measure": measure},
            )
        )
    seeded_session.flush()

    assert placement.latest_length_mm(seeded_session, animal.id) == 900


def test_a_length_measured_snout_to_vent_is_accepted_and_named() -> None:
    from app.events import validate_payload
    from app.labels import length_measure_label

    assert validate_payload(EventType.LENGTH, {"mm": "120", "measure": "svl"}) == {
        "mm": 120,
        "measure": "svl",
    }
    assert length_measure_label("svl") == "snout-vent length"
