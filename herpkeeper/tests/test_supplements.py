"""What a species is given of calcium, D3 and the rest, and how a keeper changes it.

The shipped advice is tested for what it is for: a bearded dragon is told to
dust its insects, a corn snake is told it needs nothing on whole prey, and
the garter snake is warned about thiaminase. The editor is tested for what the
diet editor is: one line becomes the keeper's, the rest stay the seed's, and a
line taken off stays off.
"""

from __future__ import annotations

import re
import shutil
from http import HTTPStatus
from pathlib import Path
from typing import Any

import httpx2
import pytest
import yaml
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import species as catalogue
from app import supplements
from app.db import session_scope
from app.enums import RecordSource, SupplementAdvice, SupplementTopic
from app.i18n import gettext
from app.ingress import CSRF_COOKIE
from app.migrate import upgrade_to_head
from app.models import SeedDismissal, Species, SpeciesSupplement
from app.seeding import SEED_DIR, SUPPLEMENT_FILE, SeedError, load_seed
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
CZECH = {"HERPKEEPER_LANGUAGE": "cs"}


def _species(session: Session, code: str) -> Species:
    found = session.scalar(select(Species).where(Species.code == code))
    assert found is not None
    return found


def _lines(session: Session, code: str) -> dict[SupplementTopic, SpeciesSupplement]:
    return {
        line.topic: line for line in supplements.supplements_of(session, _species(session, code))
    }


def _as_posted(form: supplements.SupplementForm) -> dict[str, str]:
    data: dict[str, str] = {}
    for line in form.lines:
        data[f"advice_{line.topic.value}"] = line.advice.value if line.advice else ""
        for name, text in line.texts.items():
            data[f"{name}_{line.topic.value}"] = text
    return data


def _species_id(code: str) -> int:
    with session_scope() as session:
        return _species(session, code).id


def _post(client: httpx2.Client, url: str, payload: dict[str, Any]) -> httpx2.Response:
    client.get("/")
    token = client.cookies[CSRF_COOKIE]
    return client.post(url, data={**payload, "csrf_token": token}, follow_redirects=False)


# The shipped advice


def test_every_shipped_line_rests_on_two_sources_with_a_link(seeded_session: Session) -> None:
    lines = list(seeded_session.scalars(select(SpeciesSupplement)))

    assert len(lines) > 50
    for line in lines:
        assert line.source is RecordSource.BUILTIN
        assert line.sources is not None
        assert len(line.sources) >= 2, line.topic
        assert all(source["url"].startswith(("https://", "http://")) for source in line.sources)


def test_every_shipped_text_is_in_both_languages_and_fits_the_form(
    seeded_session: Session,
) -> None:
    for line in seeded_session.scalars(select(SpeciesSupplement)):
        for name in supplements.TEXTS:
            texts = getattr(line, f"{name}_i18n")
            if texts is None:
                continue
            assert set(texts) == {"cs", "en"}, (line.species_id, line.topic, name)
            assert all(0 < len(text) <= supplements.MAX_TEXT for text in texts.values())


def test_a_bearded_dragon_dusts_its_insects_and_gets_no_d3_under_uvb(
    seeded_session: Session,
) -> None:
    lines = _lines(seeded_session, "pogona_vitticeps")

    assert lines[SupplementTopic.CALCIUM].advice is SupplementAdvice.GIVE
    assert lines[SupplementTopic.CALCIUM].young_i18n == {
        "cs": "Při každém krmení (denně).",
        "en": "Every feeding (daily).",
    }
    assert lines[SupplementTopic.D3].advice is SupplementAdvice.NOT_NEEDED
    assert lines[SupplementTopic.GUT_LOAD].advice is SupplementAdvice.GIVE


@pytest.mark.parametrize(
    "code",
    [
        "python_regius",
        "pantherophis_guttatus",
        "lampropeltis_californiae",
        "boa_constrictor_imperator",
    ],
)
def test_a_snake_on_whole_prey_needs_nothing(seeded_session: Session, code: str) -> None:
    lines = _lines(seeded_session, code)

    assert {line.advice for line in lines.values()} == {SupplementAdvice.NOT_NEEDED}
    assert SupplementTopic.CALCIUM in lines


