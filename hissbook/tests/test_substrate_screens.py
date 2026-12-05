"""The substrate screens as a keeper uses them. Places and animals are invented."""

from __future__ import annotations

from http import HTTPStatus
from typing import Any

import httpx2
from sqlalchemy import select

from app.db import session_scope
from app.enums import EnclosureKind, SubstrateRating
from app.ingress import CSRF_COOKIE
from app.models import Animal, Enclosure, MaintenanceItem, Species, SpeciesSubstrate, Substrate
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


def _post(client: httpx2.Client, url: str, payload: dict[str, Any]) -> httpx2.Response:
    client.get("/")
    token = client.cookies[CSRF_COOKIE]
    return client.post(url, data={**payload, "csrf_token": token}, follow_redirects=False)


def _id(model: type[Species] | type[Substrate], code: str) -> int:
    with session_scope() as session:
        found = session.scalar(select(model).where(model.code == code))
        assert found is not None
        return found.id


def _python_in_a_box() -> int:
    with session_scope() as session:
        place = Enclosure(name="Tub 1", kind=EnclosureKind.RACK_BOX)
        session.add(place)
        session.flush()
        session.add(
            Animal(
                uid="T-0001",
                name="Test",
                species_id=_id(Species, "python_regius"),
                enclosure_id=place.id,
            )
        )
        return place.id


def test_the_species_card_says_what_it_can_be_kept_on(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        card = client.get(f"/catalogue/{_id(Species, 'python_regius')}")

    assert "What it can be kept on" in card.text
    assert "Coconut husk chips" in card.text
    assert "for every species" in card.text
    assert "not the same as unsuitable" in card.text


def test_a_place_warns_about_a_substrate_its_occupant_should_never_be_on(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        place_id = _python_in_a_box()
        form = client.get(f"/housing/enclosures/{place_id}/edit")

        response = _post(
            client,
            f"/housing/enclosures/{place_id}/parts",
            {
                "kind": "substrate",
                "substrate_id": str(_id(Substrate, "sand")),
                "interval_days": "30",
            },
        )
        card = client.get(f"/housing/enclosures/{place_id}")

    assert "Sand on its own · never" in form.text
    assert "Coconut husk chips · recommended" in form.text
    assert response.status_code == HTTPStatus.SEE_OTHER
    assert "Unsuitable for: Ball python" in card.text
    with session_scope() as session:
        part = session.scalar(select(MaintenanceItem))
        assert part is not None
        assert part.substrate_id == _id(Substrate, "sand")


def test_a_substrate_that_is_not_in_the_catalogue_is_refused(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        place_id = _python_in_a_box()

        response = _post(
            client,
            f"/housing/enclosures/{place_id}/parts",
            {"kind": "substrate", "substrate_id": "4242"},
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "Pick the substrate from the catalogue" in response.text


def test_the_ratings_of_a_species_can_be_changed(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        species_id = _id(Species, "pogona_vitticeps")
        coco = _id(Substrate, "coco_chips")
        page = client.get(f"/catalogue/{species_id}/substrates")

        response = _post(
            client,
            f"/catalogue/{species_id}/substrates",
            {f"rating_{coco}": "usable", f"note_{coco}": "Invented for a test."},
        )

    assert "As for every species: never" in page.text
    assert "Not rated" in page.text
    assert response.status_code == HTTPStatus.SEE_OTHER
    with session_scope() as session:
        line = session.scalar(
            select(SpeciesSubstrate).where(
                SpeciesSubstrate.species_id == species_id, SpeciesSubstrate.substrate_id == coco
            )
        )
        assert line is not None
        assert line.rating is SubstrateRating.USABLE


def test_a_keeper_can_add_a_substrate_of_their_own(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        response = _post(
            client,
            "/catalogue/substrates/new",
            {"code": "beech_chips", "name_en": "Beech chips", "name_cs": "Bukové štěpky"},
        )
        listing = client.get("/catalogue/substrates")

    assert response.status_code == HTTPStatus.SEE_OTHER
    assert "Beech chips" in listing.text
    assert "For every species: never" in listing.text


def test_the_code_of_a_shipped_substrate_stays_as_shipped(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        cedar = _id(Substrate, "cedar")
        response = _post(
            client,
            f"/catalogue/substrates/{cedar}/edit",
            {"code": "renamed", "name_en": "Cedar", "default_rating": "never"},
        )

    assert response.status_code == HTTPStatus.SEE_OTHER
    with session_scope() as session:
        substrate = session.get(Substrate, cedar)
        assert substrate is not None
        assert substrate.code == "cedar"
        assert substrate.customised


def test_a_substrate_in_use_is_not_taken_away(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        place_id = _python_in_a_box()
        aspen = _id(Substrate, "aspen")
        _post(
            client,
            f"/housing/enclosures/{place_id}/parts",
            {"kind": "substrate", "substrate_id": str(aspen)},
        )

        response = _post(client, f"/catalogue/substrates/{aspen}/delete", {})

    assert response.status_code == HTTPStatus.CONFLICT
