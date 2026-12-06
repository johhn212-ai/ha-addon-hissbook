"""The menus around every page, and the pages they lead to that hold no record.

A keeper opens the panel on a phone by an enclosure as often as at a desk, so
the same page has to carry a side menu for a wide screen and a bar at the
bottom for a narrow one, each saying where the keeper is; the box at the top
has to open whatever was typed or scanned into it without a dead end.
"""

from __future__ import annotations

import re
from http import HTTPStatus

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import navigation
from app.db import session_scope
from app.enums import EnclosureKind
from app.models import Animal, Enclosure, Species
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
CZECH = {"HERPKEEPER_LANGUAGE": "cs"}


def _animal(session: Session, uid: str, name: str | None = None) -> int:
    species = session.scalar(select(Species).order_by(Species.id))
    assert species is not None
    animal = Animal(uid=uid, name=name, species_id=species.id)
    session.add(animal)
    session.flush()
    return animal.id


def _place(session: Session, name: str) -> int:
    place = Enclosure(name=name, kind=EnclosureKind.TERRARIUM)
    session.add(place)
    session.flush()
    return place.id


def _marked(page: str, css_class: str, how: str = "(?:page|true)") -> list[str]:
    """Return the addresses of the links of one menu that say they are current."""
    return re.findall(rf'class="{css_class}" href="([^"]+)"[^>]*aria-current="{how}"', page)


@pytest.mark.parametrize(
    ("route_path", "section"),
    [
        ("/", navigation.OVERVIEW),
        ("/animals", navigation.ANIMALS),
        ("/animals/{animal_id}/sale/offer", navigation.ANIMALS),
        ("/labels", navigation.ANIMALS),
        ("/labels/places", navigation.HOUSING),
        ("/housing/new/{kind}", navigation.HOUSING),
        ("/costs", navigation.MONEY),
        ("/genetics/{animal_id}", navigation.GENETICS),
        ("/menu", navigation.MORE),
        ("/new", navigation.NEW),
        ("/health", None),
        ("/static", None),
        (None, None),
    ],
)
def test_a_route_belongs_to_one_part_of_the_panel(
    route_path: str | None, section: str | None
) -> None:
    assert navigation.section_for(route_path) == section


def test_a_section_without_a_button_of_its_own_marks_more() -> None:
    assert navigation.tab_for(navigation.ANIMALS) == navigation.ANIMALS
    assert navigation.tab_for(navigation.NEW) == navigation.NEW
    assert navigation.tab_for(navigation.HOUSING) == navigation.MORE
    assert navigation.tab_for(navigation.MORE) == navigation.MORE
    assert navigation.tab_for(None) is None


