"""The catalogue of feeder animals: a card for each, with what the sources say.

The shipped cards are tested for what they are for - a keeper looking up a
feeder finds how it is kept and bred, what it holds, its sizes and a picture
with its credit - and for the rule every card rests on: nothing without two
sources. The screens are tested in both languages, and the stock page for
showing only what a colony keeps now that some thirty feeders are shipped.
"""

from __future__ import annotations

import re
import shutil
from collections.abc import Callable
from http import HTTPStatus
from itertools import pairwise
from pathlib import Path
from typing import Any

import httpx2
import pytest
import yaml
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import catalogue_views as views
from app import feeders
from app import species as service
from app.db import session_scope
from app.enums import ColonyKind, FeederKind, FoodGroup, RecordSource
from app.ingress import CSRF_COOKIE
from app.migrate import upgrade_to_head
from app.models import Colony, FeederItem, FeederSpecies
from app.seeding import (
    FEEDER_CARE_SECTIONS,
    FEEDER_PHOTOS_DIR,
    FEEDER_PHOTOS_FILE,
    FEEDER_SPECIES_FILE,
    SEED_DIR,
    SeedError,
    load_seed,
)
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
CZECH = {"HERPKEEPER_LANGUAGE": "cs"}

# The feeders the keeper asked for by name, and a sample of the insects.
ASKED_FOR = (
    "mus_musculus",
    "mastomys_natalensis",
    "rattus_norvegicus",
    "oryctolagus_cuniculus",
    "acheta_domesticus",
    "blaptica_dubia",
    "tenebrio_molitor",
    "hermetia_illucens",
    "drosophila_melanogaster",
)


def _feeder(session: Session, code: str) -> FeederSpecies:
    found = session.scalar(select(FeederSpecies).where(FeederSpecies.code == code))
    assert found is not None
    return found


def _feeder_id(code: str) -> int:
    with session_scope() as session:
        return _feeder(session, code).id


def _post(client: httpx2.Client, url: str, payload: dict[str, Any]) -> httpx2.Response:
    client.get("/")
    token = client.cookies[CSRF_COOKIE]
    return client.post(url, data={**payload, "csrf_token": token}, follow_redirects=False)


# The shipped cards


def test_the_catalogue_ships_the_feeders_asked_for(seeded_session: Session) -> None:
    codes = set(seeded_session.scalars(select(FeederSpecies.code)))

    assert set(ASKED_FOR) <= codes
    assert len(codes) >= 28
    # The cricket whose species the shop did not name stays, for the stock
    # already written against it.
    assert "cricket" in codes


def test_every_shipped_card_is_in_both_languages(seeded_session: Session) -> None:
    for feeder in seeded_session.scalars(select(FeederSpecies)):
        if feeder.care_i18n is None:
            continue
        assert set(feeder.care_i18n) == {"cs", "en"}, feeder.code
        assert set(feeder.care_i18n["cs"]) == set(feeder.care_i18n["en"]), feeder.code
        assert set(feeder.care_i18n["en"]) <= set(FEEDER_CARE_SECTIONS)
        for key in ("tips_i18n", "cautions_i18n"):
            lines = getattr(feeder, key)
            if lines:
                assert len(lines["cs"]) == len(lines["en"]), (feeder.code, key)


def test_every_shipped_card_with_texts_lists_its_sources(seeded_session: Session) -> None:
    for feeder in seeded_session.scalars(select(FeederSpecies)):
        if not (feeder.care_i18n or feeder.tips_i18n or feeder.cautions_i18n or feeder.nutrition):
            continue
        assert feeder.sources is not None, feeder.code
        assert len(feeder.sources) >= 2, feeder.code
        assert all(source["url"].startswith(("https://", "http://")) for source in feeder.sources)


def test_the_nutrition_ranges_read_from_low_to_high(seeded_session: Session) -> None:
    written = 0
    for feeder in seeded_session.scalars(select(FeederSpecies)):
        rows = views.nutrition_rows(feeder.nutrition)
        written += bool(rows)
        for row in rows:
            assert 0 <= row.low <= row.high, (feeder.code, row.key)
    assert written >= 10


