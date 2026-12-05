"""Substrate mixes, the calculator, a species' layer and the drawings.

The shipped recipes are tested for what a keeper relies on: each rests on two
sources, each can add up to a hundred, and the calculator's starting shares
stay inside the ranges. The calculator is tested with numbers worked out by
hand, including the bag that is exactly full. The editors are tested the way
the other catalogue editors are: a changed row becomes the keeper's, a
removed shipped row stays removed.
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
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app import mixes
from app.db import get_engine, session_scope
from app.enums import EnclosureKind, RecordSource
from app.i18n import set_language
from app.ingress import CSRF_COOKIE
from app.migrate import build_config, upgrade_to_head
from app.models import (
    Enclosure,
    SeedDismissal,
    Species,
    SpeciesBedding,
    Substrate,
    SubstrateComponent,
    SubstrateMix,
)
from app.seeding import (
    BEDDING_FILE,
    MIXES_FILE,
    PICTURES_DIR,
    SEED_DIR,
    SeedError,
    load_seed,
)
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
CZECH = {"HERPKEEPER_LANGUAGE": "cs"}
DASH = "\u2013"
SHIPPED_MIXES = {
    "arid_soil_sand",
    "tortoise_soil_sand",
    "tropical_soil_coir_sand",
    "soil_coir",
    "abg",
    "millipede_forest",
}


@pytest.fixture(autouse=True)
def english() -> None:
    """Number formatting outside a request follows the language set here."""
    set_language("en")


def _mix(session: Session, code: str) -> SubstrateMix:
    found = session.scalar(select(SubstrateMix).where(SubstrateMix.code == code))
    assert found is not None
    return found


def _species(session: Session, code: str) -> Species:
    found = session.scalar(select(Species).where(Species.code == code))
    assert found is not None
    return found


def _ids(code: str, species_code: str | None = None) -> tuple[int, int | None]:
    with session_scope() as session:
        mix_id = _mix(session, code).id
        species_id = _species(session, species_code).id if species_code else None
    return mix_id, species_id


def _post(client: httpx2.Client, url: str, payload: dict[str, Any]) -> httpx2.Response:
    client.get("/")
    token = client.cookies[CSRF_COOKIE]
    return client.post(url, data={**payload, "csrf_token": token}, follow_redirects=False)


# The shipped recipes


def test_the_catalogue_ships_the_mixes_from_the_research(seeded_session: Session) -> None:
    codes = set(seeded_session.scalars(select(SubstrateMix.code)))

    assert codes == SHIPPED_MIXES


def test_every_shipped_mix_rests_on_two_sources_and_both_languages(
    seeded_session: Session,
) -> None:
    for mix in seeded_session.scalars(select(SubstrateMix)):
        assert mix.source is RecordSource.BUILTIN
        assert mix.sources is not None
        assert len(mix.sources) >= 2
        assert all(source["url"].startswith(("http://", "https://")) for source in mix.sources)
        assert set(mix.name_i18n) == {"cs", "en"}
        for name in ("prepare", "suits", "avoid", "drainage"):
            texts = getattr(mix, f"{name}_i18n")
            assert texts is None or set(texts) == {"cs", "en"}


def test_every_shipped_mix_can_add_up_to_a_hundred(seeded_session: Session) -> None:
    for mix in seeded_session.scalars(select(SubstrateMix)):
        parts = mixes.parts_of(seeded_session, mix)
        assert len(parts) >= 2
        assert sum(part.low for part in parts) <= 100 <= sum(part.high for part in parts)
        assert all(0 <= part.low <= part.high <= 100 for part in parts)


def test_the_starting_shares_add_up_and_stay_inside_the_ranges(seeded_session: Session) -> None:
    for mix in seeded_session.scalars(select(SubstrateMix)):
        parts = mixes.parts_of(seeded_session, mix)
        shares = mixes.starting_shares(parts)

        assert sum(shares) == 100
        for part, share in zip(parts, shares, strict=True):
            assert part.low <= share <= part.high, (mix.code, part.component.code, share)


def test_the_desert_mix_is_topsoil_and_sand_with_some_clay(seeded_session: Session) -> None:
    parts = mixes.parts_of(seeded_session, _mix(seeded_session, "arid_soil_sand"))

    assert [(part.component.code, part.low, part.high) for part in parts] == [
        ("topsoil", 30, 70),
        ("sand", 30, 50),
        ("clay", 0, 20),
    ]
    assert mixes.starting_shares(parts) == [50, 40, 10]


def test_the_abg_shares_are_rounded_to_a_whole_hundred(seeded_session: Session) -> None:
    parts = mixes.parts_of(seeded_session, _mix(seeded_session, "abg"))

    assert mixes.starting_shares(parts) == [31, 23, 16, 15, 15]


def test_no_share_at_all_starts_from_nothing() -> None:
    assert mixes.starting_shares([]) == []


# A species' layer


def test_the_bearded_dragon_is_kept_on_the_desert_mix(seeded_session: Session) -> None:
    layer = mixes.layer_of(seeded_session, _species(seeded_session, "pogona_vitticeps"))

    assert layer is not None
    assert layer.mix is not None
    assert layer.mix.code == "arid_soil_sand"
    assert (layer.bedding.depth_min_cm, layer.bedding.depth_max_cm) == (10, 15)


def test_a_sulcata_needs_a_deeper_layer_than_its_mix_says(seeded_session: Session) -> None:
    layer = mixes.layer_of(seeded_session, _species(seeded_session, "centrochelys_sulcata"))

    assert layer is not None
    assert layer.mix is not None
    assert layer.mix.code == "tortoise_soil_sand"
    assert layer.bedding.depth_max_cm == 60
    assert layer.mix.depth_max_cm == 15


def test_a_layer_on_one_voice_is_not_shipped(seeded_session: Session) -> None:
    for code in ("boa_constrictor_imperator", "tiliqua_scincoides", "trachemys_scripta_elegans"):
        assert mixes.layer_of(seeded_session, _species(seeded_session, code)) is None


def test_every_shipped_layer_rests_on_two_sources(seeded_session: Session) -> None:
    rows = list(seeded_session.scalars(select(SpeciesBedding)))

    assert len(rows) == 18
    for row in rows:
        assert row.sources is not None
        assert len(row.sources) >= 2
        assert row.mix_id is not None or row.depth_min_cm is not None or row.note_i18n
        if row.note_i18n:
            assert set(row.note_i18n) == {"cs", "en"}


# The drawings


def test_every_shipped_substrate_and_component_has_its_drawing(seeded_session: Session) -> None:
    pictures = [
        *seeded_session.scalars(select(Substrate.picture)),
        *seeded_session.scalars(select(SubstrateComponent.picture)),
    ]

    assert pictures
    assert all(picture and (PICTURES_DIR / picture).is_file() for picture in pictures)


def test_every_drawing_is_small_plain_svg() -> None:
    drawings = sorted(PICTURES_DIR.glob("*.svg"))

    assert len(drawings) >= 20
    for drawing in drawings:
        data = drawing.read_bytes()
        assert len(data) < 64 * 1024, drawing.name
        root = ElementTree.fromstring(data)  # noqa: S314 - our own files
        assert root.tag == "{http://www.w3.org/2000/svg}svg"
        assert root.get("viewBox") == "0 0 240 180"
        text_of = data.decode("utf-8")
        # Nothing that runs and nothing fetched from anywhere.
        assert "<script" not in text_of
        assert "href" not in text_of
        assert "url(" not in text_of


# The seed


def test_the_seed_runs_twice_without_changing_anything(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        first = load_seed(session)
    with session_scope() as session:
        second = load_seed(session)

    assert first.mixes_added == 6
    assert first.components_added == 11
    assert first.bedding_added == 18
    assert not second.changed


def _seed_with(tmp_path: Path, name: str, change: Callable[[Any], None]) -> Path:
    directory = tmp_path / "seed"
    shutil.copytree(SEED_DIR, directory)
    rows = yaml.safe_load((directory / name).read_text(encoding="utf-8"))
    change(rows)
    (directory / name).write_text(yaml.safe_dump(rows, allow_unicode=True), encoding="utf-8")
    return directory


def _first(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return rows[0]


@pytest.mark.parametrize(
    ("name", "change", "match"),
    [
        (
            MIXES_FILE,
            lambda rows: _first(rows).update(sources=_first(rows)["sources"][:1]),
            "fewer than two sources",
        ),
        (
            MIXES_FILE,
            lambda rows: _first(rows)["parts"][0].update(component="gravel"),
            "unknown substrate_component gravel",
        ),
        (MIXES_FILE, lambda rows: _first(rows)["parts"][0].update(share=[80, 90]), "cannot add up"),
        (
            MIXES_FILE,
            lambda rows: _first(rows)["parts"][0].update(share=[70, 30]),
            "makes no sense",
        ),
        (
            MIXES_FILE,
            lambda rows: _first(rows).update(parts=_first(rows)["parts"][:1]),
            "fewer than two components",
        ),
        (
            MIXES_FILE,
            lambda rows: _first(rows)["parts"].append(_first(rows)["parts"][0]),
            "duplicate substrate_mix_part key",
        ),
        (
            MIXES_FILE,
            lambda rows: _first(rows).update(depth_cm=[15, 10]),
            "depth that makes no sense",
        ),
        (MIXES_FILE, lambda rows: _first(rows).update(depth_cm=["deep", 10]), "not two numbers"),
        (
            BEDDING_FILE,
            lambda rows: rows["pogona_vitticeps"].update(mix="beach"),
            "unknown substrate_mix beach",
        ),
        (
            BEDDING_FILE,
            lambda rows: rows["pogona_vitticeps"].update(sources=[]),
            "fewer than two sources",
        ),
        (
            BEDDING_FILE,
            lambda rows: rows.update(no_such_species=rows["pogona_vitticeps"]),
            "unknown species",
        ),
        (
            BEDDING_FILE,
            lambda rows: rows["python_regius"].pop("note"),
            "says nothing about python_regius",
        ),
    ],
)
def test_a_seed_row_that_cannot_be_trusted_is_refused(
    isolated_database: Path,
    tmp_path: Path,
    name: str,
    change: Callable[[Any], None],
    match: str,
) -> None:
    directory = _seed_with(tmp_path, name, change)
    upgrade_to_head()

    with session_scope() as session, pytest.raises(SeedError, match=match):
        load_seed(session, directory)


def test_a_drawing_that_is_not_shipped_is_refused(isolated_database: Path, tmp_path: Path) -> None:
    def change(rows: list[dict[str, Any]]) -> None:
        rows[0]["picture"] = "../species/python_regius.webp"

    directory = _seed_with(tmp_path, "substrates.yaml", change)
    upgrade_to_head()

    with session_scope() as session, pytest.raises(SeedError, match="not shipped"):
        load_seed(session, directory)


def test_a_mix_the_keeper_changed_keeps_their_recipe(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
        mix = _mix(session, "arid_soil_sand")
        form = mixes.form_of(session, mix, "en")
        data = _as_posted(form)
        data["high_clay"] = "30"
        mixes.write(session, mix, mixes.parse_form(session, data), "en")
    with session_scope() as session:
        report = load_seed(session)
        mix = _mix(session, "arid_soil_sand")
        parts = mixes.parts_of(session, mix)

    assert mix.customised
    assert parts[2].high == 30
    assert report.mixes_updated == 0


def test_the_drawing_follows_the_file_on_a_substrate_the_keeper_changed(
    isolated_database: Path,
) -> None:
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
        aspen = session.scalar(select(Substrate).where(Substrate.code == "aspen"))
        assert aspen is not None
        aspen.customised = True
        aspen.picture = None
    with session_scope() as session:
        load_seed(session)
        aspen = session.scalar(select(Substrate).where(Substrate.code == "aspen"))

        assert aspen is not None
        assert aspen.picture == "aspen.svg"


def test_the_schema_goes_back_to_before_the_mixes(isolated_database: Path) -> None:
    upgrade_to_head()
    engine = get_engine()
    with session_scope() as session:
        load_seed(session)

    command.downgrade(build_config(engine), "0014")
    with engine.connect() as connection:
        tables = {
            row[0]
            for row in connection.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))
        }
        columns = {row[1] for row in connection.execute(text("PRAGMA table_info(substrate)"))}
        kept = connection.execute(text("SELECT count(*) FROM substrate")).scalar_one()
    upgrade_to_head()

    assert "substrate_mix" not in tables
    assert "species_bedding" not in tables
    assert "picture" not in columns
    assert kept == 14


# The calculator


def _calculate(
    session: Session,
    code: str,
    data: dict[str, str],
    species: str | None = None,
    place: Enclosure | None = None,
) -> mixes.Calculation:
    return mixes.calculate(
        session,
        _mix(session, code),
        data,
        species=_species(session, species) if species else None,
        place=place,
    )


def test_an_empty_calculator_starts_from_the_middle(seeded_session: Session) -> None:
    calc = _calculate(seeded_session, "arid_soil_sand", {}, species="eublepharis_macularius")

    assert not calc.asked
    assert not calc.done
    assert [line.share_text for line in calc.lines] == ["50", "40", "10"]
    # The leopard gecko's own layer, 5 to 10 cm, not the mix's 10 to 15.
    assert (calc.depth_low, calc.depth_high) == (5, 10)
    assert calc.depth_text == "7.5"


def test_the_layer_and_each_component_are_worked_out(seeded_session: Session) -> None:
    data = {
        "length": "100",
        "width": "50",
        "depth": "12",
        "share_topsoil": "50",
        "share_sand": "40",
        "share_clay": "10",
        "pack_topsoil": "20",
        "pack_sand": "12",
    }

    calc = _calculate(seeded_session, "arid_soil_sand", data)

    assert calc.done
    assert calc.volume == pytest.approx(60)
    assert [line.litres for line in calc.lines] == pytest.approx([30, 24, 6])
    # 30 litres from 20-litre bags is two, and 24 from 12 is exactly two.
    assert [line.packs for line in calc.lines] == [2, 2, None]
    assert not calc.rescaled
    assert not calc.outside
    assert not calc.depth_outside


def test_shares_that_do_not_add_up_are_scaled_to_a_hundred(seeded_session: Session) -> None:
    data = {
        "length": "80",
        "width": "40",
        "depth": "10",
        "share_topsoil": "3",
        "share_sand": "1",
        "share_clay": "",
    }

    calc = _calculate(seeded_session, "arid_soil_sand", data)

    assert calc.rescaled
    assert calc.volume == pytest.approx(32)
    assert [line.litres for line in calc.lines] == pytest.approx([24, 8, None])
    # Three and one percent are far outside the ranges the sources give.
    assert {line.part.component.code for line in calc.outside} == {"topsoil", "sand"}


def test_a_comma_is_a_decimal_point_and_a_deep_layer_is_flagged(seeded_session: Session) -> None:
    data = {"length": "60,5", "width": "40", "depth": "25"}

    calc = _calculate(seeded_session, "tortoise_soil_sand", data, species="testudo_hermanni")

    assert calc.done
    assert calc.length == pytest.approx(60.5)
    assert calc.depth_outside


@pytest.mark.parametrize(
    ("data", "field"),
    [
        ({"length": "abc", "width": "40", "depth": "10"}, "length"),
        ({"length": "0", "width": "40", "depth": "10"}, "length"),
        ({"length": "nan", "width": "40", "depth": "10"}, "length"),
        ({"length": "80", "width": "inf", "depth": "10"}, "width"),
        ({"length": "80", "width": "1e9", "depth": "10"}, "width"),
        ({"length": "80", "width": "40", "depth": "0"}, "depth"),
        ({"length": "80", "width": "40", "depth": "101"}, "depth"),
        ({"length": "80", "width": "40", "depth": "10", "share_sand": "120"}, "share_sand"),
        ({"length": "80", "width": "40", "depth": "10", "pack_sand": "-3"}, "pack_sand"),
        (
            {
                "length": "80",
                "width": "40",
                "depth": "10",
                "share_topsoil": "0",
                "share_sand": "0",
                "share_clay": "0",
            },
            "shares",
        ),
    ],
)
def test_the_calculator_refuses_what_it_cannot_work_with(
    seeded_session: Session, data: dict[str, str], field: str
) -> None:
    calc = _calculate(seeded_session, "arid_soil_sand", data)

    assert field in calc.errors
    assert not calc.done


def test_a_mix_with_no_depth_asks_for_one(seeded_session: Session) -> None:
    calc = _calculate(seeded_session, "tropical_soil_coir_sand", {"length": "80", "width": "40"})

    assert calc.depth_text == ""
    assert "depth" in calc.errors


def test_the_floor_comes_from_a_place(seeded_session: Session) -> None:
    tank = Enclosure(
        name="Desert tank",
        kind=EnclosureKind.TERRARIUM,
        floor_width_mm=450,
        floor_depth_mm=900,
    )
    bare = Enclosure(name="Unmeasured tub", kind=EnclosureKind.TERRARIUM)
    seeded_session.add_all([tank, bare])
    seeded_session.flush()

    calc = _calculate(seeded_session, "arid_soil_sand", {"depth": "10"}, place=tank)
    unknown = _calculate(seeded_session, "arid_soil_sand", {"depth": "10"}, place=bare)
    offered = [place.enclosure.name for place in mixes.places(seeded_session)]

    assert calc.done
    assert (calc.length_text, calc.width_text) == ("90", "45")
    assert calc.volume == pytest.approx(40.5)
    assert "place" in unknown.errors
    assert offered == ["Desert tank"]


# The mix form


def _as_posted(form: mixes.MixForm) -> dict[str, str]:
    data = {
        "code": form.code,
        "name_cs": form.name_cs,
        "name_en": form.name_en,
        "depth_min": form.depth_min_text,
        "depth_max": form.depth_max_text,
        "sources_text": form.sources_text,
        "order": ",".join(line.component.code for line in form.lines),
        **form.texts,
    }
    for line in form.lines:
        data[f"low_{line.component.code}"] = line.low_text
        data[f"high_{line.component.code}"] = line.high_text
    return data


@pytest.mark.parametrize(
    ("change", "field"),
    [
        (
            {
                "low_topsoil": "",
                "high_topsoil": "",
                "low_sand": "",
                "high_sand": "",
                "low_clay": "",
                "high_clay": "",
            },
            "parts",
        ),
        ({"low_topsoil": "80"}, "part_topsoil"),
        ({"high_sand": ""}, "part_sand"),
        ({"low_clay": "x"}, "part_clay"),
        ({"low_clay": "101", "high_clay": "101"}, "part_clay"),
        ({"low_topsoil": "70", "low_sand": "50"}, "parts"),
        ({"depth_min": "20", "depth_max": "10"}, "depth_min"),
        ({"depth_max": "deep"}, "depth_max"),
        ({"code": "Desert Mix"}, "code"),
        ({"name_cs": "", "name_en": ""}, "name_cs"),
        ({"avoid": "x" * 1001}, "avoid"),
    ],
)
def test_the_mix_form_refuses_what_it_cannot_store(
    seeded_session: Session, change: dict[str, str], field: str
) -> None:
    form = mixes.form_of(seeded_session, _mix(seeded_session, "arid_soil_sand"), "en")
    data = {**_as_posted(form), **change}

    assert field in mixes.parse_form(seeded_session, data).errors


def test_a_filled_in_form_reads_back_as_it_was(seeded_session: Session) -> None:
    mix = _mix(seeded_session, "abg")
    form = mixes.parse_form(seeded_session, _as_posted(mixes.form_of(seeded_session, mix, "en")))

    assert form.valid
    assert form.recipe == [
        ("tree_fern", 29, 33),
        ("orchid_bark", 17, 29),
        ("sphagnum", 14, 17),
        ("peat", 14, 17),
        ("charcoal", 14, 17),
    ]
    assert (form.depth_min, form.depth_max) == (5, 8)


def test_a_mix_in_use_cannot_be_taken_away(seeded_session: Session) -> None:
    assert not mixes.delete(seeded_session, _mix(seeded_session, "arid_soil_sand"))


def test_a_shipped_mix_taken_away_stays_away(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
        assert mixes.delete(session, _mix(session, "abg"))
    with session_scope() as session:
        load_seed(session)
        codes = set(session.scalars(select(SubstrateMix.code)))
        dismissed = session.scalar(
            select(func.count()).select_from(SeedDismissal).where(SeedDismissal.key == "abg")
        )

    assert "abg" not in codes
    assert dismissed == 1


# The layer form


def test_a_layer_taken_away_stays_away(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
        dragon = _species(session, "pogona_vitticeps")
        assert mixes.save_bedding(session, dragon, mixes.BeddingForm(), "en")
    with session_scope() as session:
        load_seed(session)
        dragon = _species(session, "pogona_vitticeps")

        assert mixes.bedding_of(session, dragon) is None


def test_a_changed_layer_is_the_keepers_and_keeps_the_other_language(
    isolated_database: Path,
) -> None:
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
        gecko = _species(session, "eublepharis_macularius")
        form = mixes.bedding_form_of(session, gecko, "en")
        data = {
            "mix_id": str(form.mix_id),
            "depth_min": "8",
            "depth_max": "12",
            "note": "Our own mix, packed hard.",
        }
        parsed = mixes.parse_bedding_form(session, data)
        assert parsed.valid
        assert mixes.save_bedding(session, gecko, parsed, "en")
        # Saving the same again changes nothing.
        assert not mixes.save_bedding(session, gecko, parsed, "en")
    with session_scope() as session:
        load_seed(session)
        bedding = mixes.bedding_of(session, _species(session, "eublepharis_macularius"))

        assert bedding is not None
        assert bedding.customised
        assert (bedding.depth_min_cm, bedding.depth_max_cm) == (8, 12)
        assert bedding.note_i18n is not None
        assert bedding.note_i18n["en"] == "Our own mix, packed hard."
        assert bedding.note_i18n["cs"].startswith("Udusaná směs")


@pytest.mark.parametrize(
    ("data", "field"),
    [
        ({"mix_id": "999"}, "mix_id"),
        ({"mix_id": "abc"}, "mix_id"),
        ({"depth_min": "12", "depth_max": "6"}, "depth_min"),
        ({"depth_min": "-1"}, "depth_min"),
        ({"note": "x" * 1001}, "note"),
    ],
)
def test_the_layer_form_refuses_what_it_cannot_store(
    seeded_session: Session, data: dict[str, str], field: str
) -> None:
    assert field in mixes.parse_bedding_form(seeded_session, data).errors


def test_one_depth_is_a_layer_of_that_depth(seeded_session: Session) -> None:
    form = mixes.parse_bedding_form(seeded_session, {"depth_min": "7,5"})

    assert form.valid
    assert (form.depth_min, form.depth_max) == (7.5, 7.5)


# The screens


def test_the_substrates_page_shows_drawings_and_mixes(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/catalogue/substrates")

    assert page.status_code == HTTPStatus.OK
    assert "substrates/aspen.svg" in page.text
    assert 'id="mixes"' in page.text
    assert f"Arid soil{DASH}sand mix" in page.text
    assert "50 % topsoil without fertiliser" in page.text


def test_a_mix_card_reads_as_a_recipe_in_czech(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        mix_id, _ = _ids("arid_soil_sand")
        page = client.get(f"/catalogue/mixes/{mix_id}")

    assert page.status_code == HTTPStatus.OK
    assert "Suchá směs zemina + písek" in page.text
    assert "Zemina bez hnojiv" in page.text
    assert "Agama vousatá" in page.text
    assert "reptifiles.com" in page.text


def test_the_calculator_answers_on_the_card(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        mix_id, species_id = _ids("arid_soil_sand", "pogona_vitticeps")
        query = (
            f"species={species_id}&length=120&width=60&depth=12,5"
            "&share_topsoil=50&share_sand=40&share_clay=10&pack_sand=25"
        )
        page = client.get(f"/catalogue/mixes/{mix_id}?{query}")

    assert page.status_code == HTTPStatus.OK
    # 120 x 60 x 12.5 cm is 90 litres: 45 of topsoil, 36 of sand, 9 of clay.
    assert "90 litres" in page.text
    assert ">45<" in page.text
    assert ">36<" in page.text
    assert ">9<" in page.text


def test_a_bad_number_is_sent_back_not_counted(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        mix_id, _ = _ids("arid_soil_sand")
        page = client.get(f"/catalogue/mixes/{mix_id}?length=abc&width=60&depth=10")

    assert page.status_code == HTTPStatus.OK
    assert "litres</strong>" not in page.text
    assert 'value="abc"' in page.text


def test_an_unknown_mix_is_not_found(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/catalogue/mixes/9999")
        odd = client.get("/catalogue/mixes/1?species=%C2%B2&place=x")

    assert page.status_code == HTTPStatus.NOT_FOUND
    assert odd.status_code == HTTPStatus.OK


def test_the_species_card_shows_its_layer(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        _, species_id = _ids("arid_soil_sand", "pogona_vitticeps")
        page = client.get(f"/catalogue/{species_id}")

    assert f"Arid soil{DASH}sand mix" in page.text
    assert f"Layer 10{DASH}15 cm" in page.text
    assert f"?species={species_id}#calculator" in page.text


def test_a_keeper_can_write_a_mix_of_their_own(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        response = _post(
            client,
            "/catalogue/mixes/new",
            {
                "code": "our_desert",
                "name_en": "Our desert",
                "low_topsoil": "60",
                "high_topsoil": "60",
                "low_sand": "40",
                "high_sand": "40",
                "depth_min": "10",
                "suits": "Our geckos.",
                "sources_text": "Our notebook",
            },
        )
        card = client.get(response.headers["location"])
        clash = _post(
            client,
            "/catalogue/mixes/new",
            {"code": "our_desert", "name_en": "Again", "low_sand": "100", "high_sand": "100"},
        )

    assert response.status_code == HTTPStatus.SEE_OTHER
    assert "Our desert" in card.text
    assert "Our geckos." in card.text
    assert "Layer 10 cm" in card.text
    assert clash.status_code == HTTPStatus.BAD_REQUEST
    with session_scope() as session:
        mix = _mix(session, "our_desert")
        assert mix.source is RecordSource.OWN
        assert not mix.customised
        assert mix.sources == [{"title": "Our notebook"}]


def test_a_shipped_mix_keeps_its_code_when_changed(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        mix_id, _ = _ids("soil_coir")
        with session_scope() as session:
            form = mixes.form_of(session, _mix(session, "soil_coir"), "en")
        data = {**_as_posted(form), "code": "renamed", "suits": "Our frogs."}
        response = _post(client, f"/catalogue/mixes/{mix_id}/edit", data)

    assert response.status_code == HTTPStatus.SEE_OTHER
    with session_scope() as session:
        mix = session.get(SubstrateMix, mix_id)
        assert mix is not None
        assert mix.code == "soil_coir"
        assert mix.customised
        assert mix.suits_i18n is not None
        assert mix.suits_i18n["en"] == "Our frogs."
        assert mix.suits_i18n["cs"].startswith("Pagekoni")


def test_a_mix_in_use_is_refused_on_the_screen(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        mix_id, _ = _ids("arid_soil_sand")
        refused = _post(client, f"/catalogue/mixes/{mix_id}/delete", {})
        abg_id, _ = _ids("abg")
        taken = _post(client, f"/catalogue/mixes/{abg_id}/delete", {})

    assert refused.status_code == HTTPStatus.CONFLICT
    assert taken.status_code == HTTPStatus.SEE_OTHER
    assert taken.headers["location"].endswith("?removed_mix=1#mixes")


def test_the_layer_form_saves_and_goes_back_to_the_card(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        mix_id, species_id = _ids("soil_coir", "ranoidea_caerulea")
        form = client.get(f"/catalogue/{species_id}/bedding")
        saved = _post(
            client,
            f"/catalogue/{species_id}/bedding",
            {"mix_id": str(mix_id), "depth_min": "5", "depth_max": "8", "note": ""},
        )
        refused = _post(
            client, f"/catalogue/{species_id}/bedding", {"mix_id": "x", "depth_min": "5"}
        )
        card = client.get(f"/catalogue/{species_id}")

    assert form.status_code == HTTPStatus.OK
    assert "Vrstva" in form.text
    assert saved.status_code == HTTPStatus.SEE_OTHER
    assert saved.headers["location"].endswith("?saved=1#substrates")
    assert refused.status_code == HTTPStatus.BAD_REQUEST
    assert f"Vrstva 5{DASH}8 cm" in card.text


def test_the_mix_form_opens_empty_and_filled(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        mix_id, _ = _ids("millipede_forest")
        empty = client.get("/catalogue/mixes/new")
        filled = client.get(f"/catalogue/mixes/{mix_id}/edit")

    assert empty.status_code == HTTPStatus.OK
    assert filled.status_code == HTTPStatus.OK
    assert 'name="low_rotten_wood"' in empty.text
    assert 'value="millipede_forest"' in filled.text


def test_a_species_taken_away_takes_its_layer_with_it(seeded_session: Session) -> None:
    from app import species as catalogue

    # A species with no genes: one with genes stays while they point at it.
    dragon = _species(seeded_session, "eublepharis_macularius")
    dragon_id = dragon.id

    assert catalogue.delete(seeded_session, dragon)
    left = seeded_session.scalar(
        select(func.count())
        .select_from(SpeciesBedding)
        .where(SpeciesBedding.species_id == dragon_id)
    )
    assert left == 0
