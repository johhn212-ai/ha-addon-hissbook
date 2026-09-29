"""Summaries: a species on one sheet, and the care of one animal.

The sheets are made from the rows the species' card shows, so these tests
are about the reading rather than the data: which stage an animal is fed
and dusted for, which advice falls back to the adult's, which warmth a
place's own target replaces, what the floor of its place is to its species.
The pages are tested for being there in both languages and for leaving the
links off the sheet that is printed.
"""

from __future__ import annotations

from datetime import UTC, datetime
from http import HTTPStatus

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import summaries
from app.db import session_scope
from app.enums import (
    AnimalStatus,
    DietRole,
    EnclosureKind,
    EntityRole,
    MaintenanceKind,
    Season,
    Sex,
    SubstrateRating,
    SupplementAdvice,
    SupplementTopic,
)
from app.models import (
    Animal,
    ClimateTarget,
    Enclosure,
    MaintenanceItem,
    Species,
    SpeciesSupplement,
    Substrate,
)
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
CZECH = {"HERPKEEPER_LANGUAGE": "cs"}
DRAGON = "pogona_vitticeps"
GECKO = "eublepharis_macularius"
MISSING_ID = 999_999


def _species(session: Session, code: str) -> Species:
    found = session.scalar(select(Species).where(Species.code == code))
    assert found is not None
    return found


def _substrate(session: Session, code: str) -> Substrate:
    found = session.scalar(select(Substrate).where(Substrate.code == code))
    assert found is not None
    return found


def _place(session: Session, name: str, *floors: str) -> Enclosure:
    place = Enclosure(
        name=name, kind=EnclosureKind.TERRARIUM, floor_width_mm=1200, floor_depth_mm=600
    )
    session.add(place)
    session.flush()
    for code in floors:
        session.add(
            MaintenanceItem(
                kind=MaintenanceKind.SUBSTRATE,
                enclosure_id=place.id,
                substrate_id=_substrate(session, code).id,
                label="Floor",
            )
        )
    session.flush()
    return place


def _animal(
    session: Session,
    code: str,
    *,
    status: AnimalStatus = AnimalStatus.HOLDBACK,
    sex: Sex = Sex.UNKNOWN,
    place: Enclosure | None = None,
    uid: str = "XX-0001",
) -> Animal:
    animal = Animal(
        uid=uid,
        species_id=_species(session, code).id,
        status=status,
        sex=sex,
        enclosure_id=place.id if place is not None else None,
    )
    session.add(animal)
    session.flush()
    return animal


def _line(session: Session, code: str, topic: SupplementTopic) -> SpeciesSupplement:
    found = session.scalar(
        select(SpeciesSupplement).where(
            SpeciesSupplement.species_id == _species(session, code).id,
            SpeciesSupplement.topic == topic,
        )
    )
    assert found is not None
    return found


# Stage


@pytest.mark.parametrize(
    ("status", "sex", "stage"),
    [
        (AnimalStatus.JUVENILE, Sex.FEMALE, summaries.STAGE_YOUNG),
        (AnimalStatus.JUVENILE, Sex.UNKNOWN, summaries.STAGE_YOUNG),
        (AnimalStatus.BREEDING, Sex.FEMALE, summaries.STAGE_BREEDING),
        (AnimalStatus.BREEDING, Sex.MALE, summaries.STAGE_ADULT),
        (AnimalStatus.BREEDING, Sex.UNKNOWN, summaries.STAGE_ADULT),
        (AnimalStatus.HOLDBACK, Sex.FEMALE, summaries.STAGE_ADULT),
        (AnimalStatus.FOR_SALE, Sex.MALE, summaries.STAGE_ADULT),
    ],
)
def test_the_stage_is_read_from_the_status_and_the_sex(
    status: AnimalStatus, sex: Sex, stage: str
) -> None:
    assert summaries.stage_of(Animal(uid="XX-0001", status=status, sex=sex)) == stage


