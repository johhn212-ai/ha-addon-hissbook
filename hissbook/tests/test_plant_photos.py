"""A photograph per shipped plant, and the credit its licence asks for."""

from __future__ import annotations

import re
from pathlib import Path

from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import seeding
from app.db import session_scope
from app.enums import RecordSource
from app.migrate import upgrade_to_head
from app.models import Plant
from app.seeding import PLANT_PHOTOS_DIR, SeedError, load_seed
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
FREE = re.compile(r"^(CC0|Public domain|CC BY(-SA)? \d\.\d( [a-z]{2})?)$")


def _plant(session: Session, code: str) -> Plant:
    found = session.scalar(select(Plant).where(Plant.code == code))
    assert found is not None
    return found


def test_every_shipped_plant_has_a_photograph_it_may_show(seeded_session: Session) -> None:
    shipped = seeded_session.scalars(
        select(Plant).where(Plant.source == RecordSource.BUILTIN)
    ).all()

    assert len(shipped) >= 80
    for plant in shipped:
        photo = plant.photo
        assert photo is not None, plant.code
        assert (PLANT_PHOTOS_DIR / photo["file"]).is_file(), plant.code
        assert FREE.match(photo["license"]), plant.code
        assert photo["author"], plant.code
        assert photo["source"].startswith("https://commons.wikimedia.org/wiki/File:"), plant.code


def test_every_plant_picture_is_small_and_carries_no_metadata() -> None:
    pictures = list(PLANT_PHOTOS_DIR.glob("*.webp"))

    assert pictures
    for path in pictures:
        with Image.open(path) as picture:
            assert picture.format == "WEBP", path.name
            assert max(picture.size) <= 640, path.name
            assert not picture.info.get("exif"), path.name
        assert path.stat().st_size < 300 * 1024, path.name


def test_the_plant_attribution_file_credits_every_picture() -> None:
    attribution = (PLANT_PHOTOS_DIR / "ATTRIBUTION.md").read_text(encoding="utf-8")

    for path in PLANT_PHOTOS_DIR.glob("*.webp"):
        assert f"`{path.name}`" in attribution, path.name


def test_an_author_who_asked_for_a_credit_line_gets_it(seeded_session: Session) -> None:
    photo = _plant(seeded_session, "narcissus_spp").photo

    assert photo is not None
    assert photo["credit_line"].startswith("Dietmar Rabich / Wikimedia Commons / ")


def test_the_seed_refuses_a_photograph_for_a_plant_it_does_not_know(
    seeded_session: Session,
) -> None:
    row = {"file": "rosa_spp.webp", "author": "A", "license": "CC0", "source": "x"}

    try:
        seeding._apply_plant_photos(
            seeded_session,
            seeding._Shipped(seeded_session),
            {"no_such_plant": row},
            set(),
            PLANT_PHOTOS_DIR,
        )
    except SeedError:
        return
    raise AssertionError("an unknown plant was given a photograph")


def test_a_plant_taken_away_is_not_given_a_photograph(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
        from app import plants

        plants.delete(session, _plant(session, "rosa_spp"))

    with session_scope() as session:
        report = load_seed(session)

    assert report.photos_updated == 0


def test_the_plant_screens_show_the_pictures(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        with session_scope() as session:
            foxglove_id = _plant(session, "digitalis_purpurea").id
        listing = client.get("/catalogue/plants")
        card = client.get(f"/catalogue/plants/{foxglove_id}")
        picture = client.get("/catalogue-assets/plants/digitalis_purpurea.webp")

    assert "plants/digitalis_purpurea.webp" in listing.text
    assert "Photo:" in listing.text
    assert '<figure class="species-photo">' in card.text
    assert "https://commons.wikimedia.org/wiki/File:" in card.text
    assert picture.status_code == 200
    assert picture.headers["content-type"] == "image/webp"