def test_a_house_cricket_holds_far_more_phosphorus_than_calcium(seeded_session: Session) -> None:
    nutrition = _feeder(seeded_session, "acheta_domesticus").nutrition

    assert nutrition is not None
    assert nutrition["basis"] == "as_fed"
    assert nutrition["ca_p"] == "1:7"
    assert nutrition["p_mg"][0] > nutrition["ca_mg"][1] * 5


def test_black_soldier_fly_larvae_hold_more_calcium_than_phosphorus(
    seeded_session: Session,
) -> None:
    nutrition = _feeder(seeded_session, "hermetia_illucens").nutrition

    assert nutrition is not None
    assert nutrition["ca_mg"][0] > nutrition["p_mg"][1]


@pytest.mark.parametrize(
    "code", ["mus_musculus", "rattus_norvegicus", "mastomys_natalensis", "oryctolagus_cuniculus"]
)
def test_a_rodent_grows_through_its_sizes_without_a_gap(seeded_session: Session, code: str) -> None:
    feeder = _feeder(seeded_session, code)
    items = feeders.items_of(seeded_session, feeder.id)

    assert feeder.kind is FeederKind.RODENT
    assert items[0].age_from_days == 0
    for before, after in pairwise(items):
        assert before.age_to_days is not None
        assert after.age_from_days == before.age_to_days + 1, (code, after.size_code)
    assert items[-1].age_to_days is None
    # Every day of a litter's life has exactly one size.
    for day in range(400):
        assert feeders.size_for_age(items, day) is not None


def test_a_mastomys_is_adult_from_about_two_months(seeded_session: Session) -> None:
    items = feeders.items_of(seeded_session, _feeder(seeded_session, "mastomys_natalensis").id)

    assert feeders.size_for_age(items, 54).size_code == "weaned"  # type: ignore[union-attr]
    assert feeders.size_for_age(items, 55).size_code == "adult"  # type: ignore[union-attr]


def test_the_sizes_carry_their_length_and_weight(seeded_session: Session) -> None:
    dubia = feeders.items_of(seeded_session, _feeder(seeded_session, "blaptica_dubia").id)
    mouse = feeders.items_of(seeded_session, _feeder(seeded_session, "mus_musculus").id)

    adult = next(item for item in dubia if item.size_code == "adult")
    pinky = next(item for item in mouse if item.size_code == "pinky")
    assert (adult.length_from_mm, adult.length_to_mm) == (34.0, 45.0)
    assert (pinky.weight_from_g, pinky.weight_to_g) == (0.5, 3.0)
    for item in seeded_session.scalars(select(FeederItem)):
        if item.length_from_mm is not None:
            assert item.length_to_mm is not None
            assert item.length_from_mm <= item.length_to_mm
        if item.weight_from_g is not None:
            assert item.weight_to_g is not None
            assert item.weight_from_g <= item.weight_to_g


def test_every_shipped_picture_is_free_and_on_disk(seeded_session: Session) -> None:
    pictured = 0
    for feeder in seeded_session.scalars(select(FeederSpecies)):
        if feeder.photo is None:
            continue
        pictured += 1
        assert feeder.photo["license"] in {"CC0 1.0", "CC BY 4.0"}, feeder.code
        assert feeder.photo["author"]
        assert feeder.photo["source"].startswith("https://")
        assert (FEEDER_PHOTOS_DIR / feeder.photo["file"]).is_file()
    assert pictured >= 25


def test_the_attribution_lists_every_picture() -> None:
    shipped = yaml.safe_load((SEED_DIR / FEEDER_PHOTOS_FILE).read_text(encoding="utf-8"))
    attribution = (FEEDER_PHOTOS_DIR / "ATTRIBUTION.md").read_text(encoding="utf-8")
    on_disk = {path.name for path in FEEDER_PHOTOS_DIR.glob("*.webp")}

    assert {row["file"] for row in shipped.values()} == on_disk
    for row in shipped.values():
        assert f"`{row['file']}`" in attribution
        assert row["author"] in attribution