# One animal


def test_a_juvenile_is_fed_and_dusted_as_the_young(seeded_session: Session) -> None:
    animal = _animal(seeded_session, DRAGON, status=AnimalStatus.JUVENILE)
    species = _species(seeded_session, DRAGON)

    summary = summaries.animal_summary(seeded_session, animal, species)

    assert summary.young
    assert summary.interval_days == species.feed_interval_juvenile_days
    calcium = next(d for d in summary.doses if d.line.topic is SupplementTopic.CALCIUM)
    assert calcium.often_i18n == calcium.line.young_i18n


def test_a_grown_animal_is_fed_on_the_adult_interval(seeded_session: Session) -> None:
    animal = _animal(seeded_session, DRAGON, status=AnimalStatus.HOLDBACK, sex=Sex.MALE)
    species = _species(seeded_session, DRAGON)

    summary = summaries.animal_summary(seeded_session, animal, species)

    assert not summary.young
    assert summary.stage == summaries.STAGE_ADULT
    assert summary.interval_days == species.feed_interval_adult_days
    assert all(dose.often_i18n == dose.line.adult_i18n for dose in summary.doses)


def test_a_breeding_female_gets_the_breeding_advice(seeded_session: Session) -> None:
    animal = _animal(seeded_session, GECKO, status=AnimalStatus.BREEDING, sex=Sex.FEMALE)
    species = _species(seeded_session, GECKO)

    summary = summaries.animal_summary(seeded_session, animal, species)

    assert summary.stage == summaries.STAGE_BREEDING
    calcium = next(d for d in summary.doses if d.line.topic is SupplementTopic.CALCIUM)
    assert calcium.line.breeding_i18n
    assert calcium.often_i18n == calcium.line.breeding_i18n


@pytest.mark.parametrize(
    ("status", "sex", "cleared"),
    [
        (AnimalStatus.JUVENILE, Sex.UNKNOWN, "young_i18n"),
        (AnimalStatus.BREEDING, Sex.FEMALE, "breeding_i18n"),
    ],
)
def test_the_adult_advice_stands_in_where_the_stage_has_none(
    seeded_session: Session, status: AnimalStatus, sex: Sex, cleared: str
) -> None:
    line = _line(seeded_session, GECKO, SupplementTopic.CALCIUM)
    setattr(line, cleared, None)
    seeded_session.flush()
    animal = _animal(seeded_session, GECKO, status=status, sex=sex)

    summary = summaries.animal_summary(seeded_session, animal, _species(seeded_session, GECKO))

    calcium = next(d for d in summary.doses if d.line.topic is SupplementTopic.CALCIUM)
    assert calcium.often_i18n == line.adult_i18n


def test_advice_that_it_is_not_needed_is_left_off_the_animal(seeded_session: Session) -> None:
    line = _line(seeded_session, DRAGON, SupplementTopic.D3)
    assert line.advice is SupplementAdvice.NOT_NEEDED
    animal = _animal(seeded_session, DRAGON)

    summary = summaries.animal_summary(seeded_session, animal, _species(seeded_session, DRAGON))

    topics = [dose.line.topic for dose in summary.doses]
    assert SupplementTopic.D3 not in topics
    assert topics == sorted(topics, key=list(SupplementTopic).index)
    assert all(dose.line.advice in summaries.ACTED_ON for dose in summary.doses)


def test_each_dose_carries_the_cards_that_suit_the_species(seeded_session: Session) -> None:
    animal = _animal(seeded_session, GECKO)

    summary = summaries.animal_summary(seeded_session, animal, _species(seeded_session, GECKO))

    calcium = next(d for d in summary.doses if d.line.topic is SupplementTopic.CALCIUM)
    codes = {product.code for product in calcium.products}
    assert "calcium_plain" in codes
    # Limestone blocks are for tortoises and turtles, not for a gecko.
    assert "calcium_block_limestone" not in codes