def test_every_page_carries_both_menus_and_the_box_at_the_top(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        pages = [client.get(address) for address in ("/", "/animals", "/catalogue", "/costs")]

    for page in pages:
        assert page.status_code == HTTPStatus.OK
        assert 'class="sidenav"' in page.text
        assert 'class="tabbar"' in page.text
        assert 'role="search"' in page.text
        assert 'href="#main"' in page.text
        assert 'id="main"' in page.text


def test_the_menus_mark_where_the_keeper_is(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            animal_id = _animal(session, "PR-0001")
        animal = client.get(f"/animals/{animal_id}")
        housing = client.get("/housing")
        overview = client.get("/")

    assert _marked(animal.text, "sidenav-link") == ["/animals"]
    assert _marked(animal.text, "tab") == ["/animals"]
    # The animal's page is in the animals' part, but it is not the list itself.
    assert _marked(animal.text, "sidenav-link", "page") == []
    assert _marked(animal.text, "sidenav-link", "true") == ["/animals"]
    assert _marked(overview.text, "sidenav-link", "page") == ["/"]
    # Housing has no button at the bottom of a phone; it is reached through More.
    assert _marked(housing.text, "sidenav-link") == ["/housing"]
    assert _marked(housing.text, "tab") == ["/menu"]
    assert _marked(overview.text, "tab") == ["/"]


def test_an_address_no_page_answers_marks_nothing(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        nowhere = client.get("/nowhere", headers={"Accept": "text/html"})
        missing_animal = client.get("/animals/999999", headers={"Accept": "text/html"})

    assert nowhere.status_code == HTTPStatus.NOT_FOUND
    assert "aria-current" not in nowhere.text
    # An animal that is not there is still looked for among the animals.
    assert _marked(missing_animal.text, "sidenav-link") == ["/animals"]


def test_more_leads_to_every_part_and_each_one_opens(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/menu")
        tiles = re.findall(r'<a class="tile" href="([^"]+)"', page.text)
        opened = {address: client.get(address).status_code for address in tiles}

    assert page.status_code == HTTPStatus.OK
    assert len(tiles) == 24
    parts = (
        "/",
        "/animals",
        "/feeding/salad",
        "/feeders",
        "/housing",
        "/catalogue",
        "/costs",
        "/data",
        "/look",
    )
    for address in parts:
        assert address in tiles
    assert all(status == HTTPStatus.OK for status in opened.values()), opened


def test_new_entry_leads_to_forms_that_open(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/new")
        tiles = re.findall(r'<a class="tile" href="([^"]+)"', page.text)
        opened = {address: client.get(address.split("#")[0]) for address in tiles}

    assert page.status_code == HTTPStatus.OK
    assert "New animal" in page.text
    assert len(tiles) == 9
    assert all(response.status_code == HTTPStatus.OK for response in opened.values())
    # A link to a form further down a page lands on it.
    for address, response in opened.items():
        if "#" in address:
            assert f'id="{address.split("#")[1]}"' in response.text, address


def test_the_box_with_nothing_in_it_is_a_page_to_type_in(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        empty = client.get("/find")
        blank = client.get("/find?q=%20%20")

    assert empty.status_code == HTTPStatus.OK
    assert "autofocus" in empty.text
    assert blank.status_code == HTTPStatus.OK


def test_a_code_or_an_identifier_opens_its_animal(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            animal_id = _animal(session, "PR-0007")
        scanned = client.get("/find?q=HK:PR-0007", follow_redirects=False)
        typed = client.get("/find?q=pr-0007", follow_redirects=False)

    assert scanned.status_code == HTTPStatus.SEE_OTHER
    assert scanned.headers["location"] == f"/animals/{animal_id}"
    assert typed.headers["location"] == f"/animals/{animal_id}"


def test_a_place_name_opens_the_place(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            place_id = _place(session, "Terrarium 4")
        response = client.get("/find?q=terrarium%204", follow_redirects=False)

    assert response.status_code == HTTPStatus.SEE_OTHER
    assert response.headers["location"] == f"/housing/enclosures/{place_id}"


def test_a_name_that_one_animal_has_opens_it(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            animal_id = _animal(session, "PR-0011", name="Daisy")
            _animal(session, "PR-0012", name="Rosemary")
        response = client.get("/find?q=dais", follow_redirects=False)

    assert response.headers["location"] == f"/animals/{animal_id}"


def test_a_name_several_animals_share_opens_the_list_narrowed_to_them(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            rose = _animal(session, "PR-0021", name="Rose")
            _animal(session, "PR-0022", name="Rosemary")
            _animal(session, "PR-0023", name="Basil")
        response = client.get("/find?q=Ros", follow_redirects=False)
        listed = client.get(response.headers["location"])
        exact = client.get("/find?q=rose", follow_redirects=False)

    assert response.status_code == HTTPStatus.SEE_OTHER
    assert response.headers["location"] == "/animals?search=Ros"
    assert "PR-0021" in listed.text
    assert "PR-0022" in listed.text
    assert "PR-0023" not in listed.text
    # The whole name of one of them is that animal, not the list.
    assert exact.headers["location"] == f"/animals/{rose}"


def test_something_nothing_matches_still_lands_on_the_list(build_client: ClientFactory) -> None:
    """A barcode off a feed bag is a search that found nothing, not an error."""
    with build_client(ENGLISH) as client:
        response = client.get("/find?q=8594001234567", follow_redirects=False)
        listed = client.get(response.headers["location"])

    assert response.headers["location"] == "/animals?search=8594001234567"
    assert listed.status_code == HTTPStatus.OK


def test_what_is_typed_is_cut_to_the_length_of_the_box(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        response = client.get("/find", params={"q": "x" * 500}, follow_redirects=False)

    assert response.headers["location"] == "/animals?search=" + "x" * 80


def test_the_menus_speak_czech(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        page = client.get("/")
        menu = client.get("/menu")

    assert "Nový zápis" in page.text
    assert "Další" in page.text
    assert "Přeskočit na obsah" in page.text
    assert "Každá část HissBooku na jednom místě." in menu.text


def test_the_shell_stays_off_paper(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        stylesheet = client.get("/static/app.css").text

    printing = stylesheet[stylesheet.index("@media print") :]
    rule = printing[: printing.index("}")]
    for part in (".sidenav", ".topbar", ".tabbar", ".footer", ".skip-link"):
        assert part in rule


def test_the_frame_sets_no_name_a_page_could_be_using() -> None:
    """A variable set in the frame is seen by every page's blocks.

    The side menu was once called ``menu``, and the animal page's feed form,
    which takes the species' menu under that name, was handed the side menu
    instead.
    """
    from app.templating import TEMPLATES_DIR

    frame = (TEMPLATES_DIR / "base.html").read_text(encoding="utf-8")
    names = re.findall(r"{%-?\s*set\s+(\w+)", frame)

    assert names
    assert all(name.startswith("shell_") for name in names), names


def test_a_name_an_animal_and_a_place_share_opens_the_animal(build_client: ClientFactory) -> None:
    """A terrarium is often named after who lives in it; the label still opens the place."""
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            animal_id = _animal(session, "PR-0031", name="Kiwi")
            place_id = _place(session, "Kiwi")
        typed = client.get("/find?q=kiwi", follow_redirects=False)
        scanned = client.get("/find?q=HK:Kiwi", follow_redirects=False)

    assert typed.headers["location"] == f"/animals/{animal_id}"
    assert scanned.headers["location"] == f"/housing/enclosures/{place_id}"


def test_the_empty_box_marks_no_part_of_the_panel(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/find")

    assert _marked(page.text, "sidenav-link") == []
    assert _marked(page.text, "tab") == []


def test_a_name_with_a_hacek_is_found_whatever_its_case(build_client: ClientFactory) -> None:
    """SQLite folds the case of ASCII letters only; Šárka typed as šárka is still Šárka."""
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            sarka = _animal(session, "PR-0041", name="Šárka")
            _place(session, "Šárka")
            _animal(session, "PR-0042", name="Čiko")
            _animal(session, "PR-0043", name="Čikorka")
        whole = client.get("/find?q=šárka", follow_redirects=False)
        part = client.get("/animals?search=čik")
        anything = client.get("/animals?search=%25")

    assert whole.headers["location"] == f"/animals/{sarka}"
    assert "PR-0042" in part.text
    assert "PR-0043" in part.text
    assert "PR-0041" not in part.text
    # A percent sign is a character to look for, not a wildcard.
    assert "PR-0041" not in anything.text
