"""What may be recorded about an animal, and what must be refused.

The figures in the range tests are the ones a keeper's thumb produces: a zero
because the scale had not settled, a 12000 that should have been 1200. Both
have to come back as a sentence rather than a stack trace.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import events as service
from app.enums import EnclosureKind, EventType, LengthMeasure, PreyState, SupplementKind
from app.events import (
    MAX_WEIGHT_G,
    REASON_COUNT,
    REASON_LENGTH,
    REASON_PAYLOAD,
    REASON_SUBJECT,
    REASON_UNDO_LATE,
    REASON_WEIGHT,
    EventError,
    can_undo,
    last_fed,
    latest,
    record,
    timeline,
    undo,
    validate_payload,
    weight_series,
)
from app.models import Animal, Enclosure, Event, Species

NOW = datetime(2026, 9, 28, 9, 0, tzinfo=UTC)


def _animal(session: Session, uid: str = "PR-9001") -> Animal:
    species = session.scalar(select(Species).order_by(Species.id))
    assert species is not None
    animal = Animal(uid=uid, species_id=species.id)
    session.add(animal)
    session.flush()
    return animal


def _place(session: Session, name: str = "T1") -> Enclosure:
    enclosure = Enclosure(name=name, kind=EnclosureKind.TERRARIUM)
    session.add(enclosure)
    session.flush()
    return enclosure


@pytest.mark.parametrize("grams", [1, 250, 1200, MAX_WEIGHT_G])
def test_a_weight_a_scale_can_show_is_accepted(grams: int) -> None:
    assert validate_payload(EventType.WEIGHT, {"grams": str(grams)}) == {"grams": grams}


@pytest.mark.parametrize("grams", ["0", "-5", "20001", "40000", "", "heavy"])
def test_a_weight_no_scale_can_show_is_refused(grams: str) -> None:
    with pytest.raises(EventError) as raised:
        validate_payload(EventType.WEIGHT, {"grams": grams})

    assert raised.value.reason in {REASON_WEIGHT, REASON_PAYLOAD}


def test_the_refusal_says_which_figure_was_wrong() -> None:
    with pytest.raises(EventError) as weight:
        validate_payload(EventType.WEIGHT, {"grams": "0"})
    with pytest.raises(EventError) as length:
        validate_payload(EventType.LENGTH, {"mm": "0"})
    with pytest.raises(EventError) as count:
        validate_payload(EventType.FEED, {"count": "999"})

    assert weight.value.reason == REASON_WEIGHT
    assert length.value.reason == REASON_LENGTH
    assert count.value.reason == REASON_COUNT


def test_a_payload_carries_only_what_its_kind_declares() -> None:
    with pytest.raises(EventError):
        validate_payload(EventType.WEIGHT, {"grams": "1200", "grams_lb": "2.6"})


def test_a_feeding_keeps_what_was_offered_and_whether_it_was_taken() -> None:
    payload = validate_payload(
        EventType.FEED,
        {"count": "2", "accepted": "false", "prey_state": "live", "prey": "myš"},
    )

    assert payload == {
        "count": 2,
        "accepted": False,
        "prey_state": PreyState.LIVE.value,
        "prey": "myš",
    }


def test_a_feeding_with_nothing_said_says_only_that_it_was_taken() -> None:
    """What was fed, and how many, is the diet's to fill in, not the payload's."""
    assert validate_payload(EventType.FEED, {}) == {"accepted": True}


def test_a_feeding_keeps_each_supplement_once() -> None:
    payload = validate_payload(
        EventType.FEED,
        {"food_group": "insect_hard", "count": "40", "dusted": ["calcium", "d3", "calcium"]},
    )

    assert payload == {
        "accepted": True,
        "food_group": "insect_hard",
        "count": 40,
        "dusted": [SupplementKind.CALCIUM.value, SupplementKind.D3.value],
    }


def test_a_feeding_dusted_with_what_nobody_gives_is_refused() -> None:
    with pytest.raises(EventError):
        validate_payload(EventType.FEED, {"dusted": ["coffee"]})


def test_a_length_needs_a_measure_it_knows() -> None:
    assert validate_payload(EventType.LENGTH, {"mm": "1450", "measure": "scl"}) == {
        "mm": 1450,
        "measure": LengthMeasure.STRAIGHT_CARAPACE.value,
    }
    with pytest.raises(EventError):
        validate_payload(EventType.LENGTH, {"mm": "1450", "measure": "inches"})


def test_a_supplement_is_one_of_the_three_a_keeper_gives() -> None:
    assert validate_payload(EventType.SUPPLEMENT, {"kind": "d3"}) == {
        "kind": SupplementKind.D3.value
    }
    with pytest.raises(EventError):
        validate_payload(EventType.SUPPLEMENT, {"kind": "coffee"})


def test_a_health_entry_needs_a_symptom() -> None:
    with pytest.raises(EventError):
        validate_payload(EventType.HEALTH, {"treatment": "baytril"})


def test_an_event_belongs_to_one_subject(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    place = _place(seeded_session)

    with pytest.raises(EventError) as both:
        record(seeded_session, EventType.NOTE, animal=animal, enclosure=place)
    with pytest.raises(EventError) as neither:
        record(seeded_session, EventType.NOTE)

    assert both.value.reason == REASON_SUBJECT
    assert neither.value.reason == REASON_SUBJECT


def test_a_record_is_written_with_its_payload_checked(seeded_session: Session) -> None:
    animal = _animal(seeded_session)

    event = record(seeded_session, EventType.WEIGHT, animal=animal, payload={"grams": "980"})

    assert event.id is not None
    assert event.payload == {"grams": 980}
    assert event.animal_id == animal.id
    assert event.enclosure_id is None


def test_a_refused_record_writes_nothing(seeded_session: Session) -> None:
    animal = _animal(seeded_session)

    with pytest.raises(EventError):
        record(seeded_session, EventType.WEIGHT, animal=animal, payload={"grams": "0"})

    assert seeded_session.scalar(select(func.count()).select_from(Event)) == 0


def test_a_record_can_be_taken_back_at_once(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    event = record(seeded_session, EventType.SHED, animal=animal)

    assert can_undo(event)
    undo(seeded_session, event)

    assert seeded_session.scalar(select(func.count()).select_from(Event)) == 0


def test_an_old_record_is_not_taken_back_by_the_quick_log(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    event = record(
        seeded_session,
        EventType.SHED,
        animal=animal,
        ts=datetime.now(UTC) - timedelta(hours=3),
    )

    assert not can_undo(event)
    with pytest.raises(EventError) as raised:
        undo(seeded_session, event)

    assert raised.value.reason == REASON_UNDO_LATE
    assert seeded_session.scalar(select(func.count()).select_from(Event)) == 1


def test_the_timeline_is_newest_first_and_narrows_by_kind(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    base = datetime(2026, 3, 1, 12, tzinfo=UTC)
    record(seeded_session, EventType.WEIGHT, animal=animal, payload={"grams": 900}, ts=base)
    record(
        seeded_session,
        EventType.FEED,
        animal=animal,
        ts=base + timedelta(days=1),
    )
    record(
        seeded_session,
        EventType.WEIGHT,
        animal=animal,
        payload={"grams": 950},
        ts=base + timedelta(days=2),
    )

    everything = list(seeded_session.scalars(timeline(animal.id)))
    weighings = list(seeded_session.scalars(timeline(animal.id, {EventType.WEIGHT})))

    assert [event.type for event in everything] == [
        EventType.WEIGHT,
        EventType.FEED,
        EventType.WEIGHT,
    ]
    assert [event.payload["grams"] for event in weighings] == [950, 900]


def test_the_last_feeding_is_the_last_one_the_animal_took(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    base = datetime(2026, 3, 1, tzinfo=UTC)
    record(
        seeded_session,
        EventType.FEED,
        animal=animal,
        payload={"accepted": True},
        ts=base,
    )
    record(
        seeded_session,
        EventType.FEED,
        animal=animal,
        payload={"accepted": False},
        ts=base + timedelta(days=7),
    )

    taken = last_fed(seeded_session, animal.id)
    offered = latest(seeded_session, animal.id, EventType.FEED)

    assert taken is not None
    assert taken.ts == base
    assert offered is not None
    assert offered.payload["accepted"] is False


def test_the_weight_history_is_oldest_first_and_skips_what_it_cannot_read(
    seeded_session: Session,
) -> None:
    animal = _animal(seeded_session)
    base = datetime(2026, 1, 1, tzinfo=UTC)
    record(
        seeded_session,
        EventType.WEIGHT,
        animal=animal,
        payload={"grams": 1100},
        ts=base + timedelta(days=30),
    )
    record(seeded_session, EventType.WEIGHT, animal=animal, payload={"grams": 900}, ts=base)
    # A row from a hand-edited database. The chart must not fall over it.
    seeded_session.add(
        Event(animal_id=animal.id, type=EventType.WEIGHT, ts=base, payload={"grams": "?"})
    )
    seeded_session.flush()

    series = weight_series(seeded_session, animal.id)

    assert [point.grams for point in series] == [900, 1100]


def test_an_event_about_a_place_needs_no_animal(seeded_session: Session) -> None:
    place = _place(seeded_session)

    event = record(seeded_session, EventType.UVB_CHANGE, enclosure=place)

    assert event.enclosure_id == place.id
    assert event.animal_id is None


def test_a_weighing_ten_times_the_last_one_is_questioned(seeded_session: Session) -> None:
    """The missing zero is the mistake a phone keyboard actually makes."""
    animal = _animal(seeded_session)
    service.record(
        seeded_session,
        EventType.WEIGHT,
        animal=animal,
        payload={"grams": 950},
        ts=NOW - timedelta(days=7),
    )

    doubt = service.doubtful_weight(seeded_session, animal.id, 9500, NOW)

    assert doubt is not None
    assert doubt.last_grams == 950
    assert doubt.days == 7
    assert doubt.heavier


def test_a_weighing_a_tenth_of_the_last_one_is_questioned(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    service.record(
        seeded_session,
        EventType.WEIGHT,
        animal=animal,
        payload={"grams": 950},
        ts=NOW - timedelta(days=7),
    )

    doubt = service.doubtful_weight(seeded_session, animal.id, 95, NOW)

    assert doubt is not None
    assert not doubt.heavier


def test_an_ordinary_gain_is_not_questioned(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    service.record(
        seeded_session,
        EventType.WEIGHT,
        animal=animal,
        payload={"grams": 950},
        ts=NOW - timedelta(days=14),
    )

    assert service.doubtful_weight(seeded_session, animal.id, 1080, NOW) is None
    assert service.doubtful_weight(seeded_session, animal.id, 700, NOW) is None


def test_a_hatchling_growing_over_a_season_is_not_questioned(
    seeded_session: Session,
) -> None:
    """Three months on, a juvenile really has quadrupled. The check steps aside."""
    animal = _animal(seeded_session)
    service.record(
        seeded_session,
        EventType.WEIGHT,
        animal=animal,
        payload={"grams": 80},
        ts=NOW - timedelta(days=120),
    )

    assert service.doubtful_weight(seeded_session, animal.id, 420, NOW) is None


def test_the_first_weighing_of_an_animal_is_never_questioned(
    seeded_session: Session,
) -> None:
    animal = _animal(seeded_session)

    assert service.doubtful_weight(seeded_session, animal.id, 4000, NOW) is None


def test_a_weighing_is_compared_with_the_last_one_not_the_first(
    seeded_session: Session,
) -> None:
    animal = _animal(seeded_session)
    for days, grams in ((60, 200), (30, 500), (2, 900)):
        service.record(
            seeded_session,
            EventType.WEIGHT,
            animal=animal,
            payload={"grams": grams},
            ts=NOW - timedelta(days=days),
        )

    assert service.doubtful_weight(seeded_session, animal.id, 950, NOW) is None
    doubt = service.doubtful_weight(seeded_session, animal.id, 9500, NOW)
    assert doubt is not None
    assert doubt.last_grams == 900


def test_a_broken_earlier_weighing_does_not_break_the_question(
    seeded_session: Session,
) -> None:
    animal = _animal(seeded_session)
    seeded_session.add(
        Event(
            animal_id=animal.id,
            type=EventType.WEIGHT,
            ts=NOW - timedelta(days=1),
            payload={"grams": None},
        )
    )
    seeded_session.flush()

    assert service.doubtful_weight(seeded_session, animal.id, 9500, NOW) is None


def test_a_blue_phase_carries_no_verdict_and_a_stuck_shed_is_not_whole() -> None:
    assert validate_payload(
        EventType.SHED, {"stage": "opaque", "complete": "false", "retained": ["tail"]}
    ) == {"stage": "opaque", "complete": True}
    assert validate_payload(EventType.SHED, {"retained": ["eyecaps", "eyecaps", "tail"]}) == {
        "stage": "shed",
        "complete": False,
        "retained": ["eyecaps", "tail"],
    }
    with pytest.raises(EventError):
        validate_payload(EventType.SHED, {"retained": ["nose"]})


def test_the_glance_tells_a_blue_phase_from_a_shed(seeded_session: Session) -> None:
    from app import glance

    species = seeded_session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    animal = Animal(uid="PR-0900", species_id=species.id)
    seeded_session.add(animal)
    seeded_session.flush()
    start = datetime(2026, 11, 1, 9, 0, tzinfo=UTC)
    record(
        seeded_session,
        EventType.SHED,
        animal=animal,
        payload={"retained": ["eyecaps"]},
        ts=start,
    )
    record(
        seeded_session,
        EventType.SHED,
        animal=animal,
        payload={"stage": "opaque"},
        ts=start + timedelta(days=20),
    )

    seen = glance.of(seeded_session, animal, species)
    assert seen.last_shed == start
    assert seen.shed_incomplete
    assert seen.shed_retained == ("eyecaps",)
    assert seen.opaque_since == start + timedelta(days=20)

    record(seeded_session, EventType.SHED, animal=animal, ts=start + timedelta(days=27))
    seen = glance.of(seeded_session, animal, species)
    assert seen.opaque_since is None
    assert not seen.shed_incomplete


def test_a_back_dated_moment_is_read_in_local_time_and_bounded() -> None:
    from datetime import UTC, datetime

    import pytest

    from app import events

    now = datetime(2026, 11, 30, 18, 0, tzinfo=UTC)
    assert events.moment_of("", now) is None
    assert events.moment_of(None, now) is None
    noon = events.moment_of("2026-11-28", now)
    assert noon is not None and noon < now
    assert events.moment_of("2026-11-30T18:03", now) <= now  # type: ignore[operator]
    for wrong in ("tomorrow", "2026-12-24T10:00", "2015-01-01T10:00"):
        with pytest.raises(events.EventError):
            events.moment_of(wrong, now)
