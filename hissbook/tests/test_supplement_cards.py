"""Supplement cards: what a keeper buys, tied to each species' advice.

The shipped cards are tested for what the catalogue promises: two sources,
both languages, a drawing, and a topic that matches the advice a species
card links from. The editor is tested the way the other catalogue editors
are: a changed card is the keeper's, a removed shipped card stays removed.
"""

from __future__ import annotations

import shutil
from collections.abc import Callable
from http import HTTPStatus
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import httpx2
import pytest
import yaml
from alembic import command
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app import supplement_cards as cards
from app.db import get_engine, session_scope
from app.enums import RecordSource, SupplementTopic
from app.ingress import CSRF_COOKIE
from app.migrate import build_config, upgrade_to_head
from app.models import Species, SpeciesSupplement, SupplementProduct
from app.seeding import (
    PRODUCT_PICTURES_DIR,
    PRODUCTS_FILE,
    SEED_DIR,
    SeedError,
    load_seed,
)
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
CZECH = {"HERPKEEPER_LANGUAGE": "cs"}
SHIPPED = {
    "calcium_plain",
    "calcium_d3",
    "calcium_phosphorus",
    "multivit_retinol",
    "multivit_betacarotene",
    "cuttlebone",
    "thiamine",
    "gut_load",
    "calcium_block_limestone",
    "d3_liquid",
    "water_drops",
    "vitamin_c",
}


def _product(session: Session, code: str) -> SupplementProduct:
    found = session.scalar(select(SupplementProduct).where(SupplementProduct.code == code))
    assert found is not None
    return found


def _species(session: Session, code: str) -> Species:
    found = session.scalar(select(Species).where(Species.code == code))
    assert found is not None
    return found


def _id(code: str) -> int:
    with session_scope() as session:
        return _product(session, code).id


def _post(client: httpx2.Client, url: str, payload: dict[str, Any]) -> httpx2.Response:
    client.get("/")
    token = client.cookies[CSRF_COOKIE]
    return client.post(url, data={**payload, "csrf_token": token}, follow_redirects=False)


# The shipped cards


def test_the_catalogue_ships_the_cards_from_the_research(seeded_session: Session) -> None:
    codes = set(seeded_session.scalars(select(SupplementProduct.code)))

    # Bee pollen rests on a manufacturer and two keeper blogs: not shipped.
    assert codes == SHIPPED


def test_every_shipped_card_rests_on_two_sources_in_both_languages(
    seeded_session: Session,
) -> None:
    for product in seeded_session.scalars(select(SupplementProduct)):
        assert product.source is RecordSource.BUILTIN
        assert product.sources is not None
        assert len(product.sources) >= 2
        assert set(product.name_i18n) == {"cs", "en"}
        for name in ("about", "for_whom", "how", "storage", "label"):
            texts = getattr(product, f"{name}_i18n")
            assert texts is None or set(texts) == {"cs", "en"}
        if product.cautions_i18n is not None:
            assert len(product.cautions_i18n["cs"]) == len(product.cautions_i18n["en"])


def test_the_czech_writes_vitamin_as_the_rest_of_the_catalogue(seeded_session: Session) -> None:
    for product in seeded_session.scalars(select(SupplementProduct)):
        for name in ("name", "about", "for_whom", "how", "storage", "label"):
            texts = getattr(product, f"{name}_i18n") or {}
            assert "vitamín" not in texts.get("cs", "").lower()


def test_each_card_answers_the_topic_it_names(seeded_session: Session) -> None:
    topics = {
        product.code: product.topic for product in seeded_session.scalars(select(SupplementProduct))
    }

    assert topics["calcium_plain"] is SupplementTopic.CALCIUM
    assert topics["cuttlebone"] is SupplementTopic.CALCIUM
    assert topics["calcium_d3"] is SupplementTopic.D3
    assert topics["d3_liquid"] is SupplementTopic.D3
    assert topics["multivit_retinol"] is SupplementTopic.MULTIVITAMIN
    assert topics["thiamine"] is SupplementTopic.THIAMINE
    assert topics["gut_load"] is SupplementTopic.GUT_LOAD
    assert topics["water_drops"] is None
    assert topics["vitamin_c"] is SupplementTopic.VITAMIN_C


