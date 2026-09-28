"""The catalogue: reference data that knows whose it is, and the species screens."""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import species as service
from app import species_forms as forms
from app.enums import CitesAppendix, RecordSource, SpeciesGroup
from app.models import Animal, FeederSpecies, Species
from app.seeding import SeedError, load_seed
from app.seeding import theirs as belongs_to_the_keeper

SHIPPED = "python_regius"


def _species(session: Session, code: str = SHIPPED) -> Species:
    found = session.scalar(select(Species).where(Species.code == code))
    assert found is not None
    return found


def test_the_seed_marks_what_it_ships(seeded_session: Session) -> None:
    species = _species(seeded_session)

    assert species.source is RecordSource.BUILTIN
    assert species.customised is False
    assert belongs_to_the_keeper(species) is False


def test_a_shipped_row_nobody_touched_is_put_back(seeded_session: Session) -> None:
    """Which is what the seed has always done, and still does."""
    species = _species(seeded_session)
    species.feed_interval_adult_days = 99
    seeded_session.flush()

    load_seed(seeded_session)

    assert _species(seeded_session).feed_interval_adult_days == 14


def test_a_row_the_keeper_edited_is_left_alone(seeded_session: Session) -> None:
    """The bug this fixes: an edit lasted until the next restart and no longer.

    The seed file says in as many words to adjust the intervals to your own
    practice, and until now the next start put every one of them back.
    """
    species = _species(seeded_session)
    species.feed_interval_adult_days = 21
    service.mark_customised(species)
    seeded_session.flush()

    load_seed(seeded_session)

    assert _species(seeded_session).feed_interval_adult_days == 21


def test_a_species_the_keeper_wrote_is_left_alone(seeded_session: Session) -> None:
    written = Species(
        code="pantherophis_guttatus",
        name_i18n={"cs": "Užovka červená"},
        latin="Pantherophis guttatus",
        uid_prefix="PG",
        feed_interval_juvenile_days=5,
        feed_interval_adult_days=10,
    )
    seeded_session.add(written)
    seeded_session.flush()

    load_seed(seeded_session)

    kept = _species(seeded_session, "pantherophis_guttatus")
    assert kept.source is RecordSource.OWN
    assert kept.feed_interval_adult_days == 10


def test_the_seed_refuses_a_range_the_wrong_way_round(seeded_session: Session, tmp_path) -> None:  # noqa: ANN001
    """The table carries no check for it, so the loader has to."""
    (tmp_path / "species.yaml").write_text(
        "- code: x\n"
        "  latin: X\n"
        "  uid_prefix: XX\n"
        "  name: {en: X}\n"
        "  feed_interval_juvenile_days: 7\n"
        "  feed_interval_adult_days: 14\n"
        "  adult_weight_g_min: 900\n"
        "  adult_weight_g_max: 100\n",
        encoding="utf-8",
    )

    with pytest.raises(SeedError) as raised:
        load_seed(seeded_session, tmp_path)

    assert "adult_weight_g_min" in str(raised.value)


def test_the_shipped_species_carry_their_profile(seeded_session: Session) -> None:
    species = _species(seeded_session)

    assert species.group is SpeciesGroup.SNAKE
    assert species.cites is CitesAppendix.TWO
    assert species.care_i18n is not None
    assert species.sources
    assert species.uvi_min_tenths == 7


def test_the_care_sheet_comes_back_in_reading_order(seeded_session: Session) -> None:
    species = _species(seeded_session)

    sections = [name for name, _ in service.care_of(species, "cs")]

    assert sections == [name for name in service.CARE_SECTIONS if name in sections]
    assert "overview" in sections


def test_a_sheet_written_in_one_language_is_shown_in_that_one(seeded_session: Session) -> None:
    """An English paragraph teaches a Czech keeper something; an empty card does not."""
    species = _species(seeded_session)
    species.care_i18n = {"en": {"overview": "Only English here."}}
    seeded_session.flush()

    assert service.care_of(species, "cs") == [("overview", "Only English here.")]


def test_a_species_with_animals_is_not_removable(seeded_session: Session) -> None:
    species = _species(seeded_session)
    seeded_session.add(Animal(uid="PR-0001", species_id=species.id))
    seeded_session.flush()

    assert service.entry_of(seeded_session, species).removable is False
    assert service.delete(seeded_session, species) is False


def test_a_species_with_no_animals_and_no_genes_goes(seeded_session: Session) -> None:
    written = Species(
        code="lampropeltis_californiae",
        name_i18n={"cs": "Korálovka kalifornská"},
        latin="Lampropeltis californiae",
        uid_prefix="LC",
        feed_interval_juvenile_days=5,
        feed_interval_adult_days=10,
    )
    seeded_session.add(written)
    seeded_session.flush()
    written_id = written.id

    assert service.delete(seeded_session, written) is True
    assert seeded_session.get(Species, written_id) is None


def test_the_shipped_species_are_not_removable_because_of_their_genes(
    seeded_session: Session,
) -> None:
    """Thirty-seven genes of work are behind the ball python, seeded or not."""
    entry = service.entry_of(seeded_session, _species(seeded_session))

    assert entry.genes > 0
    assert entry.removable is False


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("A book | https://example.test/a", {"title": "A book", "url": "https://example.test/a"}),
        ("A book with no link", {"title": "A book with no link"}),
        (
            "https://example.test/b",
            {"title": "https://example.test/b", "url": "https://example.test/b"},
        ),
    ],
)
def test_a_source_is_read_from_one_line(line: str, expected: dict[str, str]) -> None:
    assert forms.parse_sources(line, {}) == [expected]


def test_a_blank_line_is_not_a_source() -> None:
    assert forms.parse_sources("\n   \n", {}) == []


def test_a_feeder_species_with_no_colony_goes(seeded_session: Session) -> None:
    feeder = seeded_session.scalar(select(FeederSpecies).where(FeederSpecies.code == "cricket"))
    assert feeder is not None
    feeder_id = feeder.id

    assert service.delete_feeder(seeded_session, feeder) is True
    assert seeded_session.get(FeederSpecies, feeder_id) is None
