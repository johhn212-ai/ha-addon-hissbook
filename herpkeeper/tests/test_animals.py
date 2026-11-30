"""The animal screens: list, create, edit, delete and the rules that guard them."""

from __future__ import annotations

from http import HTTPStatus
from typing import Any

import httpx2
from sqlalchemy import func, select

from app.db import session_scope
from app.enums import AnimalStatus, Sex, Zygosity
from app.ingress import CSRF_COOKIE
from app.models import Animal, AnimalGene, Gene, Species
from tests.conftest import ClientFactory

Payload = dict[str, Any]


def _species_id(code: str = "python_regius") -> int:
    with session_scope() as session:
        species = session.scalar(select(Species).where(Species.code == code))
        assert species is not None
        return species.id


def _gene_id(name: str) -> int:
    with session_scope() as session:
        gene = session.scalar(select(Gene).where(Gene.name == name))
        assert gene is not None
        return gene.id


def _post(client: httpx2.Client, url: str, payload: Payload) -> httpx2.Response:
    client.get("/")
    token = client.cookies[CSRF_COOKIE]
    return client.post(url, data={**payload, "csrf_token": token}, follow_redirects=False)


def _basic_payload(species_id: int, **overrides: str) -> Payload:
    values: Payload = {
        "species_id": str(species_id),
        "name": "Clever",
        "sex": Sex.FEMALE.value,
        "status": AnimalStatus.BREEDING.value,
        "hatch_precision": "unknown",
        "origin": "own",
    }
    values.update(overrides)
    return values


def _genes(*entries: tuple[str, Zygosity, str]) -> Payload:
    return {
        "gene_id": [str(_gene_id(name)) for name, _, _ in entries],
        "zygosity": [zygosity.value for _, zygosity, _ in entries],
        "probability": [probability for _, _, probability in entries],
    }


