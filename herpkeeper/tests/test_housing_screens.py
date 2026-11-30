"""The housing screens: the overview, one cabinet, one rack, one box.

The drawings are checked through their viewBox rather than their rectangles.
A viewBox of the cabinet's own millimetres is the whole premise of the figure,
so if that is right the shapes inside it are on the joiner's drawing too.
"""

from __future__ import annotations

from http import HTTPStatus
from pathlib import Path

import httpx2
import pytest
import yaml
from sqlalchemy import select

from app.db import session_scope
from app.importing import apply_housing
from app.ingress import CSRF_COOKIE
from app.models import Animal, Cabinet, Enclosure, Rack, Species
from tests.conftest import ClientFactory
from tests.test_importing import _document

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


def _build_housing() -> None:
    """Apply the shared document to the client's own database."""
    with session_scope() as session:
        apply_housing(session, _document())


def _occupy(box_code: str, name: str = "Bystrouška") -> int:
    """Put an animal into one place and return that place's id."""
    with session_scope() as session:
        place = session.scalar(select(Enclosure).where(Enclosure.name == box_code))
        species = session.scalar(select(Species).order_by(Species.id))
        assert place is not None
        assert species is not None
        session.add(Animal(uid="PR-9001", name=name, species_id=species.id, enclosure_id=place.id))
        return place.id


def _ids() -> tuple[int, int, int]:
    """Return the ids of the built cabinet, rack and terrarium."""
    with session_scope() as session:
        cabinet = session.scalar(select(Cabinet).where(Cabinet.name == "SA"))
        rack = session.scalar(select(Rack).where(Rack.name == "RA"))
        terrarium = session.scalar(select(Enclosure).where(Enclosure.name == "TA"))
        assert cabinet is not None
        assert rack is not None
        assert terrarium is not None
        return cabinet.id, rack.id, terrarium.id


def _post(client: httpx2.Client, url: str) -> httpx2.Response:
    client.get("/housing")
    token = client.cookies[CSRF_COOKIE]
    return client.post(url, data={"csrf_token": token}, follow_redirects=False)


