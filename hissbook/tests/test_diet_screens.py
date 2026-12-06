"""The feed form and the menu editor as a keeper uses them.

What is checked here is that each species is asked only what it can answer: a
tortoise is not offered a mouse, a count or a shed, a bearded dragon is asked
what its crickets were dusted with, and a ball python is offered the sizes of
the rodents in the feeder room.
"""

from __future__ import annotations

import re
from http import HTTPStatus
from typing import Any

import httpx2
from sqlalchemy import select

from app.db import session_scope
from app.enums import FoodGroup, RecordSource
from app.ingress import CSRF_COOKIE
from app.models import Animal, Event, FeederSpecies, SeedDismissal, Species, SpeciesDiet
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


def _animal(code: str, uid: str = "T-0001") -> int:
    with session_scope() as session:
        species = session.scalar(select(Species).where(Species.code == code))
        assert species is not None
        animal = Animal(uid=uid, name="Test", species_id=species.id)
        session.add(animal)
        session.flush()
        return animal.id


def _species_id(code: str) -> int:
    with session_scope() as session:
        species = session.scalar(select(Species).where(Species.code == code))
        assert species is not None
        return species.id


def _post(client: httpx2.Client, url: str, payload: dict[str, Any]) -> httpx2.Response:
    client.get("/")
    token = client.cookies[CSRF_COOKIE]
    return client.post(url, data={**payload, "csrf_token": token}, follow_redirects=False)


def _feeds() -> list[dict[str, Any]]:
    with session_scope() as session:
        return [event.payload for event in session.scalars(select(Event).order_by(Event.id))]


