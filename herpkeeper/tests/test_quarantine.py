"""Quarantine as a stretch of time: started, meant to last, ended."""

from __future__ import annotations

from datetime import UTC, date, datetime
from http import HTTPStatus

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import quarantine, reminders
from app.db import session_scope
from app.ingress import CSRF_COOKIE
from app.models import Animal, Quarantine, Species
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
TODAY = date(2026, 11, 29)


def _animal(session: Session, uid: str = "PR-0700") -> Animal:
    species = session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    animal = Animal(uid=uid, name="Kuli", species_id=species.id)
    session.add(animal)
    session.flush()
    return animal


def test_a_quarantine_runs_until_it_is_ended(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    row = quarantine.start(
        seeded_session,
        animal,
        started_on="2026-10-01",
        planned_days="60",
        reason="new arrival",
        today=TODAY,
    )
    stretch = quarantine.Stretch(row)

    assert stretch.planned_end == date(2026, 11, 30)
    assert stretch.days_in(TODAY) == 59
    assert stretch.days_left(TODAY) == 1
    assert quarantine.open_for(seeded_session, animal.id) is row
    with pytest.raises(quarantine.QuarantineError) as twice:
        quarantine.start(
            seeded_session, animal, started_on=None, planned_days=None, reason=None, today=TODAY
        )
    assert twice.value.reason == quarantine.REASON_OPEN

    with pytest.raises(quarantine.QuarantineError) as early:
        quarantine.end(seeded_session, row, ended_on="2026-09-01", today=TODAY)
    assert early.value.reason == quarantine.REASON_BEFORE
    quarantine.end(seeded_session, row, ended_on=None, today=TODAY)

    assert row.ended_on == TODAY
    assert quarantine.open_for(seeded_session, animal.id) is None
    assert stretch.days_left(TODAY) is None


@pytest.mark.parametrize("days", ["0", "366", "abc", "²"])
def test_a_length_out_of_range_is_refused(seeded_session: Session, days: str) -> None:
    animal = _animal(seeded_session)
    with pytest.raises(quarantine.QuarantineError) as refused:
        quarantine.start(
            seeded_session, animal, started_on=None, planned_days=days, reason=None, today=TODAY
        )
    assert refused.value.reason == quarantine.REASON_DAYS


def test_a_quarantine_past_its_planned_end_is_a_reminder(seeded_session: Session) -> None:
    animal = _animal(seeded_session)
    quarantine.start(
        seeded_session,
        animal,
        started_on="2026-10-01",
        planned_days="30",
        reason=None,
        today=TODAY,
    )
    notices = reminders.gather(seeded_session, datetime(2026, 11, 29, 9, tzinfo=UTC))
    care = [notice for notice in notices if notice.topic is reminders.Topic.CARE]

    assert len(care) == 1
    assert "Kuli" in care[0].line
    assert care[0].params == {"animal_id": animal.id}


def test_the_page_starts_and_ends_a_quarantine(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            animal_id = _animal(session).id
        page = client.get(f"/animals/{animal_id}")
        assert "Start a quarantine" in page.text
        token = client.cookies[CSRF_COOKIE]
        started = client.post(
            f"/animals/{animal_id}/quarantine",
            data={"csrf_token": token, "planned_days": "45", "reason": "mites"},
            follow_redirects=False,
        )
        running = client.get(started.headers["location"]).text
        with session_scope() as session:
            row = session.scalar(select(Quarantine).where(Quarantine.animal_id == animal_id))
            assert row is not None
            row_id = row.id
        ended = client.post(
            f"/animals/{animal_id}/quarantine/{row_id}/end",
            data={"csrf_token": token},
            follow_redirects=False,
        )
        after = client.get(ended.headers["location"]).text

    assert started.status_code == HTTPStatus.SEE_OTHER
    assert "In quarantine" in running
    assert "mites" in running
    assert "End the quarantine" in running
    assert "End the quarantine" not in after
    assert "Start a quarantine" in after
