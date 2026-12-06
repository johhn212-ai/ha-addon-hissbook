"""A salad mixed from several plants and sprinkled with a supplement, in one feed."""

from __future__ import annotations

from http import HTTPStatus
from typing import Any

import httpx2
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import diet, feeding
from app import plants as plants_module
from app.db import session_scope
from app.enums import EventType
from app.events import EventError, validate_payload
from app.ingress import CSRF_COOKIE
from app.models import Animal, Event, Plant, Species
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
CZECH = {"HERPKEEPER_LANGUAGE": "cs"}


def _code_id(session: Session, model: type[Species] | type[Plant], code: str) -> int:
    found = session.scalar(select(model).where(model.code == code))
    assert found is not None
    return found.id


def _species(session: Session, code: str) -> Species:
    found = session.scalar(select(Species).where(Species.code == code))
    assert found is not None
    return found


def test_a_bowl_of_two_plants_is_one_feed_of_greens_with_both_named(
    seeded_session: Session,
) -> None:
    polnicek = _code_id(seeded_session, Plant, "valerianella_locusta")
    cabbage = _code_id(seeded_session, Plant, "brassica_rapa_pekinensis")

    prepared = diet.prepare_feed(
        seeded_session,
        _species(seeded_session, "pogona_vitticeps"),
        {"accepted": "true", "plant_ids": [str(polnicek), str(cabbage)], "dusted": ["calcium"]},
    )
    payload = validate_payload(EventType.FEED, prepared)

    assert payload["food_group"] == "greens"
    assert payload["plant_ids"] == [polnicek, cabbage]
    assert payload["dusted"] == ["calcium"]
    assert "Lamb's lettuce" in payload["prey"]
    assert ", " in payload["prey"]
    assert "count" not in payload


def test_what_was_typed_follows_the_plants(seeded_session: Session) -> None:
    polnicek = _code_id(seeded_session, Plant, "valerianella_locusta")

    prepared = diet.prepare_feed(
        seeded_session,
        _species(seeded_session, "testudo_hermanni"),
        {"plant_ids": [polnicek], "prey": "a bit of hay"},
    )

    assert prepared["prey"].endswith(", a bit of hay")


def test_a_plant_the_species_must_not_eat_refuses_the_bowl(seeded_session: Session) -> None:
    buttercups = _code_id(seeded_session, Plant, "ranunculus_spp")

    with pytest.raises(EventError):
        diet.prepare_feed(
            seeded_session,
            _species(seeded_session, "testudo_hermanni"),
            {"plant_ids": [buttercups]},
        )


def test_a_snake_is_never_fed_a_salad(seeded_session: Session) -> None:
    polnicek = _code_id(seeded_session, Plant, "valerianella_locusta")

    with pytest.raises(EventError):
        diet.prepare_feed(
            seeded_session, _species(seeded_session, "python_regius"), {"plant_ids": [polnicek]}
        )


def test_a_plant_that_does_not_exist_is_refused(seeded_session: Session) -> None:
    with pytest.raises(EventError):
        diet.prepare_feed(
            seeded_session, _species(seeded_session, "testudo_hermanni"), {"plant_ids": [999999]}
        )


def test_a_mouse_is_still_not_dusted(seeded_session: Session) -> None:
    prepared = diet.prepare_feed(
        seeded_session,
        _species(seeded_session, "python_regius"),
        {"food_group": "rodent", "dusted": ["calcium"]},
    )

    assert "dusted" not in prepared


def test_the_salad_form_starts_at_the_last_bowl(seeded_session: Session) -> None:
    species = _species(seeded_session, "pogona_vitticeps")
    animal = Animal(uid="PV-0001", species_id=species.id)
    seeded_session.add(animal)
    seeded_session.flush()
    polnicek = _code_id(seeded_session, Plant, "valerianella_locusta")
    feeding.feed(
        seeded_session,
        animal,
        species,
        {"accepted": "true", "plant_ids": [str(polnicek)], "dusted": ["calcium"]},
    )
    feeding.feed(seeded_session, animal, species, {"accepted": "true", "food_group": "insect_hard"})

    preset = feeding.salad_preset(seeded_session, animal.id)

    assert preset.plant_ids == [polnicek]
    assert preset.dusted == ["calcium"]


def _post(client: httpx2.Client, url: str, payload: dict[str, Any]) -> httpx2.Response:
    client.get("/")
    token = client.cookies[CSRF_COOKIE]
    return client.post(url, data={**payload, "csrf_token": token}, follow_redirects=False)


