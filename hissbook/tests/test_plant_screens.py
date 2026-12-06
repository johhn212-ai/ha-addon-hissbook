"""The plant screens as a keeper uses them. Every animal here is invented."""

from __future__ import annotations

from http import HTTPStatus
from typing import Any

import httpx2
from sqlalchemy import select

from app.db import session_scope
from app.enums import PlantVerdict
from app.ingress import CSRF_COOKIE
from app.models import Animal, Plant, SeedDismissal, Species, SpeciesPlant
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


def _post(client: httpx2.Client, url: str, payload: dict[str, Any]) -> httpx2.Response:
    client.get("/")
    token = client.cookies[CSRF_COOKIE]
    return client.post(url, data={**payload, "csrf_token": token}, follow_redirects=False)


def _id(model: type[Species] | type[Plant], code: str) -> int:
    with session_scope() as session:
        found = session.scalar(select(model).where(model.code == code))
        assert found is not None
        return found.id


def _animal(code: str) -> int:
    with session_scope() as session:
        animal = Animal(uid="T-0001", name="Test", species_id=_id(Species, code))
        session.add(animal)
        session.flush()
        return animal.id


def test_the_plant_list_sorts_the_food_from_the_poison(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        page = client.get("/catalogue/plants")

    assert page.status_code == HTTPStatus.OK
    assert "Dandelion" in page.text
    assert "Poisonous: keep them out of the pen" in page.text
    poison = page.text.index("Poisonous: keep them out of the pen")
    assert page.text.index("Foxglove", poison) > poison
    assert page.text.index("Dandelion") < poison


def test_the_catalogue_leads_to_the_plants(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        page = client.get("/catalogue")
        plants = client.get("/catalogue/plants")

    assert 'class="subnav-link" href="/catalogue/plants"' in page.text
    assert "poisonous plants to keep out of a pen" in plants.text


def test_a_plant_card_says_what_each_species_makes_of_it(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        apple = client.get(f"/catalogue/plants/{_id(Plant, 'malus_domestica')}")
        foxglove = client.get(f"/catalogue/plants/{_id(Plant, 'digitalis_purpurea')}")

    assert apple.status_code == HTTPStatus.OK
    assert "Hermann" in apple.text
    assert "Sparingly" in apple.text
    assert "Where this came from" in apple.text
    assert "It harms whatever eats it" in foxglove.text
    assert "What is poisonous" in foxglove.text


def test_a_tortoise_card_lists_its_plants_and_a_snake_card_does_not(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        tortoise = client.get(f"/catalogue/{_id(Species, 'testudo_hermanni')}")
        snake = client.get(f"/catalogue/{_id(Species, 'python_regius')}")

    assert "Which plants it can be fed" in tortoise.text
    assert "Feed freely" in tortoise.text
    assert "Dandelion" in tortoise.text
    assert "Which plants it can be fed" not in snake.text


def test_the_salad_form_offers_the_plants_the_species_may_have(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _animal("testudo_hermanni")
        dandelion = _id(Plant, "taraxacum_officinale")
        buttercups = _id(Plant, "ranunculus_spp")
        page = client.get(f"/animals/{animal_id}")

    assert f'name="plant_ids" value="{dandelion}"' in page.text
    assert f'name="plant_ids" value="{buttercups}"' not in page.text


def test_a_snake_is_suggested_no_plant(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        animal_id = _animal("python_regius")
        page = client.get(f"/animals/{animal_id}")

    assert "<datalist" not in page.text


def test_the_verdicts_of_a_species_can_be_changed(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        species_id = _id(Species, "testudo_hermanni")
        rose = _id(Plant, "rosa_spp")
        page = client.get(f"/catalogue/{species_id}/plants")

        response = _post(
            client,
            f"/catalogue/{species_id}/plants",
            {f"verdict_{rose}": "sparingly", f"note_{rose}": "Invented for a test."},
        )

    assert page.status_code == HTTPStatus.OK
    assert "No verdict" in page.text
    assert response.status_code == HTTPStatus.SEE_OTHER
    assert response.headers["location"].endswith("#plants")
    with session_scope() as session:
        line = session.scalar(
            select(SpeciesPlant).where(
                SpeciesPlant.species_id == species_id, SpeciesPlant.plant_id == rose
            )
        )
        assert line is not None
        assert line.verdict is PlantVerdict.SPARINGLY
        # Every other shipped line was posted back empty, and taken off.
        left = session.scalars(
            select(SpeciesPlant).where(SpeciesPlant.species_id == species_id)
        ).all()
        assert len(left) == 1
        dismissed = session.scalars(select(SeedDismissal)).all()
        assert dismissed


def test_a_verdict_that_is_not_offered_is_refused(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        species_id = _id(Species, "testudo_hermanni")
        rose = _id(Plant, "rosa_spp")
        response = _post(client, f"/catalogue/{species_id}/plants", {f"verdict_{rose}": "often"})

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "Choose one of the offered verdicts." in response.text


def test_a_keeper_can_add_change_and_take_away_a_plant(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        created = _post(
            client,
            "/catalogue/plants/new",
            {
                "code": "fagus_sylvatica",
                "name_en": "Beech",
                "name_cs": "Buk lesní",
                "latin": "Fagus sylvatica",
                "food_group": "greens",
                "parts": "young leaves",
            },
        )
        plant_id = _id(Plant, "fagus_sylvatica")
        card = client.get(f"/catalogue/plants/{plant_id}")
        saved = _post(
            client,
            f"/catalogue/plants/{plant_id}/edit",
            {"code": "fagus_sylvatica", "name_en": "Beech", "food_group": "greens", "toxic": "1"},
        )
        listing = client.get("/catalogue/plants")
        removed = _post(client, f"/catalogue/plants/{plant_id}/delete", {})

    assert created.status_code == HTTPStatus.SEE_OTHER
    assert "Beech" in card.text
    assert "No species has a verdict on this plant yet" in card.text
    assert saved.status_code == HTTPStatus.SEE_OTHER
    assert listing.text.index("Beech") > listing.text.index("Poisonous: keep them out of the pen")
    assert removed.status_code == HTTPStatus.SEE_OTHER
    with session_scope() as session:
        assert session.get(Plant, plant_id) is None
        assert session.scalars(select(SeedDismissal)).all() == []


def test_a_plant_code_already_taken_is_refused(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        response = _post(
            client,
            "/catalogue/plants/new",
            {"code": "rosa_spp", "name_en": "Another rose", "food_group": "flower"},
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "A plant with this code already exists." in response.text


def test_the_code_of_a_shipped_plant_stays_as_shipped(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        rose = _id(Plant, "rosa_spp")
        response = _post(
            client,
            f"/catalogue/plants/{rose}/edit",
            {"code": "renamed", "name_en": "Rose", "food_group": "flower"},
        )

    assert response.status_code == HTTPStatus.SEE_OTHER
    with session_scope() as session:
        plant = session.get(Plant, rose)
        assert plant is not None
        assert plant.code == "rosa_spp"
        assert plant.customised


def test_an_unknown_plant_is_not_found(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        response = client.get("/catalogue/plants/4242")

    assert response.status_code == HTTPStatus.NOT_FOUND