def test_every_card_has_its_drawing(seeded_session: Session) -> None:
    for product in seeded_session.scalars(select(SupplementProduct)):
        assert product.picture
        drawing = PRODUCT_PICTURES_DIR / product.picture
        data = drawing.read_bytes()
        root = ElementTree.fromstring(data)  # noqa: S314 - our own files
        assert root.tag == "{http://www.w3.org/2000/svg}svg"
        assert len(data) < 16 * 1024
        assert b"<script" not in data
        assert b"href" not in data


def test_the_water_drops_card_carries_no_borrowed_warnings(seeded_session: Session) -> None:
    drops = _product(seeded_session, "water_drops")
    multivit = _product(seeded_session, "multivit_retinol")

    # The warnings came from guinea pig sources; the fridge from a frog shop.
    assert drops.cautions_i18n is None
    assert multivit.storage_i18n is not None
    assert "fridge" not in multivit.storage_i18n["en"]


# The shelves and links


def test_the_shelves_follow_the_topics_and_end_with_the_rest(seeded_session: Session) -> None:
    shelves = cards.shelves(seeded_session)

    assert [shelf.topic for shelf in shelves] == [*SupplementTopic, None]
    calcium = shelves[0]
    assert {product.code for product in calcium.products} == {
        "calcium_plain",
        "calcium_phosphorus",
        "cuttlebone",
        "calcium_block_limestone",
    }


def test_a_card_is_suggested_only_to_the_groups_it_names(seeded_session: Session) -> None:
    gecko = _species(seeded_session, "eublepharis_macularius")
    tortoise = _species(seeded_session, "testudo_hermanni")
    gecko_cards = {
        p.code for p in cards.for_species(seeded_session, gecko)[SupplementTopic.CALCIUM]
    }
    tortoise_cards = {
        p.code for p in cards.for_species(seeded_session, tortoise)[SupplementTopic.CALCIUM]
    }

    assert gecko_cards == {"calcium_plain"}
    assert tortoise_cards == {"calcium_plain", "cuttlebone", "calcium_block_limestone"}
    # Drops the sources keep for a vet are suggested to nobody.
    assert {p.code for p in cards.for_species(seeded_session, gecko)[SupplementTopic.D3]} == {
        "calcium_d3"
    }


def test_a_card_lists_the_species_told_to_have_it(seeded_session: Session) -> None:
    card = cards.card_of(seeded_session, _product(seeded_session, "calcium_plain"))
    codes = {entry.species.code for entry in card.given}

    assert "pogona_vitticeps" in codes
    # A corn snake eats whole prey and is told calcium is not needed.
    assert "pantherophis_guttatus" not in codes
    blocks = cards.card_of(seeded_session, _product(seeded_session, "calcium_block_limestone"))
    assert {entry.species.group.value for entry in blocks.given} <= {"tortoise", "turtle"}
    assert {other.code for other in card.others} == {
        "calcium_phosphorus",
        "cuttlebone",
        "calcium_block_limestone",
    }


def test_a_card_with_no_topic_lists_nobody(seeded_session: Session) -> None:
    card = cards.card_of(seeded_session, _product(seeded_session, "water_drops"))

    assert card.given == []
    assert card.others == []


def test_the_vitamin_c_card_is_for_the_guinea_pig_alone(seeded_session: Session) -> None:
    card = cards.card_of(seeded_session, _product(seeded_session, "vitamin_c"))

    assert [given.species.code for given in card.given] == ["cavia_porcellus"]
    assert card.cautions("cs")
    # The other small mammals make their own and are told nothing about it.
    told = set(
        seeded_session.scalars(
            select(Species.code)
            .join(SpeciesSupplement, SpeciesSupplement.species_id == Species.id)
            .where(SpeciesSupplement.topic == SupplementTopic.VITAMIN_C)
        )
    )
    assert told == {"cavia_porcellus"}


