"""A species' page read as a care sheet: the figures up top, the sheet, then the tables."""

from __future__ import annotations

import re
from http import HTTPStatus

from sqlalchemy import select

from app.db import session_scope
from app.models import Species
from tests.conftest import ClientFactory
from tests.test_catalogue_screens import ENGLISH, FILLED, _token


def _id(code: str) -> int:
    with session_scope() as session:
        found = session.scalar(select(Species).where(Species.code == code))
        assert found is not None
        return found.id


def test_the_figures_of_the_animal_are_tiles_beside_its_photograph(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        page = client.get(f"/catalogue/{_id('python_regius')}").text

    hero = page[page.index('class="species-hero"') : page.index('class="jump"')]
    assert '<figure class="species-photo">' in hero
    assert "<dt>Grown-up length</dt>" in hero
    assert "<dt>Lives for</dt>" in hero
    assert "<dt>Sheds its skin</dt>" in hero
    assert hero.count('class="fact"') >= 5
    # The listing shows in the head as well as in its own panel below.
    assert "CITES" in hero


def test_every_link_down_the_page_lands_on_a_part_of_it(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get(f"/catalogue/{_id('python_regius')}").text

    nav = page[page.index('class="jump"') :]
    nav = nav[: nav.index("</nav>")]
    targets = re.findall(r'href="#([a-z-]+)"', nav)
    assert "care-overview" in targets
    assert "climate" in targets
    assert "sources" in targets
    for target in targets:
        assert f'id="{target}"' in page, target


def test_the_care_sheet_is_read_before_the_tables(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get(f"/catalogue/{_id('python_regius')}").text

    assert page.index('id="care-overview"') < page.index('id="climate"')
    assert page.index('id="climate"') < page.index('id="diet"')
    assert page.index('id="diet"') < page.index('id="sources"')


def test_a_species_the_keeper_wrote_has_no_photograph_to_leave_room_for(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        client.post(
            "/catalogue/new",
            data={**FILLED, "csrf_token": _token(client, "/catalogue/new")},
        )
        page = client.get(f"/catalogue/{_id('pituophis_catenifer')}")

    assert page.status_code == HTTPStatus.OK
    assert 'class="species-hero no-photo"' in page.text
    # Nothing is written of the sheet yet, so there is no link to it either.
    assert 'href="#care-' not in page.text
    # The question is handed to the script as a string literal, whatever it says.
    assert 'confirm("Take this species away for good?")' in page.text


def test_a_plant_is_laid_out_like_a_species(build_client: ClientFactory) -> None:
    from app.models import Plant

    with build_client(ENGLISH) as client:
        with session_scope() as session:
            plant = session.scalar(select(Plant).where(Plant.code == "plantago_major"))
            assert plant is not None
            plant_id = plant.id
        page = client.get(f"/catalogue/plants/{plant_id}").text

    hero = page[page.index('class="species-hero"') :]
    hero = hero[: hero.index("What each species makes of it")]
    assert '<figure class="species-photo">' in hero
    assert "<h1>" in hero
    assert "<h2>The plant</h2>" in hero
