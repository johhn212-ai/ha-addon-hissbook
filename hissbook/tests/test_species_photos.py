"""A photograph per shipped species, and the credit its licence asks for."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import seeding
from app.db import session_scope
from app.enums import RecordSource
from app.migrate import upgrade_to_head
from app.models import Animal, Species
from app.seeding import PHOTOS_DIR, SeedError, load_seed
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
FREE = re.compile(r"^(CC0( 1\.0)?|Public domain|CC BY(-SA)? \d\.\d)$")
# Where a shipped picture may come from: Wikimedia Commons for the first
# species, iNaturalist research-grade observations found through GBIF for the
# second wave.
SOURCES = ("https://commons.wikimedia.org/wiki/File:", "https://www.inaturalist.org/photos/")
# No picture under a free licence was found of the animal from its own range.
NO_FREE_PHOTO = {"lampropeltis_triangulum_campbelli"}


def _species(session: Session, code: str) -> Species:
    found = session.scalar(select(Species).where(Species.code == code))
    assert found is not None
    return found


def test_every_shipped_species_has_a_photograph_it_may_show(seeded_session: Session) -> None:
    shipped = seeded_session.scalars(
        select(Species).where(Species.source == RecordSource.BUILTIN)
    ).all()

    assert shipped
    for species in shipped:
        photo = species.photo
        if species.code in NO_FREE_PHOTO:
            assert photo is None, species.code
            continue
        assert photo is not None, species.code
        assert (PHOTOS_DIR / photo["file"]).is_file(), species.code
        assert FREE.match(photo["license"]), species.code
        assert photo["author"], species.code
        assert photo["source"].startswith(SOURCES), species.code
        if photo["license"] != "Public domain":
            assert photo["license_url"].startswith("https://creativecommons.org/"), species.code


def test_every_shipped_picture_is_small_and_carries_no_metadata() -> None:
    for path in PHOTOS_DIR.glob("*.webp"):
        with Image.open(path) as picture:
            assert picture.format == "WEBP", path.name
            assert picture.width <= 800, path.name
            assert not picture.info.get("exif"), path.name
        assert path.stat().st_size < 300 * 1024, path.name


def test_the_attribution_file_credits_every_picture() -> None:
    attribution = (PHOTOS_DIR / "ATTRIBUTION.md").read_text(encoding="utf-8")

    for path in PHOTOS_DIR.glob("*.webp"):
        assert f"`{path.name}`" in attribution, path.name


def test_an_author_who_asked_for_a_credit_line_gets_it(seeded_session: Session) -> None:
    photo = _species(seeded_session, "stigmochelys_pardalis").photo

    assert photo is not None
    assert photo["credit_line"].startswith("Dietmar Rabich / Wikimedia Commons / ")
    assert photo["credit_line"].endswith(" / CC BY-SA 4.0")


def test_a_species_the_keeper_changed_keeps_its_photograph(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
        python = _species(session, "python_regius")
        python.customised = True
        python.photo = None

    with session_scope() as session:
        report = load_seed(session)
        python = _species(session, "python_regius")

    assert report.photos_updated == 1
    assert python.photo is not None
    assert python.photo["file"] == "python_regius.webp"


def test_the_seed_does_not_touch_the_photographs_twice(isolated_database: Path) -> None:
    upgrade_to_head()
    with session_scope() as session:
        first = load_seed(session)
    with session_scope() as session:
        second = load_seed(session)

    assert first.photos_updated >= 21
    assert second.photos_updated == 0


def test_a_species_the_keeper_wrote_gets_no_photograph(seeded_session: Session) -> None:
    python = _species(seeded_session, "python_regius")
    python.source = RecordSource.OWN
    python.photo = None

    seeding._apply_species_photos(
        seeded_session,
        seeding._Shipped(seeded_session),
        {
            "python_regius": {
                "file": "python_regius.webp",
                "author": "A",
                "license": "CC0",
                "source": "x",
            }
        },
        set(),
        PHOTOS_DIR,
    )

    assert python.photo is None


@pytest.mark.parametrize(
    "row",
    [
        {"file": "missing.webp", "author": "A", "license": "CC0", "source": "x"},
        {"file": "../seed/species.yaml", "author": "A", "license": "CC0", "source": "x"},
        {"file": "python_regius.webp", "license": "CC0", "source": "x"},
    ],
)
def test_a_photograph_the_seed_cannot_stand_behind_is_refused(
    seeded_session: Session, row: dict[str, str]
) -> None:
    with pytest.raises(SeedError):
        seeding._apply_species_photos(
            seeded_session,
            seeding._Shipped(seeded_session),
            {"python_regius": row},
            set(),
            PHOTOS_DIR,
        )


def test_the_catalogue_shows_each_species_with_its_picture(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        page = client.get("/catalogue")
        picture = client.get("/catalogue-assets/species/python_regius.webp")

    assert "species/python_regius.webp" in page.text
    # The card credits the author with a link to the source, as the licence asks.
    assert ">Bound8</a>" in page.text
    assert picture.status_code == 200
    assert picture.headers["content-type"] == "image/webp"


def test_the_species_card_credits_its_photograph(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        with session_scope() as session:
            python_id = _species(session, "python_regius").id
            leopard_id = _species(session, "stigmochelys_pardalis").id
        python = client.get(f"/catalogue/{python_id}")
        leopard = client.get(f"/catalogue/{leopard_id}")

    assert '<figure class="species-photo">' in python.text
    assert "https://creativecommons.org/licenses/by-sa/3.0" in python.text
    assert "https://commons.wikimedia.org/wiki/File:Boa-tengrela.jpg" in python.text
    assert "Dietmar Rabich / Wikimedia Commons / " in leopard.text


def test_an_animal_without_a_photograph_shows_its_species(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        with session_scope() as session:
            session.add(
                Animal(uid="T-0001", name="Test", species_id=_species(session, "python_regius").id)
            )
        page = client.get("/animals")

    assert "species/python_regius.webp" in page.text
    assert "Picture of the species · Bound8" in page.text
