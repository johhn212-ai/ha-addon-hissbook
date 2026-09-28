"""Counting from the interval that was only ever recorded.

The case that matters is the tube nobody knows the age of. A part with no
fitting date and no history must say so rather than quietly counting as fine,
because a silent pass is indistinguishable from a part that is in order.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from app import upkeep
from app.enums import EnclosureKind, MaintenanceAction, MaintenanceKind
from app.models import Cabinet, Compartment, Enclosure, MaintenanceItem, Rack

TODAY = date(2026, 9, 28)


def _enclosure(session: Session, name: str = "T1") -> Enclosure:
    place = Enclosure(name=name, kind=EnclosureKind.TERRARIUM)
    session.add(place)
    session.flush()
    return place


def _item(
    session: Session,
    place: Enclosure,
    kind: MaintenanceKind = MaintenanceKind.UVB_TUBE,
    interval: int | None = 180,
    installed: date | None = None,
    label: str | None = None,
) -> MaintenanceItem:
    item = MaintenanceItem(
        kind=kind,
        label=label,
        enclosure_id=place.id,
        interval_days=interval,
        installed_on=installed,
    )
    session.add(item)
    session.flush()
    return item


def _only(session: Session) -> upkeep.Upkeep:
    entries = upkeep.everything(session, TODAY)
    assert len(entries) == 1
    return entries[0]


def test_a_part_fitted_and_never_touched_counts_from_the_day_it_was_fitted(
    seeded_session: Session,
) -> None:
    place = _enclosure(seeded_session)
    _item(seeded_session, place, installed=date(2026, 5, 1), interval=180)

    entry = _only(seeded_session)

    assert entry.due_on == date(2026, 10, 28)
    assert entry.days_left == 30
    assert entry.known
    assert not entry.overdue


def test_a_part_past_its_interval_is_overdue_by_the_days_it_is_over(
    seeded_session: Session,
) -> None:
    place = _enclosure(seeded_session)
    _item(seeded_session, place, installed=date(2025, 9, 1), interval=180)

    entry = _only(seeded_session)

    assert entry.overdue
    assert entry.days_left == (date(2026, 2, 28) - TODAY).days


def test_a_part_within_the_ordering_window_is_flagged_but_not_overdue(
    seeded_session: Session,
) -> None:
    place = _enclosure(seeded_session)
    _item(
        seeded_session,
        place,
        installed=TODAY.replace(month=4, day=1),
        interval=(date(2026, 10, 5) - date(2026, 4, 1)).days,
    )

    entry = _only(seeded_session)

    assert entry.soon
    assert not entry.overdue
    assert entry.days_left == 7


def test_a_part_nobody_knows_the_age_of_says_so(seeded_session: Session) -> None:
    """The whole reason for the screen. It must not look like a part in order."""
    place = _enclosure(seeded_session)
    _item(seeded_session, place, installed=None, interval=180)

    entry = _only(seeded_session)

    assert entry.code == upkeep.NO_DATE
    assert not entry.known
    assert not entry.overdue
    assert entry.due_on is None


def test_a_part_with_no_interval_is_not_counted_at_all(seeded_session: Session) -> None:
    place = _enclosure(seeded_session)
    _item(seeded_session, place, installed=date(2020, 1, 1), interval=None)

    entry = _only(seeded_session)

    assert entry.code == upkeep.NO_INTERVAL
    assert entry.due_on is None


def test_replacing_a_tube_starts_its_life_over(seeded_session: Session) -> None:
    place = _enclosure(seeded_session)
    item = _item(seeded_session, place, installed=date(2025, 1, 1), interval=180)
    assert _only(seeded_session).overdue

    upkeep.record(seeded_session, item, MaintenanceAction.REPLACED, date(2026, 9, 1))

    entry = _only(seeded_session)
    assert not entry.overdue
    assert entry.due_on == date(2027, 2, 28)


def test_checking_a_tube_does_not_make_it_newer(seeded_session: Session) -> None:
    """A check is worth writing down. It is not worth pretending it is a tube."""
    place = _enclosure(seeded_session)
    item = _item(seeded_session, place, installed=date(2025, 1, 1), interval=180)

    upkeep.record(seeded_session, item, MaintenanceAction.CHECKED, date(2026, 9, 20))

    entry = _only(seeded_session)
    assert entry.overdue
    assert entry.due_on == date(2025, 6, 30)
    assert entry.last is not None
    assert entry.last.action is MaintenanceAction.CHECKED


def test_cleaning_renews_substrate_and_a_filter_but_not_a_tube(
    seeded_session: Session,
) -> None:
    place = _enclosure(seeded_session)
    tube = _item(seeded_session, place, MaintenanceKind.UVB_TUBE, 180, date(2025, 1, 1))
    filtered = _item(
        seeded_session,
        place,
        MaintenanceKind.FILTER,
        30,
        date(2025, 1, 1),
        label="filter",
    )

    assert not upkeep.renews(tube, MaintenanceAction.CLEANED)
    assert upkeep.renews(filtered, MaintenanceAction.CLEANED)

    upkeep.record(seeded_session, filtered, MaintenanceAction.CLEANED, date(2026, 9, 20))

    by_kind = {entry.item.kind: entry for entry in upkeep.everything(seeded_session, TODAY)}
    assert by_kind[MaintenanceKind.FILTER].due_on == date(2026, 10, 20)
    assert by_kind[MaintenanceKind.UVB_TUBE].overdue


def test_a_part_that_was_taken_out_is_retired_rather_than_overdue(
    seeded_session: Session,
) -> None:
    place = _enclosure(seeded_session)
    item = _item(seeded_session, place, installed=date(2020, 1, 1), interval=180)

    upkeep.record(seeded_session, item, MaintenanceAction.REMOVED, date(2026, 8, 1))

    entry = _only(seeded_session)
    assert entry.retired
    assert not entry.overdue
    assert entry.due_on is None


def test_fitting_a_part_that_had_no_date_fills_the_date_in(seeded_session: Session) -> None:
    place = _enclosure(seeded_session)
    item = _item(seeded_session, place, installed=None, interval=180)

    upkeep.record(seeded_session, item, MaintenanceAction.INSTALLED, date(2026, 9, 10))

    assert item.installed_on == date(2026, 9, 10)
    assert _only(seeded_session).due_on == date(2027, 3, 9)


def test_only_the_last_renewal_counts_not_the_first(seeded_session: Session) -> None:
    place = _enclosure(seeded_session)
    item = _item(seeded_session, place, installed=date(2024, 1, 1), interval=180)
    upkeep.record(seeded_session, item, MaintenanceAction.REPLACED, date(2025, 6, 1))
    upkeep.record(seeded_session, item, MaintenanceAction.REPLACED, date(2026, 6, 1))

    assert _only(seeded_session).due_on == date(2026, 11, 28)


def test_a_part_is_named_by_the_place_it_is_attached_to(seeded_session: Session) -> None:
    rack = Rack(name="R1", label="Snake rack", shelf_count=4, shelf_pitch_mm=120)
    cabinet = Cabinet(name="SA", label="Big cabinet", width_mm=1000, height_mm=2000)
    seeded_session.add_all([rack, cabinet])
    seeded_session.flush()
    place = _enclosure(seeded_session)
    seeded_session.add_all(
        [
            MaintenanceItem(kind=MaintenanceKind.LAMP, rack_id=rack.id, interval_days=365),
            MaintenanceItem(kind=MaintenanceKind.FILTER, cabinet_id=cabinet.id, interval_days=90),
        ]
    )
    _item(seeded_session, place)

    places = {entry.item.kind: entry.where for entry in upkeep.everything(seeded_session, TODAY)}

    assert places[MaintenanceKind.LAMP] == "Snake rack"
    assert places[MaintenanceKind.FILTER] == "Big cabinet"
    assert places[MaintenanceKind.UVB_TUBE] == "T1"


def test_a_part_on_a_compartment_belongs_to_the_enclosure_in_it(
    seeded_session: Session,
) -> None:
    """So a tube fitted above a terrarium shows up on that terrarium's card."""
    cabinet = Cabinet(name="SA", label="Big cabinet", width_mm=1000, height_mm=2000)
    seeded_session.add(cabinet)
    seeded_session.flush()
    place = _enclosure(seeded_session)
    compartment = Compartment(
        cabinet_id=cabinet.id,
        level=1,
        column=1,
        kind="terrarium",
        x_mm=0,
        y_mm=0,
        width_mm=900,
        height_mm=600,
        enclosure_id=place.id,
    )
    seeded_session.add(compartment)
    seeded_session.flush()
    seeded_session.add(
        MaintenanceItem(
            kind=MaintenanceKind.UVB_TUBE, compartment_id=compartment.id, interval_days=180
        )
    )
    seeded_session.flush()

    attached = upkeep.for_enclosure(seeded_session, place.id, TODAY)

    assert len(attached) == 1
    assert attached[0].where == "Big cabinet"


