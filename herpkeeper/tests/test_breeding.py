"""Pairings, clutches and the hatch, with the rules that keep a record honest.

A clutch attributed to the wrong male is a genetic record that stays wrong for
the life of every animal in it, and nobody finds out until the next generation.
That is why almost every test here is about something being refused.
"""

from __future__ import annotations

from datetime import date
from http import HTTPStatus

import httpx2
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.breeding import (
    REASON_DUPLICATE,
    REASON_EGGS,
    REASON_NO_FERTILE,
    REASON_SAME_ANIMAL,
    REASON_SEX,
    REASON_SPECIES,
    REASON_TOO_MANY,
    BreedingError,
    countdown,
    create_clutch,
    create_pairing,
    hatch,
    incubating,
    record_pairing_event,
    season_of,
)
from app.db import session_scope
from app.enums import (
    AnimalStatus,
    HatchPrecision,
    Origin,
    PairingEventType,
    PairingStatus,
    Sex,
)
from app.ingress import CSRF_COOKIE
from app.models import Animal, Clutch, Pairing, Species
from tests.conftest import ClientFactory

LAID = date(2026, 5, 20)


def _species(session: Session, code: str = "python_regius") -> Species:
    species = session.scalar(select(Species).where(Species.code == code))
    assert species is not None
    return species


def _animal(session: Session, uid: str, sex: Sex, code: str = "python_regius") -> Animal:
    animal = Animal(uid=uid, species_id=_species(session, code).id, sex=sex)
    session.add(animal)
    session.flush()
    return animal


def _pair(session: Session) -> tuple[Animal, Animal]:
    return _animal(session, "PR-7001", Sex.MALE), _animal(session, "PR-7002", Sex.FEMALE)


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (date(2026, 9, 28), "2026/27"),
        (date(2026, 7, 1), "2026/27"),
        (date(2026, 6, 30), "2025/26"),
        (date(2027, 2, 14), "2026/27"),
        (date(2099, 8, 1), "2099/00"),
    ],
)
def test_the_season_straddles_the_turn_of_the_year(day: date, expected: str) -> None:
    assert season_of(day) == expected


def test_a_pairing_is_one_male_and_one_female(seeded_session: Session) -> None:
    male, female = _pair(seeded_session)

    pairing = create_pairing(seeded_session, male, female, season="2026/27")

    assert pairing.id is not None
    assert pairing.status is PairingStatus.PLANNED
    assert pairing.season == "2026/27"


def test_an_animal_cannot_be_paired_with_itself(seeded_session: Session) -> None:
    male, _ = _pair(seeded_session)

    with pytest.raises(BreedingError) as raised:
        create_pairing(seeded_session, male, male)

    assert raised.value.reason == REASON_SAME_ANIMAL


def test_two_of_the_same_sex_are_refused(seeded_session: Session) -> None:
    first = _animal(seeded_session, "PR-7010", Sex.MALE)
    second = _animal(seeded_session, "PR-7011", Sex.MALE)

    with pytest.raises(BreedingError) as raised:
        create_pairing(seeded_session, first, second)

    assert raised.value.reason == REASON_SEX


def test_two_species_are_refused(seeded_session: Session) -> None:
    male = _animal(seeded_session, "PR-7020", Sex.MALE)
    female = _animal(seeded_session, "PV-7021", Sex.FEMALE, code="pogona_vitticeps")

    with pytest.raises(BreedingError) as raised:
        create_pairing(seeded_session, male, female)

    assert raised.value.reason == REASON_SPECIES


def test_the_same_pair_is_not_recorded_twice_in_one_season(seeded_session: Session) -> None:
    male, female = _pair(seeded_session)
    create_pairing(seeded_session, male, female, season="2026/27")

    with pytest.raises(BreedingError) as raised:
        create_pairing(seeded_session, male, female, season="2026/27")

    assert raised.value.reason == REASON_DUPLICATE


def test_the_same_pair_may_be_recorded_again_next_season(seeded_session: Session) -> None:
    male, female = _pair(seeded_session)
    create_pairing(seeded_session, male, female, season="2026/27")

    again = create_pairing(seeded_session, male, female, season="2027/28")

    assert again.id is not None


def test_the_first_milestone_starts_the_pairing_off(seeded_session: Session) -> None:
    male, female = _pair(seeded_session)
    pairing = create_pairing(seeded_session, male, female)

    record_pairing_event(seeded_session, pairing, PairingEventType.LOCK)

    assert pairing.status is PairingStatus.ACTIVE


