"""The catalogue screens: the listing, a species card, and writing one down."""

from __future__ import annotations

from http import HTTPStatus

import httpx2
from sqlalchemy import select

from app.db import session_scope
from app.enums import AnimalStatus, ColonyKind, RecordSource, Sex
from app.ingress import CSRF_COOKIE
from app.models import Animal, Colony, FeederSpecies, Species
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
CZECH = {"HERPKEEPER_LANGUAGE": "cs"}

# A species the add-on does not ship, so writing it down is a real addition.
FILLED = {
    "code": "pituophis_catenifer",
    "name_cs": "",
    "name_en": "Gopher snake",
    "latin": "Pituophis catenifer",
    "uid_prefix": "pca",
    "group": "snake",
    "feed_interval_juvenile_days": "5",
    "feed_interval_adult_days": "10",
    "cites": "none",
    "eu_annex": "none",
}


def _token(client: httpx2.Client, path: str = "/catalogue") -> str:
    client.get(path)
    return client.cookies[CSRF_COOKIE]


def _id(code: str) -> int:
    with session_scope() as session:
        found = session.scalar(select(Species).where(Species.code == code))
        assert found is not None
        return found.id


def test_the_catalogue_lists_what_is_kept_and_what_is_fed(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/catalogue")
        food = client.get("/catalogue/feeders")

    assert page.status_code == HTTPStatus.OK
    assert "Ball python" in page.text
    assert "Python regius" in page.text
    assert "Natal multimammate mouse" in food.text


def test_the_catalogue_is_czech_when_asked_in_czech(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        page = client.get("/catalogue")

    assert "Katalog" in page.text
    assert "Krajta královská" in page.text
    assert "Kept animals" not in page.text


def test_the_catalogue_is_in_the_menu(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/")

    assert "/catalogue" in page.text


def test_a_species_card_carries_the_sheet_and_where_it_came_from(
    build_client: ClientFactory,
) -> None:
    with build_client(CZECH) as client:
        page = client.get(f"/catalogue/{_id('python_regius')}")

    assert page.status_code == HTTPStatus.OK
    assert "O druhu" in page.text
    assert "CITES příloha II" in page.text
    assert "Odkud to je" in page.text


def test_an_unknown_species_is_not_found(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/catalogue/99999")

    assert page.status_code == HTTPStatus.NOT_FOUND


def test_a_species_can_be_written_down(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        response = client.post(
            "/catalogue/new",
            data={**FILLED, "csrf_token": _token(client, "/catalogue/new")},
            follow_redirects=False,
        )

    assert response.status_code == HTTPStatus.SEE_OTHER
    with session_scope() as session:
        written = session.scalar(select(Species).where(Species.code == "pituophis_catenifer"))
        assert written is not None
        assert written.uid_prefix == "PCA"
        assert written.source is RecordSource.OWN
        assert written.customised is True


def test_a_code_another_species_answers_to_is_refused(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        response = client.post(
            "/catalogue/new",
            data={
                **FILLED,
                "code": "python_regius",
                "csrf_token": _token(client, "/catalogue/new"),
            },
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "already exists" in response.text


def test_a_mark_another_species_uses_is_refused(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        response = client.post(
            "/catalogue/new",
            data={**FILLED, "uid_prefix": "PR", "csrf_token": _token(client, "/catalogue/new")},
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    with session_scope() as session:
        assert session.scalar(select(Species).where(Species.code == "pituophis_catenifer")) is None


def test_a_weight_range_the_wrong_way_round_is_refused(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        response = client.post(
            "/catalogue/new",
            data={
                **FILLED,
                "adult_weight_g_min": "900",
                "adult_weight_g_max": "100",
                "csrf_token": _token(client, "/catalogue/new"),
            },
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "cannot be above" in response.text


def test_a_species_with_no_name_at_all_is_refused(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        response = client.post(
            "/catalogue/new",
            data={
                **FILLED,
                "name_cs": "",
                "name_en": "",
                "csrf_token": _token(client, "/catalogue/new"),
            },
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "at least one language" in response.text


def test_saving_a_shipped_species_makes_it_the_keepers(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        species_id = _id("python_regius")
        form = client.get(f"/catalogue/{species_id}/edit")
        response = client.post(
            f"/catalogue/{species_id}/edit",
            data={
                "code": "python_regius",
                "name_cs": "Krajta královská",
                "name_en": "Ball python",
                "latin": "Python regius",
                "uid_prefix": "PR",
                "group": "snake",
                "feed_interval_juvenile_days": "7",
                "feed_interval_adult_days": "21",
                "cites": "ii",
                "eu_annex": "b",
                "csrf_token": client.cookies[CSRF_COOKIE],
            },
            follow_redirects=False,
        )

    assert form.status_code == HTTPStatus.OK
    assert response.status_code == HTTPStatus.SEE_OTHER
    with session_scope() as session:
        species = session.get(Species, species_id)
        assert species is not None
        assert species.customised is True
        assert species.feed_interval_adult_days == 21


def test_the_sheet_in_the_other_language_survives_an_edit(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        species_id = _id("python_regius")
        client.post(
            f"/catalogue/{species_id}/edit",
            data={
                "code": "python_regius",
                "name_cs": "Krajta královská",
                "name_en": "Ball python",
                "latin": "Python regius",
                "uid_prefix": "PR",
                "group": "snake",
                "feed_interval_juvenile_days": "7",
                "feed_interval_adult_days": "14",
                "cites": "ii",
                "eu_annex": "b",
                "care_overview": "Moje vlastní věta.",
                "csrf_token": _token(client, f"/catalogue/{species_id}/edit"),
            },
            follow_redirects=False,
        )

    with session_scope() as session:
        species = session.get(Species, species_id)
        assert species is not None
        assert species.care_i18n["cs"]["overview"] == "Moje vlastní věta."
        assert species.care_i18n["en"]["overview"]


def test_a_species_with_animals_cannot_be_taken_away(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        species_id = _id("python_regius")
        with session_scope() as session:
            session.add(Animal(uid="PR-0001", species_id=species_id))

        response = client.post(
            f"/catalogue/{species_id}/delete",
            data={"csrf_token": _token(client, f"/catalogue/{species_id}")},
        )

    assert response.status_code == HTTPStatus.CONFLICT
    with session_scope() as session:
        assert session.get(Species, species_id) is not None


def test_a_feeder_species_can_be_written_down(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        response = client.post(
            "/catalogue/feeders/new",
            data={
                "code": "meriones_unguiculatus",
                "name_cs": "Pískomil",
                "name_en": "Gerbil",
                "latin": "Meriones unguiculatus",
                "kind": "rodent",
                "csrf_token": _token(client, "/catalogue/feeders/new"),
            },
            follow_redirects=False,
        )

    assert response.status_code == HTTPStatus.SEE_OTHER
    with session_scope() as session:
        written = session.scalar(
            select(FeederSpecies).where(FeederSpecies.code == "meriones_unguiculatus")
        )
        assert written is not None
        assert written.source is RecordSource.OWN


def test_how_a_feeder_is_counted_cannot_be_changed(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            feeder = session.scalar(select(FeederSpecies).where(FeederSpecies.code == "cricket"))
            assert feeder is not None
            feeder_id = feeder.id

        client.post(
            f"/catalogue/feeders/{feeder_id}/edit",
            data={
                "code": "cricket",
                "name_en": "Cricket",
                "kind": "rodent",
                "csrf_token": _token(client, f"/catalogue/feeders/{feeder_id}/edit"),
            },
            follow_redirects=False,
        )

    with session_scope() as session:
        feeder = session.get(FeederSpecies, feeder_id)
        assert feeder is not None
        assert feeder.kind.value == "cricket"


def test_a_feeder_species_a_colony_keeps_cannot_be_taken_away(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            feeder = session.scalar(select(FeederSpecies).where(FeederSpecies.code == "cricket"))
            assert feeder is not None
            feeder_id = feeder.id
            session.add(
                Colony(
                    name="Cricket box",
                    kind=ColonyKind.CRICKET_STORAGE,
                    species_id=feeder_id,
                    active=True,
                )
            )

        response = client.post(
            f"/catalogue/feeders/{feeder_id}/delete",
            data={"csrf_token": _token(client)},
        )

    assert response.status_code == HTTPStatus.CONFLICT
    with session_scope() as session:
        assert session.get(FeederSpecies, feeder_id) is not None


def _kept_python() -> None:
    with session_scope() as session:
        species = session.scalar(select(Species).where(Species.code == "python_regius"))
        assert species is not None
        session.add(Animal(uid="CT-0001", species_id=species.id, sex=Sex.FEMALE))


def test_the_catalogue_is_a_grid_of_cards(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/catalogue")

    assert 'class="species-cards"' in page.text
    assert page.text.count('class="species-card"') >= 21


def test_the_catalogue_narrows_to_one_group(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/catalogue?group=tortoise")

    assert "Testudo hermanni" in page.text
    assert "Python regius" not in page.text
    assert 'aria-current="true">Tortoise' in page.text


def test_the_catalogue_shows_only_what_is_kept(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        _kept_python()
        page = client.get("/catalogue?mine=1")

    assert "Python regius" in page.text
    assert "Testudo hermanni" not in page.text
    assert "1 kept" in page.text


def test_a_sold_animal_is_not_kept(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            species = session.scalar(select(Species).where(Species.code == "python_regius"))
            assert species is not None
            session.add(
                Animal(
                    uid="CT-0002",
                    species_id=species.id,
                    sex=Sex.MALE,
                    status=AnimalStatus.SOLD,
                )
            )
        page = client.get("/catalogue?mine=1")

    assert "Python regius" not in page.text
    assert "Nothing in the catalogue matches" in page.text


def test_the_catalogue_finds_a_name_typed_without_accents(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        page = client.get("/catalogue?q=zelva+zelenava")

    assert "Testudo hermanni" in page.text
    assert "Python regius" not in page.text


def test_an_unknown_group_shows_everything(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/catalogue?group=dragon")

    assert page.status_code == 200
    assert "Python regius" in page.text
