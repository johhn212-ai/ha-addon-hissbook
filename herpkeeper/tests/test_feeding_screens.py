"""Feeding from the stock, as a keeper does it from the animal's card.

Synthetic colonies and animals only. The litter is dated from today, because
the screens work out its size from the day they are opened.
"""

from __future__ import annotations

from datetime import timedelta
from http import HTTPStatus
from typing import Any

import httpx2
from sqlalchemy import func, select

from app import feeders
from app.db import session_scope
from app.enums import ColonyKind, StockReason
from app.i18n import local_today
from app.ingress import CSRF_COOKIE
from app.models import Animal, Colony, Event, FeederItem, FeederSpecies, Species, StockMovement
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


def _post(client: httpx2.Client, url: str, payload: dict[str, Any]) -> httpx2.Response:
    client.get("/")
    token = client.cookies[CSRF_COOKIE]
    return client.post(url, data={**payload, "csrf_token": token}, follow_redirects=False)


def _kept(code: str = "python_regius") -> int:
    with session_scope() as session:
        species = session.scalar(select(Species).where(Species.code == code))
        assert species is not None
        animal = Animal(uid="T-0001", name="Test", species_id=species.id)
        session.add(animal)
        session.flush()
        return animal.id


def _litter(born: int = 7, days_old: int = 16) -> int:
    """A grow-out box of mastomys with one litter of hoppers in it."""
    today = local_today()
    with session_scope() as session:
        feeder = session.scalar(
            select(FeederSpecies).where(FeederSpecies.code == "mastomys_natalensis")
        )
        assert feeder is not None
        colony = Colony(
            name="Grow-out A",
            kind=ColonyKind.RODENT_GROWOUT,
            species_id=feeder.id,
            founded_at=today - timedelta(days=100),
            active=True,
        )
        session.add(colony)
        session.flush()
        return feeders.add_litter(session, colony, today - timedelta(days=days_old), born).id


def _movements() -> list[StockMovement]:
    with session_scope() as session:
        return list(session.scalars(select(StockMovement).order_by(StockMovement.id)))