def test_the_empty_list_invites_the_first_animal(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        response = client.get("/animals")

    assert response.status_code == HTTPStatus.OK
    assert "Add the first animal" in response.text


def test_an_animal_can_be_created_with_its_genetics(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        payload = _basic_payload(_species_id()) | _genes(
            ("Pastel", Zygosity.SINGLE, ""),
            ("Piebald", Zygosity.HET, ""),
        )

        response = _post(client, "/animals", payload)

        assert response.status_code == HTTPStatus.SEE_OTHER
        detail = client.get(response.headers["location"])

    assert detail.status_code == HTTPStatus.OK
    assert "Pastel het Piebald" in detail.text
    assert "PR-0001" in detail.text


def test_identifiers_run_in_sequence_per_species(build_client: ClientFactory) -> None:
    with build_client() as client:
        species_id = _species_id()
        for _ in range(3):
            _post(client, "/animals", _basic_payload(species_id, name=""))
        listing = client.get("/animals")

    assert "PR-0001" in listing.text
    assert "PR-0003" in listing.text


def test_a_het_on_an_incomplete_dominant_gene_is_refused(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        payload = _basic_payload(_species_id()) | _genes(("Pastel", Zygosity.HET, ""))

        response = _post(client, "/animals", payload)

        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        assert "carried as single or super" in response.text
        with session_scope() as session:
            assert session.scalar(select(func.count(Animal.id))) == 0


def test_a_possible_het_without_a_percentage_is_refused(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        payload = _basic_payload(_species_id()) | _genes(("Piebald", Zygosity.POSSIBLE_HET, ""))

        response = _post(client, "/animals", payload)

        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        assert "between 1 and 99" in response.text


def test_a_probability_on_a_plain_het_is_refused(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        payload = _basic_payload(_species_id()) | _genes(("Piebald", Zygosity.HET, "50"))

        response = _post(client, "/animals", payload)

        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        assert "only to a possible het" in response.text


def test_the_same_gene_twice_is_refused(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        payload = _basic_payload(_species_id()) | _genes(
            ("Pastel", Zygosity.SINGLE, ""),
            ("Pastel", Zygosity.SINGLE, ""),
        )

        response = _post(client, "/animals", payload)

        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        assert "already listed" in response.text


def test_three_genes_of_one_complex_are_refused(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        payload = _basic_payload(_species_id()) | _genes(
            ("Lesser", Zygosity.SINGLE, ""),
            ("Mojave", Zygosity.SINGLE, ""),
            ("Butter", Zygosity.SINGLE, ""),
        )

        response = _post(client, "/animals", payload)

        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        assert "at most two genes" in response.text


def test_editing_saves_the_change(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        species_id = _species_id()
        _post(client, "/animals", _basic_payload(species_id))
        with session_scope() as session:
            animal = session.scalar(select(Animal))
            assert animal is not None
            animal_id, version = animal.id, animal.version

        response = _post(
            client,
            f"/animals/{animal_id}",
            _basic_payload(species_id, name="King", version=str(version)),
        )

        assert response.status_code == HTTPStatus.SEE_OTHER
        with session_scope() as session:
            assert session.scalar(select(Animal.name)) == "King"


def test_a_stale_version_is_refused_with_a_conflict(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        species_id = _species_id()
        _post(client, "/animals", _basic_payload(species_id))
        with session_scope() as session:
            animal = session.scalar(select(Animal))
            assert animal is not None
            animal_id, version = animal.id, animal.version

        _post(
            client,
            f"/animals/{animal_id}",
            _basic_payload(species_id, name="First", version=str(version)),
        )
        response = _post(
            client,
            f"/animals/{animal_id}",
            _basic_payload(species_id, name="Second", version=str(version)),
        )

        assert response.status_code == HTTPStatus.CONFLICT
        with session_scope() as session:
            assert session.scalar(select(Animal.name)) == "First"


def test_removing_an_animal_hides_it_but_keeps_the_row(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        _post(client, "/animals", _basic_payload(_species_id()))
        with session_scope() as session:
            animal_id = session.scalar(select(Animal.id))

        response = _post(client, f"/animals/{animal_id}/delete", {})
        listing = client.get("/animals")
        detail = client.get(f"/animals/{animal_id}")

        assert response.status_code == HTTPStatus.SEE_OTHER
        assert "PR-0001" not in listing.text
        assert detail.status_code == HTTPStatus.NOT_FOUND
        with session_scope() as session:
            assert session.scalar(select(func.count(Animal.id))) == 1


def test_the_filters_narrow_the_list(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        species_id = _species_id()
        _post(client, "/animals", _basic_payload(species_id, name="Breeder"))
        _post(
            client,
            "/animals",
            _basic_payload(species_id, name="Baby", status=AnimalStatus.JUVENILE.value),
        )

        breeding = client.get("/animals?status=breeding")
        searched = client.get("/animals?search=Baby")

    assert "Breeder" in breeding.text
    assert "Baby" not in breeding.text
    assert "Baby" in searched.text
    assert "Breeder" not in searched.text


def test_the_genes_of_an_animal_are_replaced_on_edit(build_client: ClientFactory) -> None:
    with build_client() as client:
        species_id = _species_id()
        _post(
            client,
            "/animals",
            _basic_payload(species_id) | _genes(("Pastel", Zygosity.SINGLE, "")),
        )
        with session_scope() as session:
            animal = session.scalar(select(Animal))
            assert animal is not None
            animal_id, version = animal.id, animal.version

        _post(
            client,
            f"/animals/{animal_id}",
            _basic_payload(species_id, version=str(version))
            | _genes(("Clown", Zygosity.VISUAL, "")),
        )

        with session_scope() as session:
            genes = list(session.scalars(select(AnimalGene)))
            assert len(genes) == 1
            assert genes[0].zygosity is Zygosity.VISUAL


def test_the_day_it_arrived_is_kept_beside_the_hatch_date(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        species_id = _species_id()
        payload = _basic_payload(
            species_id,
            hatch_date="2025-06-01",
            hatch_precision="day",
            acquired_date="2025-09-14",
        )
        response = _post(client, "/animals", payload)
        detail = client.get(response.headers["location"])
        early = _post(
            client,
            "/animals",
            _basic_payload(species_id, hatch_date="2025-06-01", acquired_date="2025-05-01"),
        )
        future = _post(client, "/animals", _basic_payload(species_id, acquired_date="2999-01-01"))

    assert response.status_code == HTTPStatus.SEE_OTHER
    assert "Came to the collection" in detail.text
    assert "September 14, 2025" in detail.text
    assert "It cannot have arrived before it hatched." in early.text
    assert "2999" in future.text and early.status_code != HTTPStatus.SEE_OTHER
    assert future.status_code != HTTPStatus.SEE_OTHER
    with session_scope() as session:
        from app.models import Animal

        kept = session.scalars(select(Animal)).all()
        assert [animal.acquired_date.isoformat() for animal in kept if animal.acquired_date] == [
            "2025-09-14"
        ]