def test_a_clutch_takes_its_window_from_the_species(seeded_session: Session) -> None:
    male, female = _pair(seeded_session)
    pairing = create_pairing(seeded_session, male, female)

    clutch = create_clutch(
        seeded_session, female, LAID, eggs_total=8, eggs_fertile=7, eggs_slug=1, pairing=pairing
    )

    # A ball python incubates 58 to 62 days in the shipped reference data.
    assert clutch.hatch_from == date(2026, 7, 17)
    assert clutch.hatch_to == date(2026, 7, 21)
    assert clutch.incubation_temp_c is not None
    assert pairing.status is PairingStatus.DONE


def test_more_fertile_eggs_than_eggs_is_refused(seeded_session: Session) -> None:
    _, female = _pair(seeded_session)

    with pytest.raises(BreedingError) as raised:
        create_clutch(seeded_session, female, LAID, eggs_total=6, eggs_fertile=7)

    assert raised.value.reason == REASON_EGGS


def test_fertile_and_slugs_cannot_exceed_what_was_laid(seeded_session: Session) -> None:
    _, female = _pair(seeded_session)

    with pytest.raises(BreedingError):
        create_clutch(seeded_session, female, LAID, eggs_total=6, eggs_fertile=5, eggs_slug=3)


def test_the_countdown_says_how_long_is_left(seeded_session: Session) -> None:
    _, female = _pair(seeded_session)
    clutch = create_clutch(seeded_session, female, LAID, eggs_total=8, eggs_fertile=8)

    waiting = countdown(clutch, today=date(2026, 7, 1))
    open_window = countdown(clutch, today=date(2026, 7, 19))
    past = countdown(clutch, today=date(2026, 7, 25))

    assert waiting.days_to_first == 16
    assert not waiting.due
    assert open_window.due
    assert not open_window.overdue
    assert past.overdue


def test_the_hatch_makes_animals_with_their_parents_and_their_clutch(
    seeded_session: Session,
) -> None:
    male, female = _pair(seeded_session)
    pairing = create_pairing(seeded_session, male, female)
    clutch = create_clutch(
        seeded_session, female, LAID, eggs_total=8, eggs_fertile=6, pairing=pairing
    )

    babies = hatch(seeded_session, clutch, count=5, hatched_on=date(2026, 7, 14))

    assert len(babies) == 5
    assert clutch.hatched_count == 5
    for baby in babies:
        assert baby.sire_id == male.id
        assert baby.dam_id == female.id
        assert baby.clutch_id == clutch.id
        assert baby.sex is Sex.UNKNOWN
        assert baby.status is AnimalStatus.JUVENILE
        assert baby.origin is Origin.OWN
        assert baby.hatch_precision is HatchPrecision.DAY
        assert baby.hatch_date == date(2026, 7, 14)
    assert len({baby.uid for baby in babies}) == 5


def test_a_hatchling_carries_no_genetics_nobody_looked_at(seeded_session: Session) -> None:
    """A calculator says what is likely. A record says what is."""
    male, female = _pair(seeded_session)
    pairing = create_pairing(seeded_session, male, female)
    clutch = create_clutch(
        seeded_session, female, LAID, eggs_total=4, eggs_fertile=4, pairing=pairing
    )

    baby = hatch(seeded_session, clutch, count=1)[0]

    from app.animals import carried_genes

    assert carried_genes(seeded_session, [baby.id])[baby.id] == []


def test_more_hatchlings_than_fertile_eggs_are_refused(seeded_session: Session) -> None:
    _, female = _pair(seeded_session)
    clutch = create_clutch(seeded_session, female, LAID, eggs_total=8, eggs_fertile=3)

    with pytest.raises(BreedingError) as raised:
        hatch(seeded_session, clutch, count=4)

    assert raised.value.reason == REASON_TOO_MANY
    assert clutch.hatched_count == 0


def test_a_clutch_hatches_in_more_than_one_go(seeded_session: Session) -> None:
    """Eggs do not all cut on the same morning."""
    _, female = _pair(seeded_session)
    clutch = create_clutch(seeded_session, female, LAID, eggs_total=8, eggs_fertile=6)

    hatch(seeded_session, clutch, count=4)
    hatch(seeded_session, clutch, count=2)

    assert clutch.hatched_count == 6
    with pytest.raises(BreedingError) as raised:
        hatch(seeded_session, clutch, count=1)
    assert raised.value.reason == REASON_NO_FERTILE


def test_a_clutch_with_no_fertile_eggs_produces_nothing(seeded_session: Session) -> None:
    _, female = _pair(seeded_session)
    clutch = create_clutch(seeded_session, female, LAID, eggs_total=5, eggs_fertile=0, eggs_slug=5)

    with pytest.raises(BreedingError) as raised:
        hatch(seeded_session, clutch, count=1)

    assert raised.value.reason == REASON_NO_FERTILE