def test_the_garter_snake_is_warned_about_thiaminase(seeded_session: Session) -> None:
    thiamine = _lines(seeded_session, "thamnophis_sirtalis")[SupplementTopic.THIAMINE]

    assert thiamine.advice is SupplementAdvice.GIVE
    assert thiamine.how_i18n is not None
    assert "goldfish" in thiamine.how_i18n["en"]
    assert "zlatými rybkami" in thiamine.how_i18n["cs"]


def test_a_leopard_gecko_needs_d3_only_without_uvb(seeded_session: Session) -> None:
    d3 = _lines(seeded_session, "eublepharis_macularius")[SupplementTopic.D3]

    assert d3.advice is SupplementAdvice.DEPENDS
    assert d3.note_i18n == {
        "cs": "Bez UVB: vápník s D3 je nutný.",
        "en": "Without UVB: calcium with D3 is needed.",
    }


def test_a_centipede_has_nothing_written_down(seeded_session: Session) -> None:
    # Only shops said anything about it, so nothing was shipped - which is
    # not the same as "not needed", and the overview names the gap.
    assert _lines(seeded_session, "scolopendra_dehaani") == {}
    overview = supplements.matrix(seeded_session)
    assert "scolopendra_dehaani" in {species.code for species in overview.unwritten}


def test_the_overview_lists_every_species_with_advice(seeded_session: Session) -> None:
    overview = supplements.matrix(seeded_session)

    assert len(overview.rows) == 33
    assert overview.topics == list(SupplementTopic)
    dragon = next(row for row in overview.rows if row.species.code == "pogona_vitticeps")
    assert dragon.cells[SupplementTopic.CALCIUM].advice is SupplementAdvice.GIVE
    assert SupplementTopic.THIAMINE not in dragon.cells


