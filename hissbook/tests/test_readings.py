"""What a place should read, next to what it does read.

The judgement is deliberately narrow: without a light, a reading is wrong only
when it is outside everything the place should ever read. Deciding that half
past eight in the evening counts as night would be inventing a rule the keeper
never gave. The place's own light is a rule the keeper did give: on is day,
off is night.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.entities import ResolvedEntity
from app.enums import EnclosureKind, EntityRole, EntityScope, Season
from app.ha_client import EntityState, HomeAssistant
from app.models import Animal, ClimateTarget, Enclosure, Species
from app.readings import readings_for, targets_for


class Fixed(HomeAssistant):
    """A Home Assistant that answers with exactly what a test wants."""

    def __init__(self, states: dict[str, str]) -> None:
        super().__init__(url="http://ha.invalid", token="synthetic")  # noqa: S106
        self._answers = {
            key: EntityState(entity_id=key, state=value, unit="°C") for key, value in states.items()
        }
        # Screens never fetch, so a test double has to be filled first, the
        # same way the background task fills the real one.
        self.refresh()

    def _fetch(self) -> list[dict[str, Any]]:
        return [
            {"entity_id": key, "state": state.state, "attributes": {"unit_of_measurement": "°C"}}
            for key, state in self._answers.items()
        ]


def _place(session: Session, name: str = "T1") -> Enclosure:
    enclosure = Enclosure(name=name, kind=EnclosureKind.TERRARIUM)
    session.add(enclosure)
    session.flush()
    return enclosure


def _entity(role: EntityRole, entity_id: str) -> ResolvedEntity:
    return ResolvedEntity(role=role, entity_id=entity_id, scope=EntityScope.ENCLOSURE, label=None)


def _target(session: Session, enclosure: Enclosure, **values: object) -> ClimateTarget:
    target = ClimateTarget(
        enclosure_id=enclosure.id,
        role=EntityRole.TEMP_WARM,
        season=Season.YEAR_ROUND,
        **values,  # type: ignore[arg-type]
    )
    session.add(target)
    session.flush()
    return target


def test_a_reading_inside_the_range_says_nothing(seeded_session: Session) -> None:
    place = _place(seeded_session)
    _target(seeded_session, place, day_min_tenths=310, day_max_tenths=325)

    rows = readings_for(
        seeded_session,
        place,
        {EntityRole.TEMP_WARM: _entity(EntityRole.TEMP_WARM, "sensor.warm")},
        client=Fixed({"sensor.warm": "31.8"}),
    )

    assert rows[0].verdict == "ok"
    assert not rows[0].wrong
    assert rows[0].shown == "31.8 °C"


def test_a_reading_below_everything_the_place_should_read_is_too_low(
    seeded_session: Session,
) -> None:
    place = _place(seeded_session)
    _target(
        seeded_session,
        place,
        day_min_tenths=310,
        day_max_tenths=325,
        night_min_tenths=240,
        night_max_tenths=260,
    )

    rows = readings_for(
        seeded_session,
        place,
        {EntityRole.TEMP_WARM: _entity(EntityRole.TEMP_WARM, "sensor.warm")},
        client=Fixed({"sensor.warm": "21.0"}),
    )

    assert rows[0].verdict == "low"
    assert rows[0].bounds == (240, 325)


def test_a_reading_between_the_night_and_the_day_range_is_not_judged(
    seeded_session: Session,
) -> None:
    """Twenty-eight degrees is right for neither, and wrong for neither."""
    place = _place(seeded_session)
    _target(
        seeded_session,
        place,
        day_min_tenths=310,
        day_max_tenths=325,
        night_min_tenths=240,
        night_max_tenths=260,
    )

    rows = readings_for(
        seeded_session,
        place,
        {EntityRole.TEMP_WARM: _entity(EntityRole.TEMP_WARM, "sensor.warm")},
        client=Fixed({"sensor.warm": "28.0"}),
    )

    assert rows[0].verdict == "ok"


def _lit(seeded_session: Session, light: str, warm: str) -> list[Any]:
    place = _place(seeded_session)
    _target(
        seeded_session,
        place,
        day_min_tenths=310,
        day_max_tenths=325,
        night_min_tenths=240,
        night_max_tenths=260,
    )
    return readings_for(
        seeded_session,
        place,
        {
            EntityRole.TEMP_WARM: _entity(EntityRole.TEMP_WARM, "sensor.warm"),
            EntityRole.LIGHT: _entity(EntityRole.LIGHT, "light.led"),
        },
        client=Fixed({"sensor.warm": warm, "light.led": light}),
    )


def test_with_the_light_on_the_day_range_applies(seeded_session: Session) -> None:
    rows = _lit(seeded_session, "on", "28.0")
    warm = next(row for row in rows if row.role is EntityRole.TEMP_WARM)

    assert warm.phase == "day"
    assert warm.bounds == (310, 325)
    assert warm.verdict == "low"


def test_with_the_light_off_the_night_range_applies(seeded_session: Session) -> None:
    rows = _lit(seeded_session, "off", "28.0")
    warm = next(row for row in rows if row.role is EntityRole.TEMP_WARM)

    assert warm.phase == "night"
    assert warm.bounds == (240, 260)
    assert warm.verdict == "high"


def test_a_light_home_assistant_cannot_read_falls_back_to_the_widest_range(
    seeded_session: Session,
) -> None:
    rows = _lit(seeded_session, "unavailable", "28.0")
    warm = next(row for row in rows if row.role is EntityRole.TEMP_WARM)

    assert warm.phase is None
    assert warm.bounds == (240, 325)
    assert warm.verdict == "ok"


def test_a_missing_night_range_keeps_the_widest_range_at_night(
    seeded_session: Session,
) -> None:
    place = _place(seeded_session)
    _target(seeded_session, place, day_min_tenths=310, day_max_tenths=325)

    rows = readings_for(
        seeded_session,
        place,
        {
            EntityRole.TEMP_WARM: _entity(EntityRole.TEMP_WARM, "sensor.warm"),
            EntityRole.LIGHT: _entity(EntityRole.LIGHT, "light.led"),
        },
        client=Fixed({"sensor.warm": "33.0", "light.led": "off"}),
    )
    warm = next(row for row in rows if row.role is EntityRole.TEMP_WARM)

    assert warm.bounds == (310, 325)
    assert warm.verdict == "high"


def test_a_reading_above_everything_is_too_high(seeded_session: Session) -> None:
    place = _place(seeded_session)
    _target(seeded_session, place, day_min_tenths=310, day_max_tenths=325)

    rows = readings_for(
        seeded_session,
        place,
        {EntityRole.TEMP_WARM: _entity(EntityRole.TEMP_WARM, "sensor.warm")},
        client=Fixed({"sensor.warm": "38.2"}),
    )

    assert rows[0].verdict == "high"
    assert rows[0].wrong


def test_a_place_with_no_target_is_shown_but_not_judged(seeded_session: Session) -> None:
    place = _place(seeded_session)

    rows = readings_for(
        seeded_session,
        place,
        {EntityRole.TEMP_WARM: _entity(EntityRole.TEMP_WARM, "sensor.warm")},
        client=Fixed({"sensor.warm": "45.0"}),
    )

    assert rows[0].verdict == "unknown"
    assert not rows[0].wrong


def test_a_switch_is_never_too_high(seeded_session: Session) -> None:
    place = _place(seeded_session)

    rows = readings_for(
        seeded_session,
        place,
        {EntityRole.HEATING: _entity(EntityRole.HEATING, "switch.heat")},
        client=Fixed({"switch.heat": "on"}),
    )

    assert rows[0].verdict == "unknown"
    assert rows[0].shown == "on °C"


def test_a_reading_home_assistant_cannot_give_is_a_dash(seeded_session: Session) -> None:
    place = _place(seeded_session)
    _target(seeded_session, place, day_min_tenths=310, day_max_tenths=325)

    rows = readings_for(
        seeded_session,
        place,
        {EntityRole.TEMP_WARM: _entity(EntityRole.TEMP_WARM, "sensor.gone")},
        client=Fixed({}),
    )

    assert rows[0].shown == "—"
    assert rows[0].verdict == "unknown"
    assert not rows[0].wrong


def test_the_enclosures_own_target_beats_the_one_for_its_species(
    seeded_session: Session,
) -> None:
    place = _place(seeded_session)
    species = seeded_session.scalar(select(Species).order_by(Species.id))
    assert species is not None
    seeded_session.add(Animal(uid="PR-9100", species_id=species.id, enclosure_id=place.id))
    seeded_session.add(
        ClimateTarget(
            species_id=species.id,
            role=EntityRole.TEMP_WARM,
            season=Season.YEAR_ROUND,
            day_min_tenths=300,
            day_max_tenths=320,
        )
    )
    seeded_session.flush()
    _target(seeded_session, place, day_min_tenths=330, day_max_tenths=345)

    applied = targets_for(seeded_session, place)

    assert applied[EntityRole.TEMP_WARM].day_min_tenths == 330