# The seed


def test_the_seed_runs_twice_without_changing_anything(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        first = load_seed(session)
    with session_scope() as session:
        second = load_seed(session)

    assert first.products_added == len(SHIPPED)
    assert not second.changed


def _seed_with(tmp_path: Path, change: Callable[[dict[str, Any]], None]) -> Path:
    directory = tmp_path / "seed"
    shutil.copytree(SEED_DIR, directory)
    rows = yaml.safe_load((directory / PRODUCTS_FILE).read_text(encoding="utf-8"))
    change(next(row for row in rows if row["code"] == "calcium_plain"))
    (directory / PRODUCTS_FILE).write_text(
        yaml.safe_dump(rows, allow_unicode=True), encoding="utf-8"
    )
    return directory


@pytest.mark.parametrize(
    ("change", "match"),
    [
        (lambda row: row.update(sources=row["sources"][:1]), "fewer than two sources"),
        (lambda row: row["about"].pop("cs"), "not in both languages"),
        (lambda row: row["cautions"]["cs"].pop(), "do not pair up"),
        (lambda row: row.update(topic="iron"), "not one it knows"),
        (lambda row: row.update(picture="none.svg"), "not shipped"),
        (lambda row: row.pop("name"), "no name"),
        (lambda row: row.pop("groups"), "no list of groups"),
        (lambda row: row.update(groups=["bird"]), "not one it knows"),
    ],
)
def test_a_card_the_seed_cannot_trust_is_refused(
    isolated_database: Path,
    tmp_path: Path,
    change: Callable[[dict[str, Any]], None],
    match: str,
) -> None:
    directory = _seed_with(tmp_path, change)
    upgrade_to_head()

    with session_scope() as session, pytest.raises(SeedError, match=match):
        load_seed(session, directory)


def test_a_card_the_keeper_changed_keeps_their_words(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
        product = _product(session, "cuttlebone")
        form = cards.form_of(product, "en")
        data = {
            "code": form.code,
            "name_cs": form.name_cs,
            "name_en": form.name_en,
            "topic": form.topic.value if form.topic else "",
            "groups": form.groups,
            **form.texts,
            "about": "Our own words.",
            "cautions": "One.\nTwo.",
            "sources_text": form.sources_text,
        }
        parsed = cards.parse_form(data)
        assert parsed.valid
        cards.write(product, parsed, "en")
        product.picture = None
    with session_scope() as session:
        report = load_seed(session)
        product = _product(session, "cuttlebone")

        assert report.products_updated == 1
        assert product.customised
        assert product.about_i18n is not None
        assert product.about_i18n["en"] == "Our own words."
        assert product.about_i18n["cs"].startswith("Vnitřní schránka sépie")
        assert product.cautions_i18n is not None
        assert product.cautions_i18n["en"] == ["One.", "Two."]
        # The drawing follows the file all the same.
        assert product.picture == "cuttlebone.svg"


def test_a_shipped_card_taken_away_stays_away(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
        cards.delete(session, _product(session, "d3_liquid"))
    with session_scope() as session:
        load_seed(session)
        codes = set(session.scalars(select(SupplementProduct.code)))

    assert "d3_liquid" not in codes


def test_the_schema_goes_back_to_before_the_cards(isolated_database: Path) -> None:
    upgrade_to_head()
    engine = get_engine()

    command.downgrade(build_config(engine), "0015")
    with engine.connect() as connection:
        tables = {
            row[0]
            for row in connection.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))
        }
    upgrade_to_head()

    assert "supplement_product" not in tables
    assert "substrate_mix" in tables


# The form


@pytest.mark.parametrize(
    ("data", "field"),
    [
        ({"code": "", "name_en": "X"}, "code"),
        ({"code": "Bad Code", "name_en": "X"}, "code"),
        ({"code": "ok_code"}, "name_cs"),
        ({"code": "ok_code", "name_en": "X", "topic": "iron"}, "topic"),
        ({"code": "ok_code", "name_en": "X", "about": "x" * 1501}, "about"),
        ({"code": "ok_code", "name_en": "X", "cautions": "\n".join(["a"] * 13)}, "cautions"),
        ({"code": "ok_code", "name_en": "X", "cautions": "x" * 401}, "cautions"),
        ({"code": "ok_code", "name_en": "X", "groups": ["bird"]}, "groups"),
    ],
)
def test_the_card_form_refuses_what_it_cannot_store(data: dict[str, str], field: str) -> None:
    assert field in cards.parse_form(data).errors


# The screens


def test_the_food_page_shelves_the_cards(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        page = client.get("/catalogue/food")

    assert page.status_code == HTTPStatus.OK
    assert 'id="products"' in page.text
    assert "supplements/cuttlebone.svg" in page.text
    assert "Sépiová kost" in page.text


def test_a_card_reads_in_both_languages(build_client: ClientFactory) -> None:
    card_id = None
    with build_client(ENGLISH) as client:
        card_id = _id("calcium_d3")
        english = client.get(f"/catalogue/supplements/{card_id}")
    with build_client(CZECH) as client:
        czech = client.get(f"/catalogue/supplements/{card_id}")

    assert english.status_code == HTTPStatus.OK
    assert "Calcium with vitamin D3" in english.text
    assert "Never put it in a free-access dish" in english.text
    assert "Veiled chameleon" in english.text
    assert "Vápník s vitaminem D3" in czech.text
    assert "Na etiketě" in czech.text


def test_the_species_card_points_to_what_to_buy(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            dragon_id = _species(session, "pogona_vitticeps").id
            snake_id = _species(session, "pantherophis_guttatus").id
        dragon = client.get(f"/catalogue/{dragon_id}")
        snake = client.get(f"/catalogue/{snake_id}")

    assert "What to buy:" in dragon.text
    assert "Calcium carbonate powder" in dragon.text
    # A limestone block is for chelonians, not for a lizard.
    assert "Calcium blocks and limestone flour" not in dragon.text
    # Nothing to buy where the advice is that it is not needed.
    assert "Calcium carbonate powder" not in snake.text


def test_a_keeper_can_write_change_and_remove_a_card(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        created = _post(
            client,
            "/catalogue/supplements/new",
            {"code": "our_calcium", "name_en": "Our calcium", "topic": "calcium", "about": "Ours."},
        )
        card = client.get(created.headers["location"])
        product_id = _id("our_calcium")
        clash = _post(
            client, "/catalogue/supplements/new", {"code": "our_calcium", "name_en": "Again"}
        )
        shipped_id = _id("calcium_plain")
        renamed = _post(
            client,
            f"/catalogue/supplements/{shipped_id}/edit",
            {"code": "renamed", "name_en": "Plain calcium", "topic": "calcium"},
        )
        removed = _post(client, f"/catalogue/supplements/{product_id}/delete", {})
        gone = client.get(f"/catalogue/supplements/{product_id}")

    assert created.status_code == HTTPStatus.SEE_OTHER
    assert "Our calcium" in card.text
    assert clash.status_code == HTTPStatus.BAD_REQUEST
    assert renamed.status_code == HTTPStatus.SEE_OTHER
    assert removed.headers["location"].endswith("?removed_product=1#products")
    assert gone.status_code == HTTPStatus.NOT_FOUND
    with session_scope() as session:
        shipped = session.get(SupplementProduct, shipped_id)
        assert shipped is not None
        assert shipped.code == "calcium_plain"
        assert shipped.customised


def test_the_card_form_opens_empty_and_filled(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        empty = client.get("/catalogue/supplements/new")
        filled = client.get(f"/catalogue/supplements/{_id('thiamine')}/edit")
        missing = client.get("/catalogue/supplements/9999")

    assert empty.status_code == HTTPStatus.OK
    assert filled.status_code == HTTPStatus.OK
    assert 'value="thiamine"' in filled.text
    assert missing.status_code == HTTPStatus.NOT_FOUND