def test_the_card_offers_the_litters_in_the_feeder_room(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _kept()
        litter_id = _litter()

        page = client.get(f"/animals/{animal_id}")

    assert f'value="litter:{litter_id}"' in page.text
    assert "Natal multimammate mouse from your stock" in page.text
    assert "7 left" in page.text


def test_a_feed_from_a_litter_takes_it_off_the_stock(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _kept()
        litter_id = _litter()

        response = _post(
            client,
            f"/animals/{animal_id}/events",
            {"type": "feed", "feeder": f"litter:{litter_id}", "count": "2", "accepted": "true"},
        )
        page = client.get(f"/animals/{animal_id}")

    assert response.status_code == HTTPStatus.SEE_OTHER
    assert "logged=" in response.headers["location"]
    moved = _movements()
    assert [(one.delta, one.reason, one.litter_id) for one in moved] == [
        (-2, StockReason.FEED, litter_id)
    ]
    assert "5 left" in page.text


def test_a_source_that_is_gone_is_refused_with_a_sentence(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _kept()

        response = _post(
            client, f"/animals/{animal_id}/events", {"type": "feed", "feeder": "litter:4242"}
        )
        page = client.get(response.headers["location"])

    assert "reason=source" in response.headers["location"]
    assert "That cannot be taken from the stock chosen." in page.text
    with session_scope() as session:
        assert session.scalar(select(func.count()).select_from(Event)) == 0


def test_refused_live_prey_is_put_back_from_the_timeline(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _kept()
        litter_id = _litter()
        _post(
            client,
            f"/animals/{animal_id}/events",
            {
                "type": "feed",
                "feeder": f"litter:{litter_id}",
                "prey_state": "live",
                "accepted": "false",
            },
        )
        with session_scope() as session:
            event_id = session.scalar(select(Event.id))
        before = client.get(f"/animals/{animal_id}/events")

        response = _post(client, f"/events/{event_id}/put-back", {"back": "timeline"})
        after = client.get(f"/animals/{animal_id}/events")
        again = _post(client, f"/events/{event_id}/put-back", {})

    assert "Put it back" in before.text
    assert response.status_code == HTTPStatus.SEE_OTHER
    assert response.headers["location"].endswith(f"/animals/{animal_id}/events")
    assert [one.reason for one in _movements()] == [StockReason.FEED, StockReason.RETURN]
    assert "Put it back" not in after.text
    assert "put back" in after.text
    assert "reason=not_back" in again.headers["location"]


def test_removing_a_feed_from_the_timeline_gives_the_stock_back(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _kept()
        litter_id = _litter()
        _post(
            client,
            f"/animals/{animal_id}/events",
            {"type": "feed", "feeder": f"litter:{litter_id}", "accepted": "true"},
        )
        with session_scope() as session:
            event_id = session.scalar(select(Event.id))

        response = _post(client, f"/events/{event_id}/delete", {})

    assert response.status_code == HTTPStatus.SEE_OTHER
    assert _movements() == []


def test_the_overview_says_when_the_records_count_to_less_than_nothing(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        with session_scope() as session:
            feeder = session.scalar(
                select(FeederSpecies).where(FeederSpecies.code == "blaptica_dubia")
            )
            assert feeder is not None
            medium = session.scalar(
                select(FeederItem).where(
                    FeederItem.species_id == feeder.id, FeederItem.size_code == "m"
                )
            )
            assert medium is not None
            colony = Colony(
                name="Dubia A",
                kind=ColonyKind.ROACH,
                species_id=feeder.id,
                founded_at=local_today(),
                active=True,
            )
            session.add(colony)
            session.flush()
            feeders.record(session, colony, medium, -40, StockReason.FEED)

        page = client.get("/")

    assert "Dubia roach" in page.text
    assert "Less than nothing" in page.text
    assert "Count the bin and write the difference down." in page.text


def test_the_overview_says_nothing_about_feeders_nobody_keeps(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        page = client.get("/")

    assert "Less than nothing" not in page.text
    assert "Running low" not in page.text


def test_a_feed_written_afterwards_lands_on_its_day(build_client: ClientFactory) -> None:
    from app.i18n import get_timezone, local_day

    with build_client(env=ENGLISH) as client:
        animal_id = _kept()
        litter_id = _litter(days_old=20)
        three_days_ago = local_today() - timedelta(days=3)
        when = f"{three_days_ago.isoformat()}T19:30"

        response = _post(
            client,
            f"/animals/{animal_id}/events",
            {
                "type": "feed",
                "feeder": f"litter:{litter_id}",
                "count": "1",
                "accepted": "true",
                "when": when,
            },
        )
        page = client.get(response.headers["location"])
        future = _post(
            client,
            f"/animals/{animal_id}/events",
            {"type": "feed", "accepted": "true", "when": "2999-01-01T10:00"},
        )
        refused = client.get(future.headers["location"])

    assert "dated=1" in response.headers["location"]
    assert "Recorded for" in page.text
    with session_scope() as session:
        event = session.scalar(select(Event))
        assert event is not None
        assert local_day(event.ts) == three_days_ago
        local = event.ts.astimezone(get_timezone())
        assert (local.hour, local.minute) == (19, 30)
        assert session.scalar(select(func.count()).select_from(Event)) == 1
    moved = _movements()
    assert [(one.delta, one.litter_id) for one in moved] == [(-1, litter_id)]
    assert moved[0].ts == event.ts
    assert "reason=when" in future.headers["location"]
    assert "cannot be in the future" in refused.text


def test_the_feed_form_starts_at_the_last_feed_and_says_what_it_was(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _kept()
        litter_id = _litter(days_old=20)
        _post(
            client,
            f"/animals/{animal_id}/events",
            {"type": "feed", "feeder": f"litter:{litter_id}", "count": "2", "accepted": "true"},
        )
        page = client.get(f"/animals/{animal_id}").text

    assert f'value="litter:{litter_id}" selected' in page
    assert 'name="count" inputmode="numeric" min="1"' in page and 'value="2"' in page
    assert "Last time" in page
    assert page.count("Natal multimammate mouse") >= 3


def test_one_tap_repeats_the_last_feed_from_the_stock(build_client: ClientFactory) -> None:
    from app import feeding
    from app.diet import menu_for

    with build_client(env=ENGLISH) as client:
        animal_id = _kept()
        litter_id = _litter(days_old=20)
        _post(
            client,
            f"/animals/{animal_id}/events",
            {"type": "feed", "feeder": f"litter:{litter_id}", "count": "1", "accepted": "true"},
        )
        with session_scope() as session:
            animal = session.get(Animal, animal_id)
            assert animal is not None
            species = session.get(Species, animal.species_id)
            assert species is not None
            menu = menu_for(session, species)
            choice = feeding.preset(session, animal_id, menu, feeding.offered(session, menu))
            assert choice.source == f"litter:{litter_id}"
            assert choice.count == 1
            meal = feeding.last_meal(session, animal_id)
            assert meal is not None
