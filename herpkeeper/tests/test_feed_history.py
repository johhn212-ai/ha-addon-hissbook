"""Feeds in parts of the day, and an animal's history on one page."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import feed_history
from app.db import session_scope
from app.enums import AnimalStatus, EventType, FeedPhase
from app.events import record
from app.models import Animal, Species
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
CZECH = {"HERPKEEPER_LANGUAGE": "cs"}


def _species(session: Session, code: str) -> Species:
    species = session.scalar(select(Species).where(Species.code == code))
    assert species is not None
    return species


def _animal(session: Session, uid: str, code: str = "pogona_vitticeps") -> Animal:
    animal = Animal(
        uid=uid, name=None, species_id=_species(session, code).id, status=AnimalStatus.BREEDING
    )
    session.add(animal)
    session.flush()
    return animal


def _at(days_ago: int, hour: int) -> datetime:
    """An hour of a day some whole days ago, in UTC: the tests run in UTC."""
    day = datetime.now(UTC).date() - timedelta(days=days_ago)
    return datetime(day.year, day.month, day.day, hour, tzinfo=UTC)


def _feed(session: Session, animal: Animal, when: datetime, **payload: object) -> None:
    record(session, EventType.FEED, animal=animal, payload=dict(payload), ts=when)


def test_the_part_of_the_day_comes_from_the_clock() -> None:
    assert feed_history.phase_of(_at(0, 8)) is FeedPhase.MORNING
    assert feed_history.phase_of(_at(0, 12)) is FeedPhase.AFTERNOON
    assert feed_history.phase_of(_at(0, 16)) is FeedPhase.AFTERNOON
    assert feed_history.phase_of(_at(0, 19)) is FeedPhase.EVENING
    # Past midnight is still the evening, not a morning feed.
    assert feed_history.phase_of(_at(0, 1)) is FeedPhase.EVENING


def test_the_last_day_holds_the_morning_and_the_evening(seeded_session: Session) -> None:
    animal = _animal(seeded_session, "PV-9101")
    _feed(seeded_session, animal, _at(3, 19), food_group="insect_hard", count=6)
    _feed(seeded_session, animal, _at(1, 8), food_group="greens")
    _feed(seeded_session, animal, _at(1, 19), food_group="insect_hard", count=8)

    day = feed_history.last_feed_day(seeded_session, animal.id)

    assert day is not None
    assert day.several
    assert [part.phase for part in day.phases] == [FeedPhase.MORNING, FeedPhase.EVENING]
    assert [entry.payload["food_group"] for entry in day.entries] == ["greens", "insect_hard"]


def test_a_refusal_the_same_day_is_shown_with_the_meal(seeded_session: Session) -> None:
    animal = _animal(seeded_session, "PV-9102")
    _feed(seeded_session, animal, _at(0, 8), food_group="greens", accepted=False)
    _feed(seeded_session, animal, _at(0, 19), food_group="insect_hard", count=5)

    day = feed_history.last_feed_day(seeded_session, animal.id)

    assert day is not None
    assert len(day.entries) == 2


def test_the_form_starts_at_the_feed_of_the_same_part_of_the_day(
    seeded_session: Session,
) -> None:
    animal = _animal(seeded_session, "PV-9103")
    _feed(seeded_session, animal, _at(1, 8), food_group="greens")
    _feed(seeded_session, animal, _at(1, 19), food_group="insect_hard", count=8)

    morning = feed_history.same_phase_feed(seeded_session, animal.id, _at(0, 7))
    evening = feed_history.same_phase_feed(seeded_session, animal.id, _at(0, 18))
    afternoon = feed_history.same_phase_feed(seeded_session, animal.id, _at(0, 14))

    assert morning is not None and morning.payload["food_group"] == "greens"
    assert evening is not None and evening.payload["food_group"] == "insect_hard"
    # Never fed in the afternoon: the newest feed of any part.
    assert afternoon is not None and afternoon.payload["food_group"] == "insect_hard"


def test_the_summary_counts_feeds_pieces_and_refusals(seeded_session: Session) -> None:
    animal = _animal(seeded_session, "PV-9104")
    _feed(seeded_session, animal, _at(4, 19), food_group="insect_hard", count=10, eaten=6)
    _feed(seeded_session, animal, _at(2, 19), food_group="insect_hard", count=8, accepted=False)
    _feed(seeded_session, animal, _at(2, 8), food_group="greens")
    _feed(seeded_session, animal, _at(0, 19), food_group="insect_hard", count=8)

    totals = feed_history.summary(feed_history.feed_days(seeded_session, animal.id))

    insects = next(food for food in totals.foods if food.key == "group:insect_hard")
    assert insects.feeds == 3
    assert insects.eaten_feeds == 2
    assert insects.refused == 1
    assert insects.pieces_offered == 26
    assert insects.pieces_eaten == 14
    assert totals.feeds == 4
    assert totals.days_fed == 3
    assert totals.days_several == 1
    assert totals.mean_gap_days == 2.0
    assert totals.taken_share == 75


def test_lengths_are_kept_apart_by_what_was_measured(seeded_session: Session) -> None:
    animal = _animal(seeded_session, "PV-9105")
    for days, mm, measure in ((30, 380, "total"), (30, 170, "svl"), (1, 400, "total")):
        record(
            seeded_session,
            EventType.LENGTH,
            animal=animal,
            payload={"mm": mm, "measure": measure},
            ts=_at(days, 12),
        )

    series = feed_history.length_series(seeded_session, animal.id)
    rows = feed_history.steps(feed_history.as_points(series["total"]))

    assert list(series) == ["total", "svl"]
    assert [row.value for row in rows] == [400, 380]
    assert rows[0].change == 20
    assert rows[0].days == 29
    assert rows[1].change is None


def test_the_tiles_open_the_history_and_name_both_feeds(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            animal = _animal(session, "PV-9106")
            _feed(session, animal, _at(0, 8), food_group="greens")
            _feed(session, animal, _at(0, 19), food_group="insect_hard", count=8)
            animal_id = animal.id
        page = client.get(f"/animals/{animal_id}").text

    tiles = page[page.index('class="fact-grid glance"') :]
    tiles = tiles[: tiles.index("</dl>")]
    assert f"/animals/{animal_id}/history?tab=feed" in tiles
    assert f"/animals/{animal_id}/history?tab=weight" in tiles
    assert "Morning:" in tiles
    assert "Evening:" in tiles
    assert tiles.index("Morning:") < tiles.index("Evening:")


def test_the_history_shows_every_part_and_the_totals(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        with session_scope() as session:
            animal = _animal(session, "PV-9107")
            _feed(session, animal, _at(1, 8), food_group="greens")
            _feed(session, animal, _at(1, 19), food_group="insect_hard", count=8)
            record(session, EventType.WEIGHT, animal=animal, payload={"grams": 410}, ts=_at(20, 12))
            record(session, EventType.WEIGHT, animal=animal, payload={"grams": 432}, ts=_at(2, 12))
            record(
                session,
                EventType.LENGTH,
                animal=animal,
                payload={"mm": 410, "measure": "total"},
                ts=_at(2, 12),
            )
            animal_id = animal.id
        feeds = client.get(f"/animals/{animal_id}/history")
        weights = client.get(f"/animals/{animal_id}/history?tab=weight")
        lengths = client.get(f"/animals/{animal_id}/history?tab=length")
        sheds = client.get(f"/animals/{animal_id}/history?tab=shed")
        wrong = client.get(f"/animals/{animal_id}/history?tab=nope&period=7")
        missing = client.get("/animals/999999/history")

    assert feeds.status_code == 200
    assert "Ráno" in feeds.text
    assert "Večer" in feeds.text
    assert "Den po dni" in feeds.text
    assert weights.status_code == 200
    assert "+22 g" in weights.text
    assert lengths.status_code == 200
    assert "410 mm" in lengths.text
    assert sheds.status_code == 200
    assert wrong.status_code == 200
    assert "Den po dni" in wrong.text
    assert missing.status_code == 404


def test_a_bearded_dragon_is_offered_lambs_lettuce_and_napa_cabbage(
    seeded_session: Session,
) -> None:
    from app import diet, plants

    species = _species(seeded_session, "pogona_vitticeps")
    menu = diet.menu_for(seeded_session, species)
    offered = {plant.code for plant in plants.for_feeding(seeded_session, species, menu.groups)}

    assert {
        "valerianella_locusta",
        "brassica_rapa_pekinensis",
        "cichorium_intybus_foliosum",
        "pisum_sativum_shoots",
        "coriandrum_sativum",
    } <= offered


def test_a_page_below_the_tab_bar_has_a_way_back(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        with session_scope() as session:
            animal_id = _animal(session, "PV-9108").id
        history = client.get(f"/animals/{animal_id}/history").text
        card = client.get(f"/animals/{animal_id}").text
        overview = client.get("/").text
        script = client.get("/static/back.js")

    for page in (history, card):
        assert "data-back" in page
        assert "back.js" in page
        assert "Zpět" in page
    # The crumb the script goes up to when there is no page to step back to.
    assert f'href="/animals/{animal_id}"' in history[history.index('class="crumb"') :]
    assert "data-back" not in overview
    assert script.status_code == 200
