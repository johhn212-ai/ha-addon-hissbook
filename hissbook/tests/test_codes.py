"""The code on a label, and what happens when one is scanned."""

from __future__ import annotations

from http import HTTPStatus

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import codes
from app.db import session_scope
from app.enums import AnimalStatus, EnclosureKind, Sex
from app.models import Animal, Enclosure, Species
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


def _animal(session: Session, uid: str = "PR-0001", **values: object) -> Animal:
    species = session.scalar(select(Species).order_by(Species.id))
    assert species is not None
    animal = Animal(uid=uid, species_id=species.id, **values)  # type: ignore[arg-type]
    session.add(animal)
    session.flush()
    return animal


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("HK:PR-0001", "PR-0001"),
        ("hk:pr-0001", "PR-0001"),
        ("  HK:PR-0001\n", "PR-0001"),
        ("PR-0001", "PR-0001"),
        ("HK: PR-0001", "PR-0001"),
    ],
)
def test_a_code_is_read_however_it_arrives(typed: str, expected: str) -> None:
    """A scanner adds a newline, a keyboard is in whatever case it is in."""
    assert codes.parse_code(typed) == expected


@pytest.mark.parametrize(
    "typed",
    ["", None, "HK:", "8594001234567", "https://example.invalid/PR-0001", "PR0001", "HK:PR-"],
)
def test_something_that_is_not_one_of_our_codes_is_not_read(typed: str | None) -> None:
    assert codes.parse_code(typed) is None


def test_the_code_is_the_identifier_with_the_prefix(seeded_session: Session) -> None:
    animal = _animal(seeded_session)

    assert codes.code_for(animal) == "HK:PR-0001"


def test_a_code_finds_its_animal_and_a_removed_one_finds_nothing(
    seeded_session: Session,
) -> None:
    from datetime import UTC, datetime

    animal = _animal(seeded_session)

    assert codes.find(seeded_session, "HK:PR-0001") is animal

    animal.deleted_at = datetime.now(UTC)
    seeded_session.flush()

    assert codes.find(seeded_session, "HK:PR-0001") is None


def test_the_drawing_carries_no_colour_of_its_own() -> None:
    """The stylesheet decides, as it does for every other drawing here."""
    svg = codes.qr_svg("HK:PR-0001")

    assert "viewBox=" in svg
    assert "#000" not in svg
    assert 'class="qr-mark"' in svg
    assert "width=" not in svg


def test_taking_the_colour_out_leaves_the_drawing_untouched() -> None:
    """The library draws the code; this application only strips what belongs to
    the page. The modules themselves must come through byte for byte."""
    import io

    import segno

    drawn = segno.make("HK:PR-0001", error=codes.ERROR_LEVEL)
    buffer = io.BytesIO()
    drawn.save(
        buffer,
        kind="svg",
        xmldecl=False,
        svgns=False,
        nl=False,
        scale=1,
        border=codes.QUIET_MODULES,
        svgclass=None,
        lineclass="qr-mark",
    )
    original = buffer.getvalue().decode("utf-8")
    ours = codes.qr_svg("HK:PR-0001")

    def path_of(markup: str) -> str:
        return markup.split(' d="', 1)[1].split('"', 1)[0]

    assert path_of(ours) == path_of(original)
    across, _ = drawn.symbol_size(scale=1, border=codes.QUIET_MODULES)
    assert f'viewBox="0 0 {across} {across}"' in ours


def test_a_label_is_coarse_enough_for_a_phone_to_read() -> None:
    """The property that decides whether a sticker works, and the only one
    that can be checked without a camera: how large one module is on paper.

    The label prints the code 22 mm across. A phone camera wants roughly half a
    millimetre per module and this application's codes are short, so the check
    is that the symbol stays small enough for that to hold.
    """
    import segno

    printed_mm = 22
    wanted_module_mm = 0.5

    for uid in ("PR-0001", "PV-99999999", "SP-0042"):
        drawn = segno.make(f"{codes.PREFIX}{uid}", error=codes.ERROR_LEVEL)
        across, _ = drawn.symbol_size(scale=1, border=codes.QUIET_MODULES)
        assert printed_mm / across >= wanted_module_mm, (uid, across)


