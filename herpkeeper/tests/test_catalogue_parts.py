"""The catalogue in parts: kept species, feeder animals, plants, substrates, food.

Each part has a list and a card, and a row of tabs above both says where the
keeper is. A card gathers what is written down elsewhere, so these tests write
it down elsewhere - a colony, a purchase, a substrate in a box - and read it
back on the card. Places, colonies and counts are invented.
"""

from __future__ import annotations

import re
from http import HTTPStatus
from typing import Any

import httpx2
import pytest
from sqlalchemy import select

from app import feeders
from app.db import session_scope
from app.enums import (
    ColonyKind,
    DietRole,
    EnclosureKind,
    FoodGroup,
    MaintenanceKind,
    StockReason,
)
from app.ingress import CSRF_COOKIE
from app.models import (
    Colony,
    Enclosure,
    FeederItem,
    FeederSpecies,
    MaintenanceItem,
    Species,
    SpeciesDiet,
    Substrate,
)
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
CZECH = {"HERPKEEPER_LANGUAGE": "cs"}

PARTS = (
    "/catalogue",
    "/catalogue/genes",
    "/catalogue/feeders",
    "/catalogue/plants",
    "/catalogue/substrates",
    "/catalogue/food",
)


def _post(client: httpx2.Client, url: str, payload: dict[str, Any]) -> httpx2.Response:
    client.get("/catalogue")
    token = client.cookies[CSRF_COOKIE]
    return client.post(url, data={**payload, "csrf_token": token}, follow_redirects=False)


def _feeder_id(code: str) -> int:
    with session_scope() as session:
        found = session.scalar(select(FeederSpecies).where(FeederSpecies.code == code))
        assert found is not None
        return found.id


def _substrate_id(code: str) -> int:
    with session_scope() as session:
        found = session.scalar(select(Substrate).where(Substrate.code == code))
        assert found is not None
        return found.id


def _species_id(code: str) -> int:
    with session_scope() as session:
        found = session.scalar(select(Species).where(Species.code == code))
        assert found is not None
        return found.id


def _tabs(page: httpx2.Response) -> list[tuple[str, str | None]]:
    """Return every tab of the catalogue as (address, aria-current)."""
    nav = re.search(r'<nav class="subnav"[^>]*>(.*?)</nav>', page.text, re.S)
    assert nav is not None
    return [
        (href, current)
        for href, current in re.findall(
            r'<a class="subnav-link" href="([^"]+)"(?: aria-current="([^"]+)")?', nav.group(1)
        )
    ]


def _roaches_in_a_bin(count: int) -> int:
    """Buy roaches into a bin of their own and return the bin."""
    with session_scope() as session:
        roach = session.scalar(select(FeederSpecies).where(FeederSpecies.code == "blaptica_dubia"))
        assert roach is not None
        colony = Colony(name="Roach bin", kind=ColonyKind.ROACH, species_id=roach.id, active=True)
        session.add(colony)
        session.flush()
        size = session.scalar(
            select(FeederItem).where(FeederItem.species_id == roach.id, FeederItem.size_code == "m")
        )
        assert size is not None
        feeders.record(session, colony, size, count, StockReason.PURCHASE)
        return colony.id


@pytest.mark.parametrize("address", PARTS)
def test_every_part_carries_the_tabs_and_marks_itself(
    build_client: ClientFactory, address: str
) -> None:
    with build_client(ENGLISH) as client:
        page = client.get(address)

    assert page.status_code == HTTPStatus.OK
    tabs = _tabs(page)
    assert [href for href, _ in tabs] == list(PARTS)
    assert [href for href, current in tabs if current] == [address]
    assert dict(tabs)[address] == "page"


