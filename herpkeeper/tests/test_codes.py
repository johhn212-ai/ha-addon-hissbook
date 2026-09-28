"""The code on a label, and what happens when one is scanned."""

from __future__ import annotations

from http import HTTPStatus

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import codes
from app.db import session_scope
from app.enums import AnimalStatus
from app.models import Animal, Species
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


def test_the_animal_list_offers_the_box_and_the_sheet(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/animals")

    assert 'action="/scan"' in page.text
    assert 'href="/labels"' in page.text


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
