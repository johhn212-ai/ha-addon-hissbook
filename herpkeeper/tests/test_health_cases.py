"""Health cases: opened, written up, medicated, closed."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from http import HTTPStatus

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import health, reminders
from app.db import session_scope
from app.ingress import CSRF_COOKIE
from app.models import Animal, HealthCase, Medication, Species
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
TODAY = date(2026, 11, 29)


def _animal(session: Session, uid: str = "PR-0800") -> Animal:
    species = session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    animal = Animal(uid=uid, name="Kulík", species_id=species.id)
    session.add(animal)
    session.flush()
    return animal


def _case(session: Session, animal: Animal) -> HealthCase:
    return health.open_case(
        session, animal, title="stomatitis", opened_on="2026-11-20", note=None, today=TODAY
    )


def test_a_course_says_what_is_due_and_moves_with_each_dose(seeded_session: Session) -> None:
    case = _case(seeded_session, _animal(seeded_session))
    medicine = health.add_medication(
        seeded_session,
        case,
        name="Baytril",
        dose="0.1 ml",
        every_days="2",
        first_on="2026-11-25",
        course_days="7",
        today=TODAY,
    )
    course = health.cases_for(seeded_session, case.animal_id)[0].courses[0]
    assert medicine.last_on == date(2026, 12, 1)
    assert course.planned == 4
    assert course.next_due == date(2026, 11, 25)
    assert [due.due_on for due in health.doses_due(seeded_session, TODAY)] == [date(2026, 11, 25)]

    for _ in range(4):
        health.give(seeded_session, medicine, day=None, today=TODAY)
    course = health.cases_for(seeded_session, case.animal_id)[0].courses[0]
    assert course.given == 4
    assert course.over
    assert health.doses_due(seeded_session, TODAY + timedelta(days=30)) == []
    with pytest.raises(health.HealthError) as over:
        health.give(seeded_session, medicine, day=None, today=TODAY)
    assert over.value.reason == health.REASON_DONE


def test_closing_a_case_stops_its_courses_and_locks_it(seeded_session: Session) -> None:
    case = _case(seeded_session, _animal(seeded_session))
    medicine = health.add_medication(
        seeded_session,
        case,
        name="F10",
        dose=None,
        every_days="1",
        first_on="2026-11-21",
        course_days=None,
        today=TODAY,
    )
    health.add_entry(
        seeded_session, case, kind="vet", day="2026-11-21", text="swab taken", today=TODAY
    )
    health.close_case(seeded_session, case, closed_on=None, outcome="healed", today=TODAY)

    assert case.closed_on == TODAY
    assert medicine.stopped_on == TODAY
    assert health.doses_due(seeded_session, TODAY) == []
    with pytest.raises(health.HealthError) as closed:
        health.add_entry(seeded_session, case, kind="check", day=None, text="ok", today=TODAY)
    assert closed.value.reason == health.REASON_CLOSED


@pytest.mark.parametrize(
    ("kind", "day", "text", "reason"),
    [
        ("dose", None, "x", health.REASON_KIND),
        ("vet", None, "  ", health.REASON_TEXT),
        ("vet", "2026-11-01", "x", health.REASON_BEFORE),
        ("vet", "2026-12-31", "x", health.REASON_DAY),
    ],
)
def test_an_entry_that_cannot_be_is_refused(
    seeded_session: Session, kind: str, day: str | None, text: str, reason: str
) -> None:
    case = _case(seeded_session, _animal(seeded_session))
    with pytest.raises(health.HealthError) as refused:
        health.add_entry(seeded_session, case, kind=kind, day=day, text=text, today=TODAY)
    assert refused.value.reason == reason


def test_a_dose_due_is_a_reminder(seeded_session: Session) -> None:
    case = _case(seeded_session, _animal(seeded_session))
    health.add_medication(
        seeded_session,
        case,
        name="Baytril",
        dose="0.1 ml",
        every_days="1",
        first_on="2026-11-29",
        course_days="5",
        today=TODAY,
    )
    notices = reminders.gather(seeded_session, datetime(2026, 11, 29, 9, tzinfo=UTC))
    care = [notice for notice in notices if notice.key.startswith("dose:")]
    assert len(care) == 1
    assert "Baytril 0.1 ml" in care[0].line
    assert "Kulík" in care[0].line


def test_the_page_opens_medicates_and_closes_a_case(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            animal_id = _animal(session).id
        page = client.get(f"/animals/{animal_id}").text
        assert "Open a new case" in page
        token = client.cookies[CSRF_COOKIE]
        client.post(
            f"/animals/{animal_id}/health",
            data={"csrf_token": token, "title": "mites"},
        )
        with session_scope() as session:
            case = session.scalar(select(HealthCase).where(HealthCase.animal_id == animal_id))
            assert case is not None
            case_id = case.id
        client.post(
            f"/animals/{animal_id}/health/{case_id}/medication",
            data={"csrf_token": token, "name": "Frontline", "every_days": "7", "course_days": "21"},
        )
        with session_scope() as session:
            medicine = session.scalar(select(Medication).where(Medication.case_id == case_id))
            assert medicine is not None
            medicine_id = medicine.id
        given = client.post(
            f"/animals/{animal_id}/health/{case_id}/medication/{medicine_id}/given",
            data={"csrf_token": token},
            follow_redirects=False,
        )
        running = client.get(given.headers["location"]).text
        client.post(
            f"/animals/{animal_id}/health/{case_id}/close",
            data={"csrf_token": token, "outcome": "clear"},
        )
        after = client.get(f"/animals/{animal_id}").text

    assert given.status_code == HTTPStatus.SEE_OTHER
    assert "1 open case" in running
    assert "1 of 3 given" in running
    assert "Frontline" in running
    assert "Outcome: clear" in after
    assert "1 open case" not in after
