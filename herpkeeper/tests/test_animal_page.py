"""An animal's page: the figures at a glance, then the quick log, then the rest."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import glance
from app.db import session_scope
from app.enums import AnimalStatus, EventType
from app.events import record
from app.models import Animal, Species
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
CZECH = {"HERPKEEPER_LANGUAGE": "cs"}
TODAY = date(2026, 9, 28)
NOON = datetime(2026, 9, 28, 12, tzinfo=UTC)


def _python(session: Session) -> Species:
    species = session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    return species


def _animal(
    session: Session, uid: str, status: AnimalStatus = AnimalStatus.BREEDING, name: str = ""
) -> Animal:
    animal = Animal(uid=uid, name=name or None, species_id=_python(session).id, status=status)
    session.add(animal)
    session.flush()
    return animal


def _event(
    session: Session, animal: Animal, kind: EventType, when: datetime, **payload: object
) -> None:
    record(session, kind, animal=animal, payload=dict(payload), ts=when)


def test_an_animal_never_fed_has_no_day_due(seeded_session: Session) -> None:
    animal = _animal(seeded_session, "PR-9201")

    seen = glance.of(seeded_session, animal, _python(seeded_session))

    assert seen.last_fed is None
    assert seen.feeding is not None
    assert seen.due_in(TODAY) is None
    assert seen.weight is None
    assert seen.weight_change is None


def test_the_next_feed_counts_from_the_last_meal_taken(seeded_session: Session) -> None:
    animal = _animal(seeded_session, "PR-9202")
    _event(seeded_session, animal, EventType.FEED, NOON - timedelta(days=10), accepted=True)
    # A refusal since does not move the day.
    _event(seeded_session, animal, EventType.FEED, NOON - timedelta(days=2), accepted=False)

    seen = glance.of(seeded_session, animal, _python(seeded_session))

    assert seen.last_fed == NOON - timedelta(days=10)
    assert seen.due_in(TODAY) == 4
    assert seen.days_since(seen.last_fed, TODAY) == 10


def test_an_animal_overdue_is_due_a_negative_number_of_days(seeded_session: Session) -> None:
    animal = _animal(seeded_session, "PR-9203")
    _event(seeded_session, animal, EventType.FEED, NOON - timedelta(days=20), accepted=True)

    seen = glance.of(seeded_session, animal, _python(seeded_session))

    assert seen.due_in(TODAY) == -6


def test_a_sold_animal_is_due_no_feed(seeded_session: Session) -> None:
    animal = _animal(seeded_session, "PR-9204", status=AnimalStatus.SOLD)
    _event(seeded_session, animal, EventType.FEED, NOON - timedelta(days=90), accepted=True)

    seen = glance.of(seeded_session, animal, _python(seeded_session))

    assert seen.feeding is None
    assert seen.due_in(TODAY) is None


def test_the_weight_carries_the_change_since_the_weighing_before(
    seeded_session: Session,
) -> None:
    animal = _animal(seeded_session, "PR-9205")
    _event(seeded_session, animal, EventType.WEIGHT, NOON - timedelta(days=40), grams=1200)
    _event(seeded_session, animal, EventType.WEIGHT, NOON - timedelta(days=5), grams=1175)
    _event(seeded_session, animal, EventType.SHED, NOON - timedelta(days=12))

    seen = glance.of(seeded_session, animal, _python(seeded_session))

    assert seen.weight is not None
    assert seen.weight.grams == 1175
    assert seen.weight_change == -25
    assert seen.last_shed == NOON - timedelta(days=12)


def test_the_page_opens_on_the_figures_and_the_quick_log(build_client: ClientFactory) -> None:
    now = datetime.now(UTC)
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            animal = _animal(session, "PR-9301", name="Daisy")
            _event(session, animal, EventType.FEED, now - timedelta(days=3), accepted=True)
            _event(session, animal, EventType.WEIGHT, now - timedelta(days=30), grams=1450)
            _event(session, animal, EventType.WEIGHT, now - timedelta(days=1), grams=1485)
            animal_id = animal.id
        page = client.get(f"/animals/{animal_id}").text

    tiles = page[page.index('class="fact-grid glance"') :]
    tiles = tiles[: tiles.index("</dl>")]
    assert "3 days ago" in tiles
    assert "in 11 days" in tiles
    assert "every 14 days" in tiles
    assert "1,485 g" in tiles
    assert "+35 g" in tiles
    assert "Not assigned" in tiles
    assert "fact-late" not in tiles
    # The quick log comes before the genetics and the details.
    assert page.index('class="fact-grid glance"') < page.index("Quick log")
    assert page.index("Quick log") < page.index("<h2>Genetics</h2>")
    assert 'confirm("Remove this animal from the list? Its records stay.")' in page


def test_a_late_feed_is_marked_and_counted_in_czech(build_client: ClientFactory) -> None:
    now = datetime.now(UTC)
    with build_client(CZECH) as client:
        with session_scope() as session:
            animal = _animal(session, "PR-9302")
            _event(session, animal, EventType.FEED, now - timedelta(days=17), accepted=True)
            animal_id = animal.id
        page = client.get(f"/animals/{animal_id}").text

    tiles = page[page.index('class="fact-grid glance"') :]
    tiles = tiles[: tiles.index("</dl>")]
    assert "fact-late" in tiles
    assert "3 dny po termínu" in tiles
    assert "před 17 dny" in tiles
    assert "Naposledy krmeno" in tiles