def test_the_overview_invites_a_description_when_nothing_is_housed(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        response = client.get("/housing")

    assert response.status_code == HTTPStatus.OK
    assert "Nothing is described yet" in response.text


def test_the_overview_draws_the_cabinet_in_its_own_millimetres(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        _build_housing()

        response = client.get("/housing")

    assert response.status_code == HTTPStatus.OK
    assert 'viewBox="0 0 1000 2600"' in response.text
    assert "Skříň A" in response.text
    # Thirty-six boxes in the rack and the terrarium above it.
    assert "0 of 37 places taken" in response.text


def test_the_overview_counts_an_occupied_box(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        _build_housing()
        _occupy("RA-1A")

        response = client.get("/housing")

    assert "1 of 37 places taken" in response.text


def test_a_cabinet_shows_its_compartments_and_links_to_its_rack(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        _build_housing()
        cabinet_id, rack_id, _terrarium_id = _ids()

        response = client.get(f"/housing/cabinets/{cabinet_id}")

    assert response.status_code == HTTPStatus.OK
    assert f'href="/housing/racks/{rack_id}"' in response.text
    assert "šuplíky" in response.text
    assert "TA dno" in response.text
    assert "40 W" in response.text


def test_an_unknown_cabinet_is_not_found(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        response = client.get("/housing/cabinets/4242")

    assert response.status_code == HTTPStatus.NOT_FOUND


def test_a_rack_shows_every_box_of_its_grid(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        _build_housing()
        _cabinet_id, rack_id, _terrarium_id = _ids()

        response = client.get(f"/housing/racks/{rack_id}")

    assert response.status_code == HTTPStatus.OK
    assert 'viewBox="0 0 964 846"' in response.text
    assert "RA-1A" in response.text
    assert "RA-9D" in response.text


def test_an_unknown_rack_is_not_found(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        response = client.get("/housing/racks/4242")

    assert response.status_code == HTTPStatus.NOT_FOUND


def test_a_terrarium_shows_its_floor_its_targets_and_its_upkeep(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        _build_housing()
        _cabinet_id, _rack_id, terrarium_id = _ids()

        response = client.get(f"/housing/enclosures/{terrarium_id}")

    assert response.status_code == HTTPStatus.OK
    # A floor of 964 by 582 mm is 5,610 square centimetres.
    assert "5610 cm²" in response.text
    assert "31 to 32.5" in response.text
    assert "buková drť" in response.text
    assert "every 42 days" in response.text


def test_a_box_names_the_animal_that_lives_in_it(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        _build_housing()
        box_id = _occupy("RA-1A")

        response = client.get(f"/housing/enclosures/{box_id}")

    assert response.status_code == HTTPStatus.OK
    assert "Occupied" in response.text
    assert "shelf 1, column 1" in response.text
    # The box takes its floor from the column it sits in: 234 by 550 mm.
    assert "1287 cm²" in response.text


def _occupy_many(place_code: str, names: list[str]) -> int:
    """Put several animals into one place and return that place's id."""
    with session_scope() as session:
        place = session.scalar(select(Enclosure).where(Enclosure.name == place_code))
        species = session.scalar(select(Species).order_by(Species.id))
        assert place is not None
        assert species is not None
        for index, name in enumerate(names, start=1):
            session.add(
                Animal(
                    uid=f"PV-90{index:02d}",
                    name=name,
                    species_id=species.id,
                    enclosure_id=place.id,
                )
            )
        return place.id


def test_a_terrarium_lists_everyone_who_lives_in_it(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        _build_housing()
        terrarium_id = _occupy_many("TA", ["Hvězdička", "Kája"])

        response = client.get(f"/housing/enclosures/{terrarium_id}")

    assert response.status_code == HTTPStatus.OK
    assert response.text.count('class="occupant"') == 2
    assert "Hvězdička" in response.text
    assert "Kája" in response.text
    assert "PV-9001" in response.text
    assert "PV-9002" in response.text


def test_a_cabinet_names_everyone_in_a_terrarium(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        _build_housing()
        _occupy_many("TA", ["Kulík", "Kulička"])
        cabinet_id, _rack_id, _terrarium_id = _ids()

        response = client.get(f"/housing/cabinets/{cabinet_id}")

    assert response.status_code == HTTPStatus.OK
    assert "Kulík, Kulička" in response.text


def test_a_rack_box_names_everyone_in_it(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        _build_housing()
        _occupy_many("RA-1A", ["Mládě A", "Mládě B"])
        _cabinet_id, rack_id, _terrarium_id = _ids()

        response = client.get(f"/housing/racks/{rack_id}")

    assert response.status_code == HTTPStatus.OK
    assert "Mládě A, Mládě B" in response.text


def test_an_empty_box_says_so(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        _build_housing()
        with session_scope() as session:
            box = session.scalar(select(Enclosure).where(Enclosure.name == "RA-9D"))
            assert box is not None
            box_id = box.id

        response = client.get(f"/housing/enclosures/{box_id}")

    assert response.status_code == HTTPStatus.OK
    assert "Nobody yet." in response.text
    assert "Put an animal here" in response.text


def test_an_unknown_enclosure_is_not_found(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        response = client.get("/housing/enclosures/4242")

    assert response.status_code == HTTPStatus.NOT_FOUND


def test_reading_a_missing_description_says_where_it_looked(
    build_client: ClientFactory, tmp_path: Path
) -> None:
    document = tmp_path / "share" / "housing.yaml"
    with build_client(env=ENGLISH | {"HERPKEEPER_HOUSING_FILE": str(document)}) as client:
        response = _post(client, "/housing/import")

        assert response.status_code == HTTPStatus.SEE_OTHER
        assert response.headers["location"] == "/housing?error=missing"
        page = client.get(response.headers["location"])

    assert "No description found" in page.text


def test_a_broken_description_is_refused_without_changing_anything(
    build_client: ClientFactory, tmp_path: Path
) -> None:
    document = tmp_path / "share" / "housing.yaml"
    document.parent.mkdir(parents=True)
    document.write_text(
        yaml.safe_dump({"version": 1, "cabinets": [{"name": "X"}]}), encoding="utf-8"
    )
    with build_client(env=ENGLISH | {"HERPKEEPER_HOUSING_FILE": str(document)}) as client:
        response = _post(client, "/housing/import")

        assert response.status_code == HTTPStatus.SEE_OTHER
        assert response.headers["location"] == "/housing?error=document"
        with session_scope() as session:
            assert session.scalars(select(Cabinet)).all() == []


def test_reading_a_description_builds_the_housing(
    build_client: ClientFactory, tmp_path: Path
) -> None:
    document = tmp_path / "share" / "housing.yaml"
    document.parent.mkdir(parents=True)
    document.write_text(yaml.safe_dump(_document(), allow_unicode=True), encoding="utf-8")
    with build_client(env=ENGLISH | {"HERPKEEPER_HOUSING_FILE": str(document)}) as client:
        response = _post(client, "/housing/import")

        assert response.status_code == HTTPStatus.SEE_OTHER
        page = client.get(response.headers["location"])

    assert "Skříň A" in page.text
    assert 'viewBox="0 0 1000 2600"' in page.text


@pytest.mark.parametrize(
    ("url", "needle"),
    [("/housing", "Umístění"), ("/housing/cabinets/{cabinet}", "Okruhy")],
)
def test_the_screens_are_translated(build_client: ClientFactory, url: str, needle: str) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "cs"}) as client:
        _build_housing()
        cabinet_id, _rack_id, _terrarium_id = _ids()

        response = client.get(url.format(cabinet=cabinet_id))

    assert response.status_code == HTTPStatus.OK
    assert needle in response.text


def test_the_cabinets_are_drawn_against_one_another(build_client: ClientFactory) -> None:
    """A cabinet 1000 mm wide beside one 2000 mm wide is drawn half as wide."""
    with build_client(env=ENGLISH) as client:
        _build_housing()
        with session_scope() as session:
            session.add(
                Cabinet(name="SB", label="Wide", width_mm=2000, height_mm=2000, panel_mm=18)
            )

        response = client.get("/housing")

    assert "--share: 0.5" in response.text
    assert "--share: 1.0" in response.text


def test_the_overview_names_a_rack_instead_of_drawing_its_boxes(
    build_client: ClientFactory,
) -> None:
    """At the size of a card a box code would be a few pixels tall."""
    with build_client(env=ENGLISH) as client:
        _build_housing()
        cabinet_id, _rack_id, _terrarium_id = _ids()

        overview = client.get("/housing")
        detail = client.get(f"/housing/cabinets/{cabinet_id}")

    assert "RA-1A" not in overview.text
    assert "36 / 0" in overview.text
    assert "RA-1A" in detail.text


def test_a_missing_description_names_what_is_in_the_folder(
    build_client: ClientFactory, tmp_path: Path
) -> None:
    """Wrong name or wrong folder is the same question; this answers both."""
    folder = tmp_path / "share" / "herpkeeper"
    folder.mkdir(parents=True)
    (folder / "herpkeeper-housing.yaml").write_text("version: 1\n", encoding="utf-8")
    document = folder / "housing.yaml"

    with build_client(env=ENGLISH | {"HERPKEEPER_HOUSING_FILE": str(document)}) as client:
        response = _post(client, "/housing/import")
        page = client.get(response.headers["location"])

    assert "No description found" in page.text
    assert "herpkeeper-housing.yaml" in page.text


def test_a_path_the_addon_cannot_reach_says_the_folder_is_empty(
    build_client: ClientFactory, tmp_path: Path
) -> None:
    """A path under the configuration folder is invisible to the add-on."""
    document = tmp_path / "homeassistant" / "share" / "herpkeeper" / "housing.yaml"

    with build_client(env=ENGLISH | {"HERPKEEPER_HOUSING_FILE": str(document)}) as client:
        response = _post(client, "/housing/import")
        page = client.get(response.headers["location"])

    assert "the path has to start with /share" in page.text


def _upload(client: httpx2.Client, content: bytes, name: str = "housing.yaml") -> httpx2.Response:
    client.get("/housing")
    token = client.cookies[CSRF_COOKIE]
    return client.post(
        "/housing/upload",
        data={"csrf_token": token},
        files={"document": (name, content, "application/x-yaml")},
        follow_redirects=False,
    )


def test_a_description_handed_to_the_panel_builds_the_housing(
    build_client: ClientFactory,
) -> None:
    """The way that needs no share, no path and no option."""
    document = yaml.safe_dump(_document(), allow_unicode=True).encode("utf-8")

    with build_client(env=ENGLISH) as client:
        response = _upload(client, document)

        assert response.status_code == HTTPStatus.SEE_OTHER
        page = client.get(response.headers["location"])

    assert "Skříň A" in page.text
    assert 'viewBox="0 0 1000 2600"' in page.text


def test_uploading_the_same_description_twice_changes_nothing(
    build_client: ClientFactory,
) -> None:
    document = yaml.safe_dump(_document(), allow_unicode=True).encode("utf-8")

    with build_client(env=ENGLISH) as client:
        _upload(client, document)
        with session_scope() as session:
            after_first = len(session.scalars(select(Cabinet)).all())
        _upload(client, document)
        with session_scope() as session:
            after_second = len(session.scalars(select(Cabinet)).all())

    assert after_first == after_second == 1


def test_choosing_no_file_says_so(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        response = _upload(client, b"")
        page = client.get(response.headers["location"])

    assert "No file was chosen." in page.text


def test_a_file_that_is_not_a_description_is_refused_whole(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        response = _upload(client, b"cabinets: [ this is not: valid: yaml")
        page = client.get(response.headers["location"])

        with session_scope() as session:
            assert session.scalars(select(Cabinet)).all() == []

    assert "could not be read" in page.text


def test_something_far_too_large_is_refused_without_being_read(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        response = _upload(client, b"x" * (600 * 1024), name="photo.yaml")
        page = client.get(response.headers["location"])

    assert "far larger than a housing description" in page.text


def test_a_description_that_is_not_utf8_is_refused_with_a_reason(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        response = _upload(client, "rooms:\n  - name: chovná\n".encode("cp1250"))
        page = client.get(response.headers["location"])

    assert "Save it as UTF-8." in page.text