def test_the_sheet_shows_a_label_for_every_animal_kept(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            _animal(session, "PR-0001", name="Bystrouška")
            _animal(session, "PR-0002", status=AnimalStatus.SOLD)

        page = client.get("/labels")

    assert page.status_code == HTTPStatus.OK
    assert "PR-0001" in page.text
    assert "Bystrouška" in page.text
    # Sold: no longer here, no label.
    assert "PR-0002" not in page.text


def test_the_sheet_can_be_asked_for_the_ones_that_are_gone_too(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            _animal(session, "PR-0002", status=AnimalStatus.SOLD)

        page = client.get("/labels?all=1")

    assert "PR-0002" in page.text


def test_the_sheet_can_be_narrowed_to_one_species(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            _animal(session, "PR-0001")
            other = session.scalar(select(Species).where(Species.code == "pogona_vitticeps"))
            assert other is not None
            session.add(Animal(uid="PV-0001", species_id=other.id))
            wanted = other.id

        page = client.get(f"/labels?species_id={wanted}")

    assert "PV-0001" in page.text
    assert "PR-0001" not in page.text


def test_a_scanned_code_opens_the_animal(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            animal = _animal(session)
            animal_id = animal.id

        response = client.get("/scan?code=HK:PR-0001", follow_redirects=False)

    assert response.status_code == HTTPStatus.SEE_OTHER
    assert response.headers["location"].endswith(f"/animals/{animal_id}")


def test_a_code_from_this_collection_that_names_nobody_says_so(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            _animal(session)

        response = client.get("/scan?code=HK:PR-0099", follow_redirects=False)

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert "no animal has that identifier" in response.text


def test_a_barcode_off_a_feed_bag_is_told_apart_from_one_of_ours(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            _animal(session)

        response = client.get("/scan?code=8594001234567", follow_redirects=False)

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert "not a code from this collection" in response.text
    assert "carries the place's name, like HK:T1" in response.text


def test_the_animal_list_offers_the_sheet_and_the_box_at_the_top_reads_it(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/animals")

    assert 'href="/labels"' in page.text
    # One box reads a scanned code, the one at the top of every page; the list
    # no longer carries a second one of its own.
    assert page.text.count('action="/find"') == 1
    assert 'action="/scan"' not in page.text


def test_the_sheet_is_laid_out_for_paper_and_not_for_the_screen(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            _animal(session)

        page = client.get("/labels")
        stylesheet = client.get("/static/app.css")

    assert "label-sheet" in page.text
    assert "no-print" in page.text
    assert "@media print" in stylesheet.text
    assert "@page" in stylesheet.text


def _place(name: str, kind: EnclosureKind = EnclosureKind.TERRARIUM) -> int:
    with session_scope() as session:
        place = Enclosure(name=name, kind=kind)
        session.add(place)
        session.flush()
        return place.id


def test_a_place_code_opens_the_place(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        place_id = _place("Terárium obývák")
        response = client.get(
            "/scan", params={"code": "HK:Terárium obývák\n"}, follow_redirects=False
        )
        loose = client.get("/scan", params={"code": "terárium OBÝVÁK"}, follow_redirects=False)

    assert response.status_code == HTTPStatus.SEE_OTHER
    assert response.headers["location"] == f"/housing/enclosures/{place_id}"
    assert loose.headers["location"] == f"/housing/enclosures/{place_id}"


def test_an_animal_code_still_wins_over_a_place_of_the_same_name(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            species = session.scalar(select(Species).where(Species.code == "python_regius"))
            assert species is not None
            animal = Animal(uid="PR-0777", species_id=species.id, sex=Sex.MALE)
            session.add(animal)
            session.flush()
            animal_id = animal.id
        _place("PR-0777")
        response = client.get("/scan", params={"code": "HK:PR-0777"}, follow_redirects=False)

    assert response.headers["location"] == f"/animals/{animal_id}"


def test_the_places_of_a_rack_print_shelf_by_shelf(build_client: ClientFactory) -> None:
    from app import housing_wizard

    with build_client(ENGLISH) as client:
        with session_scope() as session:
            outcome = housing_wizard.build_rack(
                session,
                {
                    "name": "RL",
                    "shelf_count": "2",
                    "column_count": "2",
                    "width_mm": "420",
                    "shelf_pitch_mm": "150",
                    "shelf_thickness_mm": "18",
                    "divider_mm": "18",
                },
            )
            rack_id = outcome.rack.id
        _place("Elsewhere")
        page = client.get("/labels/places", params={"rack_id": rack_id})
        everything = client.get("/labels/places")

    names = ["RL-1A", "RL-1B", "RL-2A", "RL-2B"]
    positions = [page.text.index(f">{name}<") for name in names]
    assert positions == sorted(positions)
    assert "Elsewhere" not in page.text
    assert page.text.count('class="label"') == 4
    assert "Elsewhere" in everything.text
    assert "<svg" in page.text


def test_the_places_of_a_cabinet_include_its_racks(build_client: ClientFactory) -> None:
    from app import housing_wizard

    with build_client(ENGLISH) as client:
        with session_scope() as session:
            outcome = housing_wizard.build_cabinet(
                session,
                {
                    "name": "SL",
                    "width_mm": "1200",
                    "height_mm": "2000",
                    "panel_mm": "18",
                    "plinth_mm": "60",
                    "level_kind": ["rack", "terrarium"],
                    "level_height_mm": ["600", "600"],
                    "level_label": ["", ""],
                    "level_shelves": ["2", ""],
                    "level_columns": ["2", ""],
                },
            )
            cabinet_id = outcome.cabinet.id
        page = client.get("/labels/places", params={"cabinet_id": cabinet_id})

    assert page.text.count('class="label"') == 5
    assert page.text.index(">SL-1-1A<") < page.text.index(">SL-2<")


@pytest.mark.parametrize("query", ["cabinet_id=999", "rack_id=999", "cabinet_id=abc", "rack_id=²"])
def test_a_sheet_for_a_holder_that_is_not_there_is_missing(
    build_client: ClientFactory, query: str
) -> None:
    """Printing every place instead of the one cabinet asked for would waste the paper."""
    with build_client(ENGLISH) as client:
        response = client.get(f"/labels/places?{query}")

    assert response.status_code == HTTPStatus.NOT_FOUND


def test_the_boxes_of_two_racks_are_not_shuffled_together(build_client: ClientFactory) -> None:
    """Every box of the first rack, then every box of the second, as they are stuck on."""
    from app import housing_wizard

    shape = {
        "shelf_count": "2",
        "column_count": "2",
        "width_mm": "420",
        "shelf_pitch_mm": "150",
        "shelf_thickness_mm": "18",
        "divider_mm": "18",
    }
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            housing_wizard.build_rack(session, {**shape, "name": "RA"})
            housing_wizard.build_rack(session, {**shape, "name": "RB"})
        page = client.get("/labels/places")

    names = ["RA-1A", "RA-1B", "RA-2A", "RA-2B", "RB-1A", "RB-1B", "RB-2A", "RB-2B"]
    positions = [page.text.index(f">{name}<") for name in names]
    assert positions == sorted(positions)