def test_an_animal_with_no_place_gets_the_species_warmth(seeded_session: Session) -> None:
    animal = _animal(seeded_session, GECKO)
    species = _species(seeded_session, GECKO)

    summary = summaries.animal_summary(seeded_session, animal, species)

    assert summary.place is None
    assert summary.fit is None
    assert summary.substrates_here == []
    assert summary.wrong_floor == []
    assert summary.climate
    assert not any(target.own for target in summary.climate)
    assert {target.target.species_id for target in summary.climate} == {species.id}


def test_a_place_s_own_target_replaces_the_species_one_of_the_same_role(
    seeded_session: Session,
) -> None:
    place = _place(seeded_session, "Box 1")
    own = ClimateTarget(
        enclosure_id=place.id,
        role=EntityRole.TEMP_WARM,
        season=Season.YEAR_ROUND,
        day_min_tenths=300,
        day_max_tenths=330,
    )
    seeded_session.add(own)
    seeded_session.flush()
    animal = _animal(seeded_session, GECKO, place=place)

    summary = summaries.animal_summary(seeded_session, animal, _species(seeded_session, GECKO))

    warm = [target for target in summary.climate if target.target.role is EntityRole.TEMP_WARM]
    assert len(warm) == 1
    assert warm[0].own
    assert warm[0].target.id == own.id
    others = [t for t in summary.climate if t.target.role is not EntityRole.TEMP_WARM]
    assert others
    assert not any(target.own for target in others)


def test_the_floor_of_its_place_is_judged_for_its_species(seeded_session: Session) -> None:
    place = _place(seeded_session, "Box 2", "sand", "soil_sand", "aspen")
    animal = _animal(seeded_session, GECKO, place=place)

    summary = summaries.animal_summary(seeded_session, animal, _species(seeded_session, GECKO))

    ratings = {here.substrate.code: here.rating for here in summary.substrates_here}
    assert ratings == {
        "sand": SubstrateRating.NEVER,
        "soil_sand": SubstrateRating.RECOMMENDED,
        "aspen": None,
    }
    assert [here.substrate.code for here in summary.wrong_floor] == ["sand"]
    assert summary.place is not None
    assert summary.fit is not None


def test_the_floor_of_another_place_is_not_counted(seeded_session: Session) -> None:
    _place(seeded_session, "Box 3", "sand")
    mine = _place(seeded_session, "Box 4", "paper")
    animal = _animal(seeded_session, GECKO, place=mine)

    summary = summaries.animal_summary(seeded_session, animal, _species(seeded_session, GECKO))

    assert [here.substrate.code for here in summary.substrates_here] == ["paper"]
    assert summary.wrong_floor == []


# One species


def test_the_species_sheet_is_made_from_the_rows_of_its_card(seeded_session: Session) -> None:
    species = _species(seeded_session, GECKO)

    summary = summaries.species_summary(seeded_session, species)

    assert summary.climate
    assert {line.topic for line in summary.supplements} >= {
        SupplementTopic.CALCIUM,
        SupplementTopic.D3,
    }
    assert "calcium_plain" in {p.code for p in summary.products[SupplementTopic.CALCIUM]}
    assert "sand" in {substrate.code for substrate in summary.floor.never}
    assert "soil_sand" in {substrate.code for substrate in summary.floor.recommended}
    roles = [row.role for row in summary.diet]
    assert roles == [role for role in DietRole if role in roles]
    assert all(row.lines for row in summary.diet)
    assert all(line.role is DietRole.NEVER for line in summary.never_fed)


# The pages


def _gecko_in_a_box(status: AnimalStatus = AnimalStatus.BREEDING) -> tuple[int, int]:
    with session_scope() as session:
        place = _place(session, "Box B3", "sand")
        animal = _animal(session, GECKO, status=status, sex=Sex.FEMALE, place=place, uid="EM-0002")
        animal.name = "Luna"
        return animal.id, animal.species_id