def test_a_bearded_dragon_gets_a_salad_form_and_an_insect_form(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        with session_scope() as session:
            species_id = _code_id(session, Species, "pogona_vitticeps")
            animal = Animal(uid="PV-0001", species_id=species_id)
            session.add(animal)
            session.flush()
            animal_id = animal.id
        page = client.get(f"/animals/{animal_id}")

    assert page.status_code == HTTPStatus.OK
    assert "Insects and other food" in page.text
    assert 'name="plant_ids"' in page.text
    salad = page.text[page.text.index("ql-salad") :]
    assert 'value="insect_hard"' not in salad


def test_a_salad_is_posted_in_one_go(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        with session_scope() as session:
            species_id = _code_id(session, Species, "pogona_vitticeps")
            polnicek = _code_id(session, Plant, "valerianella_locusta")
            cabbage = _code_id(session, Plant, "brassica_rapa_pekinensis")
            animal = Animal(uid="PV-0001", species_id=species_id)
            session.add(animal)
            session.flush()
            animal_id = animal.id
        response = _post(
            client,
            f"/animals/{animal_id}/events",
            {
                "type": "feed",
                "food_group": "greens",
                "plant_ids": [str(polnicek), str(cabbage)],
                "dusted": ["calcium"],
                "accepted": "true",
            },
        )

    assert response.status_code == HTTPStatus.SEE_OTHER
    assert "failed" not in response.headers["location"]
    with session_scope() as session:
        event = session.scalar(select(Event).where(Event.animal_id == animal_id))
        assert event is not None
        assert event.payload["plant_ids"] == [polnicek, cabbage]
        assert event.payload["dusted"] == ["calcium"]


def test_the_animal_list_is_split_by_kind(build_client: ClientFactory) -> None:
    with build_client(env=CZECH) as client:
        with session_scope() as session:
            session.add_all(
                [
                    Animal(uid="PR-0001", species_id=_code_id(session, Species, "python_regius")),
                    Animal(
                        uid="PV-0001", species_id=_code_id(session, Species, "pogona_vitticeps")
                    ),
                    Animal(
                        uid="TH-0001", species_id=_code_id(session, Species, "testudo_hermanni")
                    ),
                ]
            )
        everyone = client.get("/animals")
        lizards = client.get("/animals?group=lizard")

    assert everyone.status_code == HTTPStatus.OK
    snakes = everyone.text.index('id="group-snake"')
    assert (
        snakes
        < everyone.text.index('id="group-lizard"')
        < everyone.text.index('id="group-tortoise"')
    )
    assert "Hadi" in everyone.text
    assert "Suchozemské želvy" in everyone.text
    assert "PV-0001" in lizards.text
    assert "PR-0001" not in lizards.text


def _dragon_and_tortoise(session: Session) -> tuple[int, int]:
    dragon = Animal(uid="PV-0001", species_id=_code_id(session, Species, "pogona_vitticeps"))
    tortoise = Animal(uid="TH-0001", species_id=_code_id(session, Species, "testudo_hermanni"))
    snake = Animal(uid="PR-0001", species_id=_code_id(session, Species, "python_regius"))
    session.add_all([dragon, tortoise, snake])
    session.flush()
    return dragon.id, tortoise.id


def test_the_salad_round_lists_only_the_plant_eaters(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        with session_scope() as session:
            _dragon_and_tortoise(session)
        page = client.get("/feeding/salad")

    assert page.status_code == HTTPStatus.OK
    assert "PV-0001" in page.text
    assert "TH-0001" in page.text
    assert "PR-0001" not in page.text
    assert "Lamb&#39;s lettuce" in page.text or "Lamb's lettuce" in page.text


def test_one_bowl_feeds_a_tortoise_and_a_dragon(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        with session_scope() as session:
            dragon, tortoise = _dragon_and_tortoise(session)
            polnicek = _code_id(session, Plant, "valerianella_locusta")
            dandelion = _code_id(session, Plant, "taraxacum_officinale")
        response = _post(
            client,
            "/feeding/salad",
            {
                "animal_ids": [str(dragon), str(tortoise)],
                "plant_ids": [str(polnicek), str(dandelion)],
                "dusted": ["calcium"],
                "outcome": "taken",
            },
        )
        again = client.get("/feeding/salad")

    assert response.status_code == HTTPStatus.SEE_OTHER
    assert "fed=2" in response.headers["location"]
    with session_scope() as session:
        feeds = list(session.scalars(select(Event).where(Event.type == EventType.FEED)))
        assert {event.animal_id for event in feeds} == {dragon, tortoise}
        for event in feeds:
            assert event.payload["plant_ids"] == [polnicek, dandelion]
            assert event.payload["dusted"] == ["calcium"]
    assert f'name="plant_ids" value="{polnicek}" checked' in again.text


def test_an_animal_that_must_not_eat_the_bowl_is_left_out_and_named(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        with session_scope() as session:
            _, tortoise = _dragon_and_tortoise(session)
            snake = session.scalar(select(Animal).where(Animal.uid == "PR-0001"))
            assert snake is not None
            snake_id = snake.id
            polnicek = _code_id(session, Plant, "valerianella_locusta")
        response = _post(
            client,
            "/feeding/salad",
            {"animal_ids": [str(tortoise), str(snake_id)], "plant_ids": [str(polnicek)]},
        )

    assert "fed=1" in response.headers["location"]
    assert "PR-0001" in response.headers["location"]


def test_a_round_without_a_plant_writes_nothing(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        with session_scope() as session:
            dragon, _ = _dragon_and_tortoise(session)
        response = _post(client, "/feeding/salad", {"animal_ids": [str(dragon)]})

    assert "nothing=1" in response.headers["location"]
    with session_scope() as session:
        assert session.scalar(select(Event).where(Event.type == EventType.FEED)) is None


def test_the_plants_of_the_last_bowls_come_first(seeded_session: Session) -> None:
    species = _species(seeded_session, "pogona_vitticeps")
    offered = plants_module.for_feeding(
        seeded_session, species, diet.menu_for(seeded_session, species).groups
    )
    last = offered[-1].id

    ordered = plants_module.recent_first(offered, [last])

    assert ordered[0].id == last
    assert len(ordered) == len(offered)


def test_a_leopard_tortoise_takes_a_bowl_of_lambs_lettuce_and_chinese_cabbage(
    seeded_session: Session,
) -> None:
    polnicek = _code_id(seeded_session, Plant, "valerianella_locusta")
    cabbage = _code_id(seeded_session, Plant, "brassica_rapa_pekinensis")

    prepared = diet.prepare_feed(
        seeded_session,
        _species(seeded_session, "stigmochelys_pardalis"),
        {"plant_ids": [polnicek, cabbage], "dusted": ["calcium"]},
    )

    assert prepared["plant_ids"] == [polnicek, cabbage]
    assert prepared["dusted"] == ["calcium"]