def test_what_is_due_comes_first_and_what_is_gone_comes_last(
    seeded_session: Session,
) -> None:
    place = _enclosure(seeded_session)
    _item(seeded_session, place, MaintenanceKind.LAMP, 180, date(2025, 1, 1), label="overdue")
    _item(seeded_session, place, MaintenanceKind.HEAT_MAT, None, None, label="no interval")
    _item(seeded_session, place, MaintenanceKind.FILTER, 30, None, label="no date")
    retired = _item(
        seeded_session, place, MaintenanceKind.THERMOSTAT, 365, date(2024, 1, 1), label="gone"
    )
    upkeep.record(seeded_session, retired, MaintenanceAction.REMOVED, date(2026, 1, 1))

    order = [entry.item.label for entry in upkeep.everything(seeded_session, TODAY)]

    assert order == ["overdue", "no date", "no interval", "gone"]


def test_the_first_screen_asks_only_about_what_is_overdue_or_close(
    seeded_session: Session,
) -> None:
    place = _enclosure(seeded_session)
    _item(seeded_session, place, MaintenanceKind.LAMP, 180, date(2025, 1, 1), label="overdue")
    _item(seeded_session, place, MaintenanceKind.HEAT_MAT, 3650, TODAY, label="years away")

    asked = [entry.item.label for entry in upkeep.due_now(seeded_session, TODAY)]

    assert asked == ["overdue"]
