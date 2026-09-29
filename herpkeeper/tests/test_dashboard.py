"""The overview as a board, and the counts in the menu.

The strip at the top is tested for saying the same as the panels under it:
the feeding round counts who took food today against who is still due, a
refusal leaves an animal due, a tile for what the keeper does not keep is
left out. The counts in the menu are tested for matching the pages they
point at, and for being worked out again only when something may have
changed them.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import badges, overview, reminders, upkeep
from app.breeding import Countdown
from app.db import session_scope
from app.enums import (
    AnimalStatus,
    ColonyKind,
    EnclosureKind,
    EventType,
    MaintenanceKind,
    ReminderKind,
)
from app.events import record
from app.models import (
    Animal,
    BackupRun,
    Clutch,
    Colony,
    Enclosure,
    FeederSpecies,
    MaintenanceItem,
    Reminder,
    Species,
)
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
CZECH = {"HERPKEEPER_LANGUAGE": "cs"}
# Midday in Prague and in UTC alike, so no local day turns on the hour.
NOW = datetime(2026, 9, 28, 10, tzinfo=UTC)
TODAY = date(2026, 9, 28)


def _animal(session: Session, uid: str, status: AnimalStatus = AnimalStatus.HOLDBACK) -> Animal:
    species = session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    animal = Animal(uid=uid, species_id=species.id, status=status)
    session.add(animal)
    session.flush()
    return animal


def _fed(session: Session, animal: Animal, ago: timedelta, *, accepted: bool = True) -> None:
    record(session, EventType.FEED, animal=animal, payload={"accepted": accepted}, ts=NOW - ago)


def _part(session: Session, kind: MaintenanceKind, label: str, age_days: int, every: int) -> None:
    place = Enclosure(name=f"Box {label}", kind=EnclosureKind.TERRARIUM)
    session.add(place)
    session.flush()
    session.add(
        MaintenanceItem(
            kind=kind,
            label=label,
            enclosure_id=place.id,
            installed_on=TODAY - timedelta(days=age_days),
            interval_days=every,
        )
    )
    session.flush()


def _strip(page: str) -> str:
    found = re.search(r'<nav class="dash-strip".*?</nav>', page, re.DOTALL)
    assert found is not None
    return found.group(0)


def _tile(strip: str, label: str) -> str:
    for tile in re.findall(r'<a class="dash-tile.*?</a>', strip, re.DOTALL):
        if f'<span class="dash-label">{label}</span>' in tile:
            return tile
    message = f"no tile named {label!r}"
    raise AssertionError(message)


# The feeding round


def test_the_round_counts_who_took_food_today(seeded_session: Session) -> None:
    fed = _animal(seeded_session, "PR-0001")
    refused = _animal(seeded_session, "PR-0002")
    earlier = _animal(seeded_session, "PR-0003")
    sold = _animal(seeded_session, "PR-0004", AnimalStatus.SOLD)
    _fed(seeded_session, fed, timedelta(hours=1))
    _fed(seeded_session, refused, timedelta(days=30))
    _fed(seeded_session, refused, timedelta(hours=1), accepted=False)
    _fed(seeded_session, earlier, timedelta(days=1))
    _fed(seeded_session, sold, timedelta(hours=1))

    assert overview.fed_on(seeded_session, TODAY) == 1


def test_a_removed_animal_is_not_counted_as_fed(seeded_session: Session) -> None:
    gone = _animal(seeded_session, "PR-0001")
    _fed(seeded_session, gone, timedelta(hours=1))
    gone.deleted_at = NOW
    seeded_session.flush()

    assert overview.fed_on(seeded_session, TODAY) == 0


def test_a_refusal_leaves_the_animal_in_what_is_left(seeded_session: Session) -> None:
    fed = _animal(seeded_session, "PR-0001")
    refused = _animal(seeded_session, "PR-0002")
    late = _animal(seeded_session, "PR-0003")
    _fed(seeded_session, fed, timedelta(hours=1))
    _fed(seeded_session, refused, timedelta(days=30))
    _fed(seeded_session, refused, timedelta(hours=1), accepted=False)
    _fed(seeded_session, late, timedelta(days=40))

    view = overview.build(seeded_session, TODAY)

    assert view.round == overview.Round(done=1, left=2)
    assert view.round.total == 3
    assert view.round.percent == 33
    assert view.late == 2


@pytest.mark.parametrize(
    ("done", "left", "percent"),
    [(0, 0, 100), (0, 4, 0), (2, 2, 50), (3, 0, 100), (1, 2, 33)],
)
def test_the_ring_shows_the_share_done(done: int, left: int, percent: int) -> None:
    assert overview.Round(done=done, left=left).percent == percent


# The other tiles


def test_the_nearest_hatch_is_the_one_past_its_window_first() -> None:
    clutch = Clutch()
    soon = Countdown(clutch=clutch, days_to_first=3, days_to_last=10)
    sooner = Countdown(clutch=clutch, days_to_first=1, days_to_last=8)
    past = Countdown(clutch=clutch, days_to_first=-20, days_to_last=-2)
    unknown = Countdown(clutch=clutch, days_to_first=None, days_to_last=None)

    assert overview.Overview(hatching=[soon, unknown, sooner]).next_hatch is sooner
    assert overview.Overview(hatching=[soon, past, sooner]).next_hatch is past
    assert overview.Overview().next_hatch is None


def test_the_age_of_a_backup_is_counted_only_for_one_that_worked() -> None:
    good = BackupRun(started_at=NOW, finished_at=NOW - timedelta(days=2))
    bad = BackupRun(started_at=NOW, finished_at=NOW, error="share gone")

    assert overview.Overview(last_backup=good, today=TODAY).backup_age == 2
    assert overview.Overview(last_backup=bad, today=TODAY).backup_age is None
    assert overview.Overview(today=TODAY).backup_age is None


def test_upkeep_past_due_is_told_from_upkeep_coming_up(seeded_session: Session) -> None:
    _part(seeded_session, MaintenanceKind.UVB_TUBE, "Tube", 400, 365)
    _part(seeded_session, MaintenanceKind.FILTER, "Filter", 85, 90)

    view = overview.build(seeded_session, TODAY)

    assert len(view.upkeep) == 2
    assert view.upkeep_overdue == 1


# The counts in the menu


def _counting(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    calls: list[int] = []
    real: Callable[..., badges.Badges] = badges.count

    def counted(session: Session, now: datetime | None = None) -> badges.Badges:
        calls.append(1)
        return real(session, now)

    monkeypatch.setattr(badges, "count", counted)
    badges.forget()
    return calls


def test_the_counts_match_the_pages_they_point_at(seeded_session: Session) -> None:
    seeded_session.add(
        Reminder(kind=ReminderKind.CUSTOM, due_at=NOW - timedelta(hours=1), note="Vet")
    )
    _part(seeded_session, MaintenanceKind.UVB_TUBE, "Tube", 400, 365)

    counted = badges.count(seeded_session, NOW)

    assert counted.reminders == len(reminders.gather(seeded_session, NOW)) >= 1
    assert counted.upkeep == len(upkeep.due_now(seeded_session, TODAY)) == 1
    assert counted.total == counted.reminders + counted.upkeep
    assert counted.get("reminders") == counted.reminders
    assert counted.get("animals") == 0


@pytest.mark.usefixtures("seeded_session")
def test_the_counts_are_kept_until_something_is_written(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _counting(monkeypatch)

    first = badges.current(NOW)
    again = badges.current(NOW)
    assert len(calls) == 1
    assert again == first

    with session_scope() as session:
        session.add(Reminder(kind=ReminderKind.CUSTOM, due_at=NOW - timedelta(hours=1), note="Vet"))
    after = badges.current(NOW)

    assert len(calls) == 2
    assert after.reminders == first.reminders + 1


@pytest.mark.usefixtures("seeded_session")
def test_the_counts_are_worked_out_again_when_the_minute_turns(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _counting(monkeypatch)
    with session_scope() as session:
        session.add(
            Reminder(kind=ReminderKind.CUSTOM, due_at=NOW + timedelta(seconds=30), note="Vet")
        )

    before = badges.current(NOW)
    after = badges.current(NOW + timedelta(minutes=1))

    assert len(calls) == 2
    assert after.reminders == before.reminders + 1


@pytest.mark.usefixtures("isolated_database")
def test_a_database_that_cannot_be_read_gives_no_counts() -> None:
    """An empty file, not migrated: the menu is drawn without counts."""
    badges.forget()

    assert badges.current(NOW) == badges.NONE


# The screen


def test_the_board_opens_with_a_tile_for_each_daily_check(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/")

    strip = _strip(page.text)
    for label in ("Fed today", "Readings", "Upkeep", "Incubating", "Backup"):
        assert _tile(strip, label)
    # No colony is kept, so there is nothing to say about feeders.
    assert 'href="/feeders"' not in strip
    assert "Nothing is due today." in _tile(strip, "Fed today")
    assert "none yet" in _tile(strip, "Backup")
    assert "no answer from Home Assistant" in _tile(strip, "Readings")
    # The feeding round comes before everything else below the strip.
    assert page.text.index('id="feed"') < page.text.index('class="dash-grid"')


def test_the_feeding_tile_counts_the_round(build_client: ClientFactory) -> None:
    now = datetime.now(UTC)
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            fed = _animal(session, "PR-0001")
            late = _animal(session, "PR-0002")
            record(session, EventType.FEED, animal=fed, payload={"accepted": True}, ts=now)
            record(
                session,
                EventType.FEED,
                animal=late,
                payload={"accepted": True},
                ts=now - timedelta(days=40),
            )
        page = client.get("/")

    tile = _tile(_strip(page.text), "Fed today")
    assert "is-alert" in tile
    assert '1<span class="dash-of">/2</span>' in tile
    assert "1 still to feed" in tile
    assert "1 late" in tile
    assert 'stroke-dasharray="50 100"' in tile


def test_a_kept_colony_brings_the_feeders_tile(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            roach = session.scalar(
                select(FeederSpecies).where(FeederSpecies.code == "blaptica_dubia")
            )
            assert roach is not None
            session.add(
                Colony(name="Roach bin", kind=ColonyKind.ROACH, species_id=roach.id, active=True)
            )
        page = client.get("/")

    assert 'href="/feeders"' in _strip(page.text)


@pytest.mark.parametrize(
    ("error", "state", "word"),
    [(None, "is-ok", "today"), ("share gone", "is-alert", "failed")],
)
def test_the_backup_tile_says_how_the_last_copy_went(
    build_client: ClientFactory, error: str | None, state: str, word: str
) -> None:
    now = datetime.now(UTC)
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            session.add(BackupRun(started_at=now, finished_at=now, error=error))
        page = client.get("/")

    tile = _tile(_strip(page.text), "Backup")
    assert state in tile
    assert word in tile


def test_nothing_waiting_puts_no_count_in_the_menu(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/animals")

    assert "nav-badge" not in page.text


def test_a_reminder_that_is_due_is_counted_in_the_menu(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            session.add(
                Reminder(
                    kind=ReminderKind.CUSTOM,
                    due_at=datetime.now(UTC) - timedelta(hours=1),
                    note="Vet",
                )
            )
        page = client.get("/animals")
        more = client.get("/menu")

    side = re.search(r'<a class="sidenav-link" href="/reminders".*?</a>', page.text, re.DOTALL)
    assert side is not None
    assert '<span class="nav-badge" aria-hidden="true">1</span>' in side.group(0)
    assert "1 waiting" in side.group(0)
    upkeep_link = re.search(r'<a class="sidenav-link" href="/upkeep".*?</a>', page.text, re.DOTALL)
    assert upkeep_link is not None
    assert "nav-badge" not in upkeep_link.group(0)
    # A phone has no side menu: More carries a mark instead.
    tab = re.search(r'<a class="tab" href="/menu".*?</a>', page.text, re.DOTALL)
    assert tab is not None
    assert "nav-badge dot" in tab.group(0)
    tile = re.search(r'<a class="tile" href="/reminders".*?</a>', more.text, re.DOTALL)
    assert tile is not None
    assert "nav-badge" in tile.group(0)


def test_the_board_is_in_czech_for_a_czech_reader(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        page = client.get("/")

    assert 'aria-label="Na první pohled"' in page.text
    assert '<span class="dash-label">Nakrmeno</span>' in page.text
    assert "zatím žádná" in page.text