def test_a_tortoise_is_asked_only_what_a_tortoise_can_answer(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _animal("testudo_hermanni")

        page = client.get(f"/animals/{animal_id}")

    assert page.status_code == HTTPStatus.OK
    assert 'value="greens"' in page.text
    assert 'value="rodent"' not in page.text
    assert 'name="count"' not in page.text
    assert 'name="prey_state"' not in page.text
    # A salad is mixed from several plants and may be sprinkled with calcium.
    assert 'name="plant_ids"' in page.text
    assert 'name="dusted"' in page.text
    assert 'value="shed"' not in page.text
    assert "Carapace length in millimetres" in page.text


def test_a_ball_python_is_offered_the_rodent_sizes(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _animal("python_regius")

        page = client.get(f"/animals/{animal_id}")

    assert 'value="rodent"' in page.text
    assert 'value="greens"' not in page.text
    assert "Natal multimammate mouse" in page.text
    assert "Dubia roach" not in page.text
    assert 'name="prey_state"' in page.text
    assert 'name="dusted"' not in page.text
    assert 'max="20"' in page.text


def _prey_choice(text: str) -> str:
    found = re.search(r'<select name="prey_state">(.*?)</select>', text, re.DOTALL)
    assert found is not None
    return found.group(1)


def test_the_prey_state_starts_where_the_animal_was_last_fed(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _animal("python_regius")
        before = client.get(f"/animals/{animal_id}")
        _post(
            client,
            f"/animals/{animal_id}/events",
            {"type": "feed", "accepted": "true", "prey_state": "live"},
        )
        after = client.get(f"/animals/{animal_id}")
        _post(client, f"/animals/{animal_id}/events", {"type": "feed", "accepted": "true"})

    assert '<option value="">' in _prey_choice(before.text)
    assert "selected" not in _prey_choice(before.text)
    assert '<option value="">' not in _prey_choice(after.text)
    assert '<option value="live" selected>' in _prey_choice(after.text)
    assert [feed.get("prey_state") for feed in _feeds()] == ["live", "live"]


def test_a_bearded_dragon_is_asked_about_dusting(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _animal("pogona_vitticeps")

        page = client.get(f"/animals/{animal_id}")

    assert 'name="dusted"' in page.text
    assert 'max="200"' in page.text
    assert "Dubia roach" in page.text
    assert "Natal multimammate mouse" not in page.text


def test_one_tap_on_a_tortoise_records_its_staple_without_a_count(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _animal("testudo_hermanni")

        response = _post(
            client, f"/animals/{animal_id}/events", {"type": "feed", "accepted": "true"}
        )
        page = client.get(response.headers["location"])

    assert _feeds() == [{"accepted": True, "food_group": "greens"}]
    assert "Leafy greens and weeds" in " ".join(page.text.split())


def test_a_mouse_posted_for_a_tortoise_is_refused_with_a_sentence(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _animal("testudo_hermanni")

        response = _post(
            client,
            f"/animals/{animal_id}/events",
            {"type": "feed", "food_group": "rodent", "accepted": "true"},
        )
        page = client.get(response.headers["location"])

    assert "reason=diet" in response.headers["location"]
    assert _feeds() == []
    assert "This species does not eat that." in page.text


def test_dusted_crickets_are_recorded_and_shown(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _animal("pogona_vitticeps")
        _post(
            client,
            f"/animals/{animal_id}/events",
            {
                "type": "feed",
                "food_group": "insect_hard",
                "count": "12",
                "dusted": ["calcium", "d3"],
                "accepted": "true",
            },
        )

        timeline = client.get(f"/animals/{animal_id}/events")

    assert _feeds() == [
        {
            "accepted": True,
            "food_group": "insect_hard",
            "count": 12,
            "dusted": ["calcium", "d3"],
        }
    ]
    text = " ".join(timeline.text.split())
    assert "12\u00d7 Crickets, roaches and locusts" in text
    assert "dusted with calcium, calcium with D3" in text


def test_a_size_is_shown_by_its_name_on_the_timeline(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _animal("python_regius")
        page = client.get(f"/animals/{animal_id}")
        start = page.text.index('name="feeder"')
        item_id = page.text[start:].split('value="item:', 1)[1].split('"', 1)[0]
        _post(
            client,
            f"/animals/{animal_id}/events",
            {"type": "feed", "feeder": f"item:{item_id}", "accepted": "true"},
        )

        card = client.get(f"/animals/{animal_id}")

    assert _feeds()[0]["feeder_item_id"] == int(item_id)
    # The rodents are offered by name, so the first size is the mouse's.
    assert "1\u00d7 Mouse Pinky" in " ".join(card.text.split())


def test_the_timeline_of_a_tortoise_has_no_shed_filter(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        tortoise = _animal("testudo_hermanni", uid="T-0001")
        snake = _animal("python_regius", uid="T-0002")

        tortoise_page = client.get(f"/animals/{tortoise}/events")
        snake_page = client.get(f"/animals/{snake}/events")

    assert 'value="shed"' not in tortoise_page.text
    assert 'value="shed"' in snake_page.text


def test_the_species_card_shows_the_menu(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        card = client.get(f"/catalogue/{_species_id('eublepharis_macularius')}")

    assert "On the menu" in card.text
    assert "Crickets, roaches and locusts" in card.text
    assert "Never" in card.text


def test_the_menu_can_be_changed_from_the_card(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        species_id = _species_id("python_regius")
        form = client.get(f"/catalogue/{species_id}/diet")

        response = _post(
            client,
            f"/catalogue/{species_id}/diet",
            {"role_rodent": "staple", "role_bird": "treat", "note_bird": "Quail chicks."},
        )

    assert form.status_code == HTTPStatus.OK
    assert "Not on the menu" in form.text
    assert response.status_code == HTTPStatus.SEE_OTHER
    with session_scope() as session:
        lines = {
            line.food_group: line
            for line in session.scalars(
                select(SpeciesDiet).where(SpeciesDiet.species_id == species_id)
            )
        }
    assert set(lines) == {FoodGroup.RODENT, FoodGroup.BIRD}
    assert lines[FoodGroup.BIRD].source is RecordSource.OWN
    # The rodent note was posted empty in English, so only that language lost it.
    assert "en" not in (lines[FoodGroup.RODENT].note_i18n or {})
    assert "cs" in (lines[FoodGroup.RODENT].note_i18n or {})


def test_a_line_taken_off_in_the_editor_is_remembered(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        species_id = _species_id("pantherophis_guttatus")

        _post(client, f"/catalogue/{species_id}/diet", {"role_rodent": "staple"})

    with session_scope() as session:
        keys = {row.key for row in session.scalars(select(SeedDismissal))}
    assert keys == {"pantherophis_guttatus.bird", "pantherophis_guttatus.egg"}


def test_a_note_without_a_verdict_is_sent_back(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        species_id = _species_id("python_regius")

        response = _post(
            client,
            f"/catalogue/{species_id}/diet",
            {"role_rodent": "staple", "note_fruit": "Figs."},
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "A note needs a verdict to belong to." in response.text


def test_the_code_of_a_shipped_species_stays_as_shipped(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        species_id = _species_id("pogona_vitticeps")
        form = client.get(f"/catalogue/{species_id}/edit")

        saved = _post(
            client,
            f"/catalogue/{species_id}/edit",
            {
                "code": "renamed_dragon",
                "name_cs": "Agama vousatá",
                "name_en": "Bearded dragon",
                "latin": "Pogona vitticeps",
                "uid_prefix": "PV",
                "group": "lizard",
                "feed_interval_juvenile_days": "1",
                "feed_interval_adult_days": "3",
                "cites": "none",
                "eu_annex": "none",
            },
        )

    assert saved.status_code == HTTPStatus.SEE_OTHER, saved.text
    assert 'name="code" value="pogona_vitticeps"' in form.text
    assert 'type="hidden" name="code"' in form.text
    with session_scope() as session:
        species = session.get(Species, species_id)
        assert species is not None
        assert species.code == "pogona_vitticeps"
        assert species.customised


def test_a_feeder_is_given_what_it_is_eaten_as(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        response = _post(
            client,
            "/catalogue/feeders/new",
            {
                "code": "morio",
                "name_en": "Superworm",
                "kind": "roach",
                "food_group": "insect_soft",
            },
        )

    assert response.status_code == HTTPStatus.SEE_OTHER
    with session_scope() as session:
        feeder = session.scalar(select(FeederSpecies).where(FeederSpecies.code == "morio"))
        assert feeder is not None
        assert feeder.food_group is FoodGroup.INSECT_SOFT


def test_a_feeder_cannot_be_eaten_as_a_salad(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        response = _post(
            client,
            "/catalogue/feeders/new",
            {"code": "lettuce", "name_en": "Lettuce", "kind": "roach", "food_group": "greens"},
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST


def test_a_new_animal_is_offered_the_species_kept_most(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        _animal("pogona_vitticeps", uid="T-0001")
        _animal("pogona_vitticeps", uid="T-0002")
        _animal("python_regius", uid="T-0003")
        dragon = _species_id("pogona_vitticeps")

        page = client.get("/animals/new")

    assert f'<option value="{dragon}" selected' in page.text


def test_the_species_are_offered_in_the_order_of_their_names(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        page = client.get("/animals/new")

    axolotl = page.text.index("Axolotl")
    ball_python = page.text.index("Ball python")
    tortoise = page.text.index("Hermann")
    assert axolotl < ball_python < tortoise