def test_a_card_marks_its_part_but_not_as_this_page(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        feeder = client.get(f"/catalogue/feeders/{_feeder_id('blaptica_dubia')}")
        substrate = client.get(f"/catalogue/substrates/{_substrate_id('cedar')}")
        species = client.get(f"/catalogue/{_species_id('python_regius')}")
        plants = client.get("/catalogue/plants/1")
        gene = client.get("/catalogue/genes/1")
        genes = client.get(f"/catalogue/{_species_id('python_regius')}/genes")

    assert dict(_tabs(feeder))["/catalogue/feeders"] == "true"
    assert dict(_tabs(substrate))["/catalogue/substrates"] == "true"
    assert dict(_tabs(species))["/catalogue"] == "true"
    assert dict(_tabs(plants))["/catalogue/plants"] == "true"
    assert dict(_tabs(gene))["/catalogue/genes"] == "true"
    assert dict(_tabs(genes))["/catalogue/genes"] == "true"


def test_the_tabs_speak_czech(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        page = client.get("/catalogue")

    for words in (
        "Chované druhy",
        "Geny",
        "Krmná zvířata",
        "Rostliny",
        "Substráty",
        "Potrava a doplňky",
    ):
        assert words in page.text


def test_the_species_list_holds_only_the_kept_species(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/catalogue")

    assert "Ball python" in page.text
    assert "Natal multimammate mouse" not in page.text
    assert "Coconut husk chips" not in page.text


def test_the_feeder_list_shows_every_feeder_with_its_stock(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        _roaches_in_a_bin(120)
        page = client.get("/catalogue/feeders")

    assert page.status_code == HTTPStatus.OK
    for name in ("Natal multimammate mouse", "Dubia roach", "Cricket"):
        assert name in page.text
    assert "120 animals in stock" in page.text
    assert "1 colony" in page.text
    assert f'href="/catalogue/feeders/{_feeder_id("blaptica_dubia")}"' in page.text


def test_a_feeder_card_gathers_sizes_stock_colonies_and_who_eats_it(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        colony = _roaches_in_a_bin(75)
        roach = client.get(f"/catalogue/feeders/{_feeder_id('blaptica_dubia')}")
        mouse = client.get(f"/catalogue/feeders/{_feeder_id('mastomys_natalensis')}")

    assert roach.status_code == HTTPStatus.OK
    for size in ("Small nymph", "Medium nymph", "Large nymph", "Adult roach"):
        assert size in roach.text
    assert f'href="/feeders/{colony}"' in roach.text
    assert "Roach bin" in roach.text
    assert ">75<" in roach.text
    # Nobody's menu has a verdict on roaches of their own; the group has them.
    assert "Central bearded dragon" in roach.text
    assert "Take this feeder species away" not in roach.text

    # A rodent's sizes are told by their age in days.
    assert "0 to 6 days old" in mouse.text
    assert "Ball python" in mouse.text
    staple = re.search(r"Staple</span></dt>\s*<dd>(.*?)</dd>", mouse.text, re.S)
    assert staple is not None
    assert "Ball python" in staple.group(1)
    assert "Take this feeder species away" in mouse.text


def test_a_species_with_no_menu_is_counted_on_a_feeder_card(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            python = session.scalar(select(Species).where(Species.code == "python_regius"))
            assert python is not None
            for line in session.scalars(
                select(SpeciesDiet).where(SpeciesDiet.species_id == python.id)
            ):
                session.delete(line)
        mouse = client.get(f"/catalogue/feeders/{_feeder_id('mastomys_natalensis')}")
        food = client.get("/catalogue/food")

    assert "1 species has no menu yet and is offered everything, this too." in mouse.text
    unwritten = re.search(r'<p class="lead">(.*?)</p>', food.text, re.S)
    assert unwritten is not None
    assert "Ball python" in unwritten.group(1)
    assert f"/catalogue/{_species_id('python_regius')}/diet" in unwritten.group(1)


def test_changing_a_feeder_species_returns_to_its_card(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        roach = _feeder_id("blaptica_dubia")
        created = _post(
            client,
            "/catalogue/feeders/new",
            {
                "code": "locust",
                "kind": "cricket",
                "name_en": "Locust",
                "name_cs": "Saranče",
                "food_group": "insect_hard",
            },
        )
        saved = _post(
            client,
            f"/catalogue/feeders/{roach}/edit",
            {
                "code": "blaptica_dubia",
                "name_en": "Dubia",
                "name_cs": "Šváb",
                "food_group": "insect_hard",
            },
        )
        locust = _feeder_id("locust")
        removed = _post(client, f"/catalogue/feeders/{locust}/delete", {})
        card = client.get(saved.headers["location"])

    assert created.status_code == HTTPStatus.SEE_OTHER
    assert created.headers["location"] == f"/catalogue/feeders/{locust}?created=1"
    assert saved.headers["location"] == f"/catalogue/feeders/{roach}?saved=1"
    assert removed.headers["location"] == "/catalogue/feeders?removed=1"
    assert 'role="status"' in card.text


def test_the_substrate_list_counts_how_the_species_rate_each(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/catalogue/substrates")

    assert page.status_code == HTTPStatus.OK
    assert "Coconut husk chips" in page.text
    assert "For every species: never" in page.text
    assert re.search(r'<span class="uid">\d+</span> recommended', page.text)
    assert f'href="/catalogue/substrates/{_substrate_id("cedar")}"' in page.text


def test_a_substrate_card_says_who_rates_it_and_where_it_lies(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            box = Enclosure(name="Tub 7", kind=EnclosureKind.RACK_BOX)
            session.add(box)
            session.flush()
            box_id = box.id
            session.add(
                MaintenanceItem(
                    kind=MaintenanceKind.SUBSTRATE,
                    enclosure_id=box.id,
                    substrate_id=_substrate_id("aspen"),
                )
            )
        aspen = client.get(f"/catalogue/substrates/{_substrate_id('aspen')}")
        cedar = client.get(f"/catalogue/substrates/{_substrate_id('cedar')}")

    assert aspen.status_code == HTTPStatus.OK
    assert "Ball python" in aspen.text
    assert f'href="/housing/enclosures/{box_id}"' in aspen.text
    assert "Tub 7" in aspen.text
    assert "Not rated for:" in aspen.text
    # A place is made of it, so it cannot be taken away from here.
    assert "Take this substrate away" not in aspen.text

    # Cedar's verdict holds for every species nobody said otherwise about.
    assert "for every species" in cedar.text
    assert "Not rated for:" not in cedar.text
    assert "No place has it as its substrate." in cedar.text


def test_changing_a_substrate_returns_to_its_card(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        form = client.get("/catalogue/substrates/new")
        created = _post(
            client,
            "/catalogue/substrates/new",
            {"code": "beech_chips", "name_en": "Beech chips", "name_cs": "Bukové štěpky"},
        )
        beech = _substrate_id("beech_chips")
        saved = _post(
            client,
            f"/catalogue/substrates/{beech}/edit",
            {
                "code": "beech_chips",
                "name_en": "Beech chips, dust free",
                "name_cs": "Bukové štěpky",
            },
        )
        card = client.get(f"/catalogue/substrates/{beech}")
        removed = _post(client, f"/catalogue/substrates/{beech}/delete", {})

    assert form.status_code == HTTPStatus.OK
    assert created.headers["location"] == f"/catalogue/substrates/{beech}?created=1"
    assert saved.headers["location"] == f"/catalogue/substrates/{beech}?saved=1"
    assert "Beech chips, dust free" in card.text
    assert "No species has rated it yet." in card.text
    assert removed.headers["location"] == "/catalogue/substrates?removed=1"


def test_the_food_page_says_who_eats_every_group(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/catalogue/food")
        plants = client.get("/catalogue/plants")

    assert page.status_code == HTTPStatus.OK
    for group in FoodGroup:
        assert f'id="food-{group.value}"' in page.text
    rodents = re.search(r'id="food-rodent">(.*?)</section>', page.text, re.S)
    assert rodents is not None
    assert "Ball python" in rodents.group(1)
    assert "Natal multimammate mouse" in rodents.group(1)
    greens = re.search(r'id="food-greens">(.*?)</section>', page.text, re.S)
    assert greens is not None
    link = re.search(r'href="/catalogue/plants#(plants-greens)"', greens.group(1))
    assert link is not None
    assert f'id="{link.group(1)}"' in plants.text


def test_a_role_the_menus_give_is_shown_under_that_role(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            dragon = session.scalar(select(Species).where(Species.code == "pogona_vitticeps"))
            assert dragon is not None
            line = session.scalar(
                select(SpeciesDiet).where(
                    SpeciesDiet.species_id == dragon.id,
                    SpeciesDiet.food_group == FoodGroup.INSECT_HARD,
                )
            )
            assert line is not None
            role = line.role
        page = client.get("/catalogue/food")

    shelf = re.search(r'id="food-insect_hard">(.*?)</section>', page.text, re.S)
    assert shelf is not None
    label = {
        DietRole.STAPLE: "Staple",
        DietRole.OCCASIONAL: "Now and then",
        DietRole.TREAT: "As a treat",
        DietRole.NEVER: "Never",
    }[role]
    row = re.search(rf"{label}</span></dt>\s*<dd>(.*?)</dd>", shelf.group(1), re.S)
    assert row is not None
    assert "Central bearded dragon" in row.group(1)


def test_the_new_parts_are_on_the_more_page(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/menu")

    for address in ("/catalogue/feeders", "/catalogue/substrates", "/catalogue/food"):
        assert f'class="tile" href="{address}"' in page.text