def test_the_seed_runs_twice_without_changing_anything(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        first = load_seed(session)
    with session_scope() as session:
        second = load_seed(session)
        count = session.scalar(select(func.count()).select_from(SpeciesSupplement))

    assert first.supplements_added == count
    assert second.supplements_added == 0
    assert second.supplements_updated == 0
    assert not second.changed


def _seed_with(tmp_path: Path, rows: dict[str, Any]) -> Path:
    directory = tmp_path / "seed"
    shutil.copytree(SEED_DIR, directory)
    (directory / SUPPLEMENT_FILE).write_text(yaml.safe_dump(rows), encoding="utf-8")
    return directory


TWO_SOURCES = [
    {"title": "A vet", "url": "https://example.invalid/a"},
    {"title": "Another vet", "url": "https://example.invalid/b"},
]


@pytest.mark.parametrize(
    ("rows", "match"),
    [
        (
            {
                "pogona_vitticeps": [
                    {"topic": "calcium", "advice": "give", "sources": TWO_SOURCES[:1]}
                ]
            },
            "fewer than two sources",
        ),
        (
            {"pogona_vitticeps": [{"topic": "iron", "advice": "give", "sources": TWO_SOURCES}]},
            "topic it does not know",
        ),
        (
            {
                "pogona_vitticeps": [
                    {"topic": "calcium", "advice": "always", "sources": TWO_SOURCES}
                ]
            },
            "advice it does not know",
        ),
        (
            {
                "pogona_vitticeps": [
                    {"topic": "calcium", "advice": "give", "sources": TWO_SOURCES},
                    {"topic": "calcium", "advice": "not_needed", "sources": TWO_SOURCES},
                ]
            },
            "duplicate species_supplement key .*calcium",
        ),
        (
            {"no_such_species": [{"topic": "calcium", "advice": "give", "sources": TWO_SOURCES}]},
            "unknown species",
        ),
    ],
)
def test_a_seed_line_that_cannot_be_trusted_is_refused(
    isolated_database: Path, tmp_path: Path, rows: dict[str, Any], match: str
) -> None:
    directory = _seed_with(tmp_path, rows)
    upgrade_to_head()

    with session_scope() as session, pytest.raises(SeedError, match=match):
        load_seed(session, directory)


# The editor


def test_changing_one_line_leaves_the_rest_to_the_seed(seeded_session: Session) -> None:
    dragon = _species(seeded_session, "pogona_vitticeps")
    data = _as_posted(supplements.form_of(seeded_session, dragon, "en"))
    data["adult_calcium"] = "Every other day."

    changed = supplements.save(seeded_session, dragon, supplements.parse_form(data), "en")

    lines = _lines(seeded_session, "pogona_vitticeps")
    assert changed == 1
    assert lines[SupplementTopic.CALCIUM].customised
    assert lines[SupplementTopic.CALCIUM].adult_i18n == {
        "cs": "Dvakrát až třikrát týdně.",
        "en": "Every other day.",
    }
    assert supplements.edited(lines[SupplementTopic.CALCIUM])
    assert not lines[SupplementTopic.D3].customised
    # The sources stay with the line, and the card says it was changed.
    assert lines[SupplementTopic.CALCIUM].sources


def test_saving_the_form_unchanged_changes_nothing(seeded_session: Session) -> None:
    tortoise = _species(seeded_session, "testudo_hermanni")
    data = _as_posted(supplements.form_of(seeded_session, tortoise, "cs"))

    changed = supplements.save(seeded_session, tortoise, supplements.parse_form(data), "cs")

    assert changed == 0
    assert not any(line.customised for line in _lines(seeded_session, "testudo_hermanni").values())


def test_a_line_the_keeper_changed_survives_the_seed(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
        gecko = _species(session, "eublepharis_macularius")
        data = _as_posted(supplements.form_of(session, gecko, "en"))
        data["advice_d3"] = "give"
        supplements.save(session, gecko, supplements.parse_form(data), "en")

    with session_scope() as session:
        report = load_seed(session)
        d3 = _lines(session, "eublepharis_macularius")[SupplementTopic.D3]

    assert not report.changed
    assert d3.advice is SupplementAdvice.GIVE


def test_a_line_taken_off_stays_off(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
        frog = _species(session, "ranoidea_caerulea")
        data = _as_posted(supplements.form_of(session, frog, "en"))
        data["advice_gut_load"] = ""
        for name in supplements.TEXTS:
            data[f"{name}_gut_load"] = ""
        supplements.save(session, frog, supplements.parse_form(data), "en")

    with session_scope() as session:
        report = load_seed(session)
        topics = set(_lines(session, "ranoidea_caerulea"))
        keys = {row.key for row in session.scalars(select(SeedDismissal))}

    assert SupplementTopic.GUT_LOAD not in topics
    assert "ranoidea_caerulea.gut_load" in keys
    assert report.supplements_added == 0


def test_a_line_added_by_the_keeper_is_theirs(seeded_session: Session) -> None:
    millipede = _species(seeded_session, "archispirostreptus_gigas")
    data = _as_posted(supplements.form_of(seeded_session, millipede, "en"))
    data["advice_gut_load"] = "not_needed"
    data["note_gut_load"] = "Eats rotting leaves; nothing to load."

    supplements.save(seeded_session, millipede, supplements.parse_form(data), "en")

    line = _lines(seeded_session, "archispirostreptus_gigas")[SupplementTopic.GUT_LOAD]
    assert line.source is RecordSource.OWN
    assert line.note_i18n == {"en": "Eats rotting leaves; nothing to load."}
    assert line.sources is None


@pytest.mark.parametrize(
    ("data", "error"),
    [
        ({"advice_calcium": "always"}, supplements.ERROR_NOT_AN_ADVICE),
        ({"advice_calcium": "give", "how_calcium": "x" * 401}, supplements.ERROR_TEXT_TOO_LONG),
        ({"note_d3": "Only in winter."}, supplements.ERROR_TEXT_WITHOUT_ADVICE),
    ],
)
def test_the_form_refuses_what_it_cannot_store(data: dict[str, str], error: str) -> None:
    form = supplements.parse_form(data)

    assert not form.valid
    assert gettext(error) in form.errors.values()


def test_a_species_taken_away_takes_its_supplements_with_it(seeded_session: Session) -> None:
    own = Species(
        code="own_gecko",
        name_i18n={"en": "A gecko of our own"},
        latin="Gekko proprius",
        uid_prefix="OG",
        feed_interval_juvenile_days=3,
        feed_interval_adult_days=7,
    )
    seeded_session.add(own)
    seeded_session.flush()
    data = {"advice_calcium": "give", "adult_calcium": "Twice a week."}
    supplements.save(seeded_session, own, supplements.parse_form(data), "en")

    assert catalogue.delete(seeded_session, own)
    left = seeded_session.scalar(
        select(func.count())
        .select_from(SpeciesSupplement)
        .where(SpeciesSupplement.species_id == own.id)
    )
    assert left == 0


# The screens


def test_the_card_shows_the_advice_with_its_sources(build_client: ClientFactory) -> None:
    with build_client(env=CZECH) as client:
        page = client.get(f"/catalogue/{_species_id('pogona_vitticeps')}")

    assert page.status_code == HTTPStatus.OK
    assert 'id="supplements"' in page.text
    assert "Doplňky" in page.text
    assert "Vápník" in page.text
    assert "Při každém krmení (denně)." in page.text
    assert "Není potřeba" in page.text
    assert re.search(r"<summary>\d+ zdroj(e|ů)?</summary>", page.text)
    assert "https://lafeber.com/vet/clin-med-bearded-dragons/" in page.text


def test_the_card_of_a_species_with_nothing_says_so(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        page = client.get(f"/catalogue/{_species_id('scolopendra_dehaani')}")

    assert "Nobody has written down what it is given of calcium and vitamins yet." in page.text


def test_the_food_page_holds_the_overview(build_client: ClientFactory) -> None:
    with build_client(env=CZECH) as client:
        page = client.get("/catalogue/food")

    assert page.status_code == HTTPStatus.OK
    assert "<h1>Potrava a doplňky</h1>" in page.text
    assert 'class="table supplement-matrix"' in page.text
    assert "Vitamin B1 (thiamin)" in page.text
    assert "Nic není zapsané u:" in page.text


def test_the_supplements_can_be_changed_from_the_card(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        species_id = _species_id("tiliqua_scincoides")
        form = client.get(f"/catalogue/{species_id}/supplements")

        response = _post(
            client,
            f"/catalogue/{species_id}/supplements",
            {"advice_calcium": "give", "adult_calcium": "Three times a week."},
        )

    assert form.status_code == HTTPStatus.OK
    assert "Twice a month." in form.text
    assert response.status_code == HTTPStatus.SEE_OTHER
    assert response.headers["location"].endswith("?saved=1#supplements")
    with session_scope() as session:
        lines = _lines(session, "tiliqua_scincoides")
        keys = {row.key for row in session.scalars(select(SeedDismissal))}
    # Only calcium was posted, so the other three were taken off, and remembered.
    assert set(lines) == {SupplementTopic.CALCIUM}
    assert lines[SupplementTopic.CALCIUM].adult_i18n == {
        "cs": "Dvakrát až třikrát týdně.",
        "en": "Three times a week.",
    }
    assert keys == {
        "tiliqua_scincoides.d3",
        "tiliqua_scincoides.multivit",
        "tiliqua_scincoides.gut_load",
    }


def test_texts_without_an_answer_are_sent_back(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        species_id = _species_id("python_regius")

        response = _post(
            client, f"/catalogue/{species_id}/supplements", {"note_thiamine": "Never."}
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "The texts need an answer to belong to." in response.text


def test_a_species_that_does_not_exist_has_no_supplements(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        response = client.get("/catalogue/99999/supplements")

    assert response.status_code == HTTPStatus.NOT_FOUND