def test_the_seed_runs_twice_without_changing_anything(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
    with session_scope() as session:
        second = load_seed(session)

    assert not second.changed


def test_a_feeder_the_keeper_changed_keeps_their_words(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
        mouse = _feeder(session, "mus_musculus")
        mouse.care_i18n = {"en": {"about": "Our own mice."}}
        service.mark_customised(mouse)
    with session_scope() as session:
        load_seed(session)
        mouse = _feeder(session, "mus_musculus")

        assert mouse.care_i18n == {"en": {"about": "Our own mice."}}
        # The picture follows the file all the same, as a species' does.
        assert mouse.photo is not None


def _seed_with(tmp_path: Path, change: Callable[[dict[str, Any]], None]) -> Path:
    directory = tmp_path / "seed"
    shutil.copytree(SEED_DIR, directory)
    rows = yaml.safe_load((directory / FEEDER_SPECIES_FILE).read_text(encoding="utf-8"))
    change(next(row for row in rows if row["code"] == "mus_musculus"))
    (directory / FEEDER_SPECIES_FILE).write_text(yaml.safe_dump(rows), encoding="utf-8")
    return directory


@pytest.mark.parametrize(
    ("change", "match"),
    [
        (lambda row: row["care"]["en"].update(diet="Seeds."), "sections it does not know"),
        (lambda row: row["care"]["en"].update(about=""), "an empty section"),
        (lambda row: row.update(tips={"en": "One line."}), "not lists of lines"),
        (lambda row: row.update(nutrition={"basis": "per_bite"}), "basis it does not know"),
        (
            lambda row: row.update(nutrition={"basis": "as_fed", "fat_pct": [9, 4]}),
            "not a range",
        ),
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


# The screens


def test_the_feeder_list_is_shelved_by_food_group(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/catalogue/feeders")

    assert page.status_code == HTTPStatus.OK
    shelves = re.findall(r'<section class="feeder-shelf" id="feeders-([a-z_]+)">', page.text)
    assert shelves == ["rodent", "insect_soft", "insect_hard"]
    assert 'src="/catalogue-assets/feeders/mus_musculus.webp' in page.text
    assert "Bought in batches" in page.text


def test_a_feeder_card_reads_as_a_care_sheet(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        page = client.get(f"/catalogue/feeders/{_feeder_id('acheta_domesticus')}")

    assert page.status_code == HTTPStatus.OK
    text = page.text
    assert "<h1>Cvrček domácí</h1>" in text
    for heading in ("Jak se chová", "Jak se množí", "Než ho zkrmíš", "Pro koho se hodí", "Tipy"):
        assert heading in text
    assert 'id="nutrition"' in text
    assert "Na 100 g, jak se zkrmuje." in text
    assert "68\u201373 %" in text
    assert "Délka" in text
    assert "5\u201310 mm" in text
    assert "Ellyne Geurts" in text
    assert "iNaturalist" in text
    assert "https://geckotime.com/nutritional-value-of-commercially-raised-insects/" in text


def test_a_rodent_card_shows_the_weight_span_of_each_size(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get(f"/catalogue/feeders/{_feeder_id('rattus_norvegicus')}")

    assert "250\u2013900 g" in page.text
    assert "100 days old and older" in page.text
    assert "change them to how fast your own colony grows" in page.text


def test_a_picture_of_the_beetle_says_so(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get(f"/catalogue/feeders/{_feeder_id('zophobas_morio')}")

    assert "The picture shows the adult." in page.text


def test_a_card_with_nothing_verified_says_nothing(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get(f"/catalogue/feeders/{_feeder_id('cricket')}")

    assert page.status_code == HTTPStatus.OK
    assert 'id="nutrition"' not in page.text
    assert 'id="sources"' not in page.text
    assert 'id="tips"' not in page.text


def test_the_card_can_be_written_from_the_form(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        created = _post(
            client,
            "/catalogue/feeders/new",
            {
                "code": "own_roach",
                "kind": "roach",
                "name_en": "Our roach",
                "food_group": "insect_hard",
                "care_about": "A roach from a friend's colony.",
                "tips_text": "Keep it warm.\n\nGive it carrots.",
                "cautions_text": "It climbs.",
                "sources_text": "A friend | https://example.invalid/roach",
            },
        )
        card = client.get(created.headers["location"])
        form = client.get(f"/catalogue/feeders/{_feeder_id('own_roach')}/edit")

    assert created.status_code == HTTPStatus.SEE_OTHER
    assert "A roach from a friend&#39;s colony." in card.text
    assert "Give it carrots." in card.text
    assert "Everything on this card was read in at least two of these." not in card.text
    assert "Keep it warm.\nGive it carrots." in form.text
    with session_scope() as session:
        roach = _feeder(session, "own_roach")
        assert roach.tips_i18n == {"en": ["Keep it warm.", "Give it carrots."]}
        assert roach.sources == [{"title": "A friend", "url": "https://example.invalid/roach"}]


def test_editing_a_card_in_czech_leaves_the_english_alone(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        mouse = _feeder_id("mus_musculus")
        form = client.get(f"/catalogue/feeders/{mouse}/edit")
        saved = _post(
            client,
            f"/catalogue/feeders/{mouse}/edit",
            {
                "code": "mus_musculus",
                "name_cs": "Myš",
                "name_en": "Mouse",
                "food_group": "rodent",
                "care_about": "Naše myši.",
            },
        )

    assert form.status_code == HTTPStatus.OK
    assert "Domestikovaná myš domácí" in form.text
    assert saved.status_code == HTTPStatus.SEE_OTHER
    with session_scope() as session:
        care = _feeder(session, "mus_musculus").care_i18n
    assert care is not None
    assert care["cs"] == {"about": "Naše myši."}
    assert care["en"]["about"].startswith("The domesticated house mouse")


def test_too_many_tips_are_sent_back(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        response = _post(
            client,
            "/catalogue/feeders/new",
            {
                "code": "chatty",
                "kind": "roach",
                "name_en": "Chatty",
                "tips_text": "\n".join(f"Tip {n}" for n in range(20)),
            },
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "Write at most 12 lines." in response.text


def test_the_colony_form_opened_from_a_card_starts_on_that_feeder(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        rat = _feeder_id("rattus_norvegicus")
        page = client.get(f"/feeders/new?species_id={rat}")
        ignored = client.get("/feeders/new?species_id=nonsense")

    assert re.search(rf'<option value="{rat}"\s+selected', page.text)
    assert ignored.status_code == HTTPStatus.OK


def test_the_stock_shows_only_what_a_colony_keeps(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        empty = client.get("/feeders")
        with session_scope() as session:
            rat = _feeder(session, "rattus_norvegicus")
            session.add(
                Colony(
                    name="Rat room", kind=ColonyKind.RODENT_BREEDING, species_id=rat.id, active=True
                )
            )
        kept = client.get("/feeders")

    assert "No colony is kept yet." in empty.text
    assert 'class="panel stock-card"' not in empty.text
    assert kept.text.count('class="panel stock-card"') == 1
    assert "Rat room" in kept.text


def test_the_feeders_are_listed_by_name(seeded_session: Session) -> None:
    names = [row.name_i18n["en"] for row in feeders.species(seeded_session)]

    assert names == sorted(names, key=str.casefold)


def test_every_feeder_is_in_a_food_group(seeded_session: Session) -> None:
    ungrouped = seeded_session.scalar(
        select(func.count()).select_from(FeederSpecies).where(FeederSpecies.food_group.is_(None))
    )
    groups = {row.food_group for row in seeded_session.scalars(select(FeederSpecies))}

    assert ungrouped == 0
    assert groups == {FoodGroup.RODENT, FoodGroup.INSECT_HARD, FoodGroup.INSECT_SOFT}
    assert all(
        row.source is RecordSource.BUILTIN for row in seeded_session.scalars(select(FeederSpecies))
    )
