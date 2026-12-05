"""The species the add-on ships: complete, sourced, and never a guess dressed as a fact."""

from __future__ import annotations

import re
from itertools import pairwise
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.enums import EntityRole, EuAnnex, Season
from app.models import ClimateTarget, HousingRule, Species
from app.seeding import SEED_DIR, SeedError, load_seed
from app.species import CARE_SECTIONS

LANGUAGES = ("cs", "en")


def _all(session: Session) -> list[Species]:
    return list(session.scalars(select(Species).order_by(Species.code)))


def test_every_shipped_species_is_named_in_both_languages(seeded_session: Session) -> None:
    for species in _all(seeded_session):
        for language in LANGUAGES:
            assert species.name_i18n.get(language), (species.code, language)


def test_every_shipped_species_says_where_its_figures_came_from(seeded_session: Session) -> None:
    """The keeper asked for nothing that two sources did not agree on."""
    for species in _all(seeded_session):
        assert species.sources, species.code
        assert len(species.sources) >= 2, species.code
        assert all(source.get("title") for source in species.sources), species.code


def test_every_shipped_care_sheet_is_whole_in_both_languages(seeded_session: Session) -> None:
    for species in _all(seeded_session):
        assert species.care_i18n is not None, species.code
        for language in LANGUAGES:
            written = species.care_i18n.get(language) or {}
            missing = [name for name in CARE_SECTIONS if not written.get(name)]
            assert not missing, (species.code, language, missing)


def test_every_protected_species_says_what_its_listing_is(seeded_session: Session) -> None:
    for species in _all(seeded_session):
        if species.eu_annex in (EuAnnex.A, EuAnnex.B):
            assert species.legal_i18n, species.code
            for language in LANGUAGES:
                assert species.legal_i18n.get(language), (species.code, language)


def test_every_shipped_range_is_the_right_way_round(seeded_session: Session) -> None:
    pairs = (
        ("adult_length_mm_min", "adult_length_mm_max"),
        ("adult_weight_g_min", "adult_weight_g_max"),
        ("uvi_min_tenths", "uvi_max_tenths"),
        ("incubation_days_min", "incubation_days_max"),
    )
    for species in _all(seeded_session):
        for low, high in pairs:
            first, second = getattr(species, low), getattr(species, high)
            if first is not None and second is not None:
                assert first <= second, (species.code, low, high)


def test_the_czech_uses_a_dash_for_a_range_of_numbers(seeded_session: Session) -> None:
    """Typography the owner asked for, pinned so a later edit cannot undo it."""
    hyphenated = re.compile(r"\d-\d")
    for species in _all(seeded_session):
        for text in (species.care_i18n or {}).get("cs", {}).values():
            assert not hyphenated.search(text), (species.code, hyphenated.search(text))


def test_the_ball_python_is_given_its_warm_end(seeded_session: Session) -> None:
    species = seeded_session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None

    warm = seeded_session.scalar(
        select(ClimateTarget).where(
            ClimateTarget.species_id == species.id,
            ClimateTarget.role == EntityRole.TEMP_WARM,
            ClimateTarget.season == Season.YEAR_ROUND,
        )
    )

    assert warm is not None
    assert (warm.day_min_tenths, warm.day_max_tenths) == (300, 330)


def test_a_tortoise_is_given_its_winter(seeded_session: Session) -> None:
    species = seeded_session.scalar(select(Species).where(Species.code == "testudo_hermanni"))
    assert species is not None

    cooling = seeded_session.scalar(
        select(ClimateTarget).where(
            ClimateTarget.species_id == species.id, ClimateTarget.season == Season.COOLING
        )
    )

    assert cooling is not None


def test_a_second_seed_adds_no_target(seeded_session: Session) -> None:
    before = seeded_session.scalar(select(func.count()).select_from(ClimateTarget))

    report = load_seed(seeded_session)

    assert report.climate_targets_added == 0
    assert seeded_session.scalar(select(func.count()).select_from(ClimateTarget)) == before


def test_a_target_the_keeper_wrote_is_kept(seeded_session: Session) -> None:
    """The seed fills gaps and never argues with a number already there."""
    species = seeded_session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    warm = seeded_session.scalar(
        select(ClimateTarget).where(
            ClimateTarget.species_id == species.id,
            ClimateTarget.role == EntityRole.TEMP_WARM,
            ClimateTarget.season == Season.YEAR_ROUND,
        )
    )
    assert warm is not None
    warm.day_min_tenths = 310
    warm.day_max_tenths = 320
    seeded_session.flush()

    load_seed(seeded_session)

    kept = seeded_session.get(ClimateTarget, warm.id)
    assert kept is not None
    assert (kept.day_min_tenths, kept.day_max_tenths) == (310, 320)


def test_a_climate_range_the_wrong_way_round_is_refused(
    seeded_session: Session, tmp_path: Path
) -> None:
    for name in (
        "species.yaml",
        "gene_complexes.yaml",
        "genes.yaml",
        "named_combos.yaml",
        "combo_warnings.yaml",
        "housing_rules.yaml",
        "feeder_species.yaml",
        "feeder_items.yaml",
        # The alias Bell Line DG in genes.yaml names a line of this file.
        "gene_lines.yaml",
    ):
        (tmp_path / name).write_text(
            (SEED_DIR / name).read_text(encoding="utf-8"), encoding="utf-8"
        )
    (tmp_path / "climate_targets.yaml").write_text(
        "python_regius:\n"
        "  - role: humidity\n"
        "    season: breeding\n"
        "    day_min: 80\n"
        "    day_max: 40\n",
        encoding="utf-8",
    )

    with pytest.raises(SeedError, match="wrong way round"):
        load_seed(seeded_session, tmp_path)


def test_the_size_bands_of_a_species_meet_without_overlapping(seeded_session: Session) -> None:
    for species in _all(seeded_session):
        rules = sorted(
            seeded_session.scalars(select(HousingRule).where(HousingRule.species_id == species.id)),
            key=lambda rule: rule.weight_from_g or 0,
        )
        for smaller, larger in pairwise(rules):
            if smaller.weight_to_g is not None and larger.weight_from_g is not None:
                assert smaller.weight_to_g <= larger.weight_from_g, (species.code, smaller.code)
