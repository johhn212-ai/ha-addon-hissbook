"""The card's pedigree: three generations back, every place present, known or not.

The animals, their identifiers and their names are invented.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app import pedigree
from app.db import session_scope
from app.enums import Sex
from app.models import Animal, Species
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


def _species_id(session: Session) -> int:
    species = session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    return species.id


def _animal(
    session: Session,
    uid: str,
    *,
    sex: Sex = Sex.UNKNOWN,
    sire: Animal | None = None,
    dam: Animal | None = None,
    name: str | None = None,
) -> Animal:
    animal = Animal(
        uid=uid,
        name=name,
        species_id=_species_id(session),
        sex=sex,
        sire_id=sire.id if sire is not None else None,
        dam_id=dam.id if dam is not None else None,
    )
    session.add(animal)
    session.flush()
    return animal


def _family(session: Session) -> Animal:
    """Return an animal with all fourteen ancestors recorded."""
    great = [
        _animal(session, f"T-3{index:02d}", sex=Sex.MALE if index % 2 else Sex.FEMALE)
        for index in range(1, 9)
    ]
    grand = [
        _animal(session, f"T-2{index + 1:02d}", sire=great[2 * index], dam=great[2 * index + 1])
        for index in range(4)
    ]
    parents = [
        _animal(session, f"T-1{index + 1:02d}", sire=grand[2 * index], dam=grand[2 * index + 1])
        for index in range(2)
    ]
    return _animal(session, "T-001", sire=parents[0], dam=parents[1])


def _uids(chart: pedigree.Pedigree) -> list[list[str | None]]:
    return [
        [slot.animal.uid if slot.animal is not None else None for slot in row]
        for row in chart.generations
    ]


def test_three_generations_come_back_sire_side_first(seeded_session: Session) -> None:
    chart = pedigree.of(seeded_session, _family(seeded_session))

    assert _uids(chart) == [
        ["T-101", "T-102"],
        ["T-201", "T-202", "T-203", "T-204"],
        [f"T-3{index:02d}" for index in range(1, 9)],
    ]
    assert [[slot.sire for slot in row] for row in chart.generations] == [
        [True, False] * (len(row) // 2) for row in chart.generations
    ]
    assert chart.known == 14
    assert not chart.repeated


def test_a_missing_ancestor_is_an_unknown_place_not_an_error(seeded_session: Session) -> None:
    grandsire = _animal(seeded_session, "T-201", sex=Sex.MALE)
    dam = _animal(seeded_session, "T-102", sex=Sex.FEMALE, sire=grandsire)
    subject = _animal(seeded_session, "T-001", dam=dam)

    chart = pedigree.of(seeded_session, subject)

    assert _uids(chart) == [
        [None, "T-102"],
        [None, None, "T-201", None],
        [None] * 8,
    ]
    assert chart.known == 2
    assert all(not slot.known for slot in chart.generations[2])


def test_a_bought_in_animal_has_a_chart_of_unknowns(seeded_session: Session) -> None:
    chart = pedigree.of(seeded_session, _animal(seeded_session, "T-001"))

    assert [len(row) for row in chart.generations] == [2, 4, 8]
    assert chart.known == 0


def test_line_breeding_marks_the_animal_in_both_places(seeded_session: Session) -> None:
    grandsire = _animal(seeded_session, "T-201", sex=Sex.MALE)
    sire = _animal(
        seeded_session, "T-101", sex=Sex.MALE, sire=grandsire, dam=_animal(seeded_session, "T-202")
    )
    dam = _animal(
        seeded_session,
        "T-102",
        sex=Sex.FEMALE,
        sire=grandsire,
        dam=_animal(seeded_session, "T-203"),
    )

    chart = pedigree.of(seeded_session, _animal(seeded_session, "T-001", sire=sire, dam=dam))

    grandparents = chart.generations[1]
    assert [slot.repeats for slot in grandparents] == [2, 1, 2, 1]
    assert chart.repeated


def test_an_animal_recorded_as_its_own_sire_does_not_loop(seeded_session: Session) -> None:
    subject = _animal(seeded_session, "T-001")
    subject.sire_id = subject.id
    seeded_session.flush()

    chart = pedigree.of(seeded_session, subject)

    assert _uids(chart) == [
        ["T-001", None],
        ["T-001", None, None, None],
        ["T-001"] + [None] * 7,
    ]
    assert chart.generations[0][0].repeats == 3


def test_a_removed_ancestor_stays_on_the_chart_without_a_link(seeded_session: Session) -> None:
    dam = _animal(seeded_session, "T-102", sex=Sex.FEMALE)
    dam.deleted_at = datetime.now(UTC)
    seeded_session.flush()

    chart = pedigree.of(seeded_session, _animal(seeded_session, "T-001", dam=dam))

    slot = chart.generations[0][1]
    assert slot.known
    assert not slot.listed


def test_the_chart_is_read_one_generation_at_a_time(seeded_session: Session) -> None:
    subject = _family(seeded_session)
    selects: list[str] = []

    def count(*arguments: Any) -> None:  # noqa: ANN401
        statement = str(arguments[2])
        if statement.lstrip().upper().startswith("SELECT"):
            selects.append(statement)

    bind = seeded_session.get_bind()
    event.listen(bind, "before_cursor_execute", count)
    try:
        pedigree.of(seeded_session, subject)
    finally:
        event.remove(bind, "before_cursor_execute", count)

    # A query per generation, then the named combinations, the names of the
    # complexes and the genes of all fourteen ancestors at once.
    assert len(selects) <= pedigree.GENERATIONS + 3


def _kept_family() -> tuple[int, int, int]:
    with session_scope() as session:
        grandsire = _animal(session, "T-201", sex=Sex.MALE, name="Grandsire")
        sire = _animal(session, "T-101", sex=Sex.MALE, sire=grandsire)
        dam = _animal(session, "T-102", sex=Sex.FEMALE, sire=grandsire)
        subject = _animal(session, "T-001", sire=sire, dam=dam)
        return subject.id, grandsire.id, _animal(session, "T-002").id


def test_the_card_shows_the_pedigree(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        subject_id, grandsire_id, _ = _kept_family()

        page = client.get(f"/animals/{subject_id}")

    assert "Pedigree" in page.text
    assert "Great-grandparents" in page.text
    assert f"/animals/{grandsire_id}" in page.text
    assert "Grandsire" in page.text
    assert "2× in this pedigree" in page.text  # noqa: RUF001 - the sign the chart prints
    assert "line breeding" in page.text
    assert page.text.count('class="pg-slot') == 14


def test_a_card_without_parents_leaves_the_pedigree_out(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        _, _, orphan_id = _kept_family()

        page = client.get(f"/animals/{orphan_id}")

    assert "Great-grandparents" not in page.text
    assert 'class="pg-slot' not in page.text