def _gecko_id() -> int:
    with session_scope() as session:
        return _species(session, GECKO).id


def test_the_species_sheet_is_shown_in_english(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        species_id = _gecko_id()
        page = client.get(f"/catalogue/{species_id}/summary")

    assert page.status_code == HTTPStatus.OK
    assert "Eublepharis macularius" in page.text
    assert "Print" in page.text
    assert "From the HerpKeeper catalogue" in page.text
    assert "What to buy:" in page.text
    assert f'href="/catalogue/{species_id}"' in page.text


def test_the_species_sheet_is_shown_in_czech(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        page = client.get(f"/catalogue/{_gecko_id()}/summary")

    assert page.status_code == HTTPStatus.OK
    assert "Vytisknout" in page.text
    assert "Z katalogu HerpKeeperu" in page.text
    assert "Mláďata: interval" in page.text


def test_a_species_that_is_not_there_has_no_sheet(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        answer = client.get(f"/catalogue/{MISSING_ID}/summary")

    assert answer.status_code == HTTPStatus.NOT_FOUND


def test_the_species_card_points_at_its_sheet(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        species_id = _gecko_id()
        card = client.get(f"/catalogue/{species_id}")

    assert card.status_code == HTTPStatus.OK
    assert f'href="/catalogue/{species_id}/summary"' in card.text
    assert "On one sheet" in card.text


def test_the_animal_page_carries_its_care(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        animal_id, species_id = _gecko_in_a_box()
        page = client.get(f"/animals/{animal_id}")

    assert page.status_code == HTTPStatus.OK
    care = page.text.partition('id="care"')[2]
    assert care
    assert "How to look after it" in page.text
    assert "Breeding female" in care
    assert f'href="/animals/{animal_id}/care"' in care
    assert f'href="/catalogue/{species_id}/summary"' in care
    assert "What to buy:" in care
    # Sand lies in its box, and a leopard gecko must never be kept on it.
    place = care.partition("Its place")[2].partition("What it can be kept on")[0]
    assert "Box B3" in place
    assert 'chip small warn-high">Never' in place


def test_the_printed_care_sheet_has_no_links_to_follow(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        animal_id, _ = _gecko_in_a_box()
        sheet = client.get(f"/animals/{animal_id}/care")

    assert sheet.status_code == HTTPStatus.OK
    assert "Luna" in sheet.text
    assert "EM-0002" in sheet.text
    assert "From HerpKeeper," in sheet.text
    assert "Box B3" in sheet.text
    assert 'href="/housing/' not in sheet.text
    assert 'href="/catalogue/mixes/' not in sheet.text
    assert "What to buy:" not in sheet.text


def test_the_care_sheet_is_in_czech_for_a_czech_reader(build_client: ClientFactory) -> None:
    with build_client(CZECH) as client:
        animal_id, _ = _gecko_in_a_box(AnimalStatus.JUVENILE)
        sheet = client.get(f"/animals/{animal_id}/care")

    assert sheet.status_code == HTTPStatus.OK
    assert "Krmí se jako mládě" in sheet.text
    assert "Vytisknout" in sheet.text
    assert "Z HerpKeeperu" in sheet.text


def test_an_animal_that_is_not_there_has_no_care_sheet(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        answer = client.get(f"/animals/{MISSING_ID}/care")

    assert answer.status_code == HTTPStatus.NOT_FOUND


def test_a_removed_animal_has_no_care_sheet(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        animal_id, _ = _gecko_in_a_box()
        with session_scope() as session:
            animal = session.get(Animal, animal_id)
            assert animal is not None
            animal.deleted_at = datetime(2026, 9, 1, tzinfo=UTC)
        answer = client.get(f"/animals/{animal_id}/care")

    assert answer.status_code == HTTPStatus.NOT_FOUND