def test_what_is_still_incubating_leaves_out_what_has_hatched(
    seeded_session: Session,
) -> None:
    _, female = _pair(seeded_session)
    waiting = create_clutch(seeded_session, female, LAID, eggs_total=8, eggs_fertile=6)
    finished = create_clutch(seeded_session, female, date(2026, 1, 3), eggs_total=4, eggs_fertile=2)
    hatch(seeded_session, finished, count=2)

    assert [clutch.id for clutch in incubating(seeded_session)] == [waiting.id]


def test_the_uid_of_a_hatchling_continues_the_species_series(
    seeded_session: Session,
) -> None:
    male, female = _pair(seeded_session)
    pairing = create_pairing(seeded_session, male, female)
    clutch = create_clutch(
        seeded_session, female, LAID, eggs_total=3, eggs_fertile=3, pairing=pairing
    )

    babies = hatch(seeded_session, clutch, count=3)

    assert all(baby.uid.startswith("PR-") for baby in babies)
    numbers = sorted(int(baby.uid.split("-")[1]) for baby in babies)
    assert numbers == list(range(numbers[0], numbers[0] + 3))


def _post(client: httpx2.Client, url: str, payload: dict[str, str]) -> httpx2.Response:
    client.get("/breeding")
    token = client.cookies[CSRF_COOKIE]
    return client.post(url, data={**payload, "csrf_token": token}, follow_redirects=False)


def test_the_season_screen_starts_empty_and_offers_a_pairing(
    build_client: ClientFactory,
) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        page = client.get("/breeding")

    assert page.status_code == HTTPStatus.OK
    assert "Nothing is paired for this season yet." in page.text
    assert "Put a pair together" in page.text


def test_a_pairing_is_made_from_the_screen(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            male = _animal(session, "PR-7100", Sex.MALE).id
            female = _animal(session, "PR-7101", Sex.FEMALE).id

        response = _post(
            client,
            "/breeding/pairings",
            {"male_id": str(male), "female_id": str(female), "season": "2026/27"},
        )
        page = client.get(response.headers["location"])

    assert response.status_code == HTTPStatus.SEE_OTHER
    assert "PR-7100" in page.text
    assert "PR-7101" in page.text


def test_the_screen_says_why_a_pairing_was_refused(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            male = _animal(session, "PR-7110", Sex.MALE).id
            other = _animal(session, "PR-7111", Sex.MALE).id

        response = _post(
            client,
            "/breeding/pairings",
            {"male_id": str(male), "female_id": str(other), "season": "2026/27"},
        )
        page = client.get(response.headers["location"])

    assert "one male and one female" in page.text


def test_the_whole_season_runs_through_the_screens(build_client: ClientFactory) -> None:
    """Pair, note a lock, record eggs, hatch: the path a keeper actually walks."""
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            male = _animal(session, "PR-7200", Sex.MALE).id
            female = _animal(session, "PR-7201", Sex.FEMALE).id

        _post(
            client,
            "/breeding/pairings",
            {"male_id": str(male), "female_id": str(female), "season": "2026/27"},
        )
        with session_scope() as session:
            pairing_id = session.scalars(select(Pairing)).one().id

        _post(
            client,
            f"/breeding/pairings/{pairing_id}/events",
            {"type": "lock", "on": "2026-02-01", "note": "third night"},
        )
        _post(
            client,
            f"/breeding/pairings/{pairing_id}/clutches",
            {
                "laid_date": "2026-05-20",
                "eggs_total": "8",
                "eggs_fertile": "6",
                "eggs_slug": "2",
            },
        )
        with session_scope() as session:
            clutch_id = session.scalars(select(Clutch)).one().id

        response = _post(
            client,
            f"/breeding/clutches/{clutch_id}/hatch",
            {"count": "6", "hatched_on": "2026-07-14"},
        )
        page = client.get(response.headers["location"])

    assert "6 hatchlings" in page.text
    with session_scope() as session:
        babies = list(session.scalars(select(Animal).where(Animal.clutch_id == clutch_id)))
        assert len(babies) == 6
        assert all(baby.sire_id == male and baby.dam_id == female for baby in babies)


def test_the_screen_refuses_more_hatchlings_than_there_are_eggs(
    build_client: ClientFactory,
) -> None:
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        with session_scope() as session:
            female = _animal(session, "PR-7300", Sex.FEMALE)
            clutch = create_clutch(session, female, LAID, eggs_total=4, eggs_fertile=2)
            clutch_id = clutch.id

        response = _post(client, f"/breeding/clutches/{clutch_id}/hatch", {"count": "3"})
        page = client.get(response.headers["location"])

    assert "more hatchlings than the clutch has fertile eggs" in page.text
    with session_scope() as session:
        assert session.scalars(select(Animal).where(Animal.clutch_id == clutch_id)).all() == []
