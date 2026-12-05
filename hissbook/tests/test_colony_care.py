"""Keeping the feeders: chores of a colony, when they fall due, and the screens."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import colony_care as care
from app import feeder_records as records
from app import reminders
from app.db import session_scope
from app.enums import ColonyChoreKind, ColonyKind, FeederKind
from app.i18n import local_today
from app.ingress import CSRF_COOKIE
from app.models import Colony, ColonyChore, ColonyChoreLog, FeederSpecies
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


def _colony(session: Session, name: str = "Blue cage") -> Colony:
    feeder = session.scalar(select(FeederSpecies).where(FeederSpecies.kind == FeederKind.RODENT))
    assert feeder is not None
    colony = Colony(kind=ColonyKind.RODENT_BREEDING, species_id=feeder.id, name=name)
    session.add(colony)
    session.flush()
    return colony


def test_the_usual_chores_and_when_they_fall_due(seeded_session: Session) -> None:
    colony = _colony(seeded_session)
    added = care.add_usual(seeded_session, colony)
    assert [chore.kind for chore in added] == [
        ColonyChoreKind.FEED,
        ColonyChoreKind.WATER,
        ColonyChoreKind.BEDDING,
        ColonyChoreKind.CLEAN,
    ]
    assert care.add_usual(seeded_session, colony) == []

    today = local_today()
    bedding = next(chore for chore in added if chore.kind is ColonyChoreKind.BEDDING)
    # Never done: due today, so the schedule starts.
    assert {state.chore.id for colony_, state in care.due(seeded_session, today)} >= {bedding.id}
    care.done(
        seeded_session,
        bedding,
        at=datetime.now(UTC) - timedelta(days=9),
        note="aspen",
    )
    state = next(s for s in care.states(seeded_session, colony.id) if s.chore.id == bedding.id)
    assert state.due and state.late == 2
    assert state.last is not None and state.last.note == "aspen"

    care.done(seeded_session, bedding)
    state = next(s for s in care.states(seeded_session, colony.id) if s.chore.id == bedding.id)
    assert not state.due and state.days_left == 7

    lines = [notice.line for notice in reminders.gather(seeded_session)]
    assert any(line.startswith("Blue cage:") for line in lines)


def test_a_form_that_does_not_fit_is_refused() -> None:
    with pytest.raises(care.ChoreError):
        care.every_of("0")
    with pytest.raises(care.ChoreError):
        care.every_of("366")
    assert care.every_of("") is None
    with pytest.raises(care.ChoreError):
        care.label_of("", ColonyChoreKind.OTHER)
    with pytest.raises(care.ChoreError):
        care.kind_of("dance")


def test_a_colony_taken_away_takes_its_chores(seeded_session: Session) -> None:
    colony = _colony(seeded_session, "Going")
    chore = care.add(seeded_session, colony, ColonyChoreKind.CLEAN, None, 7)
    care.done(seeded_session, chore)
    records.remove_colony(seeded_session, colony)

    assert seeded_session.scalar(select(func.count()).select_from(ColonyChore)) == 0
    assert seeded_session.scalar(select(func.count()).select_from(ColonyChoreLog)) == 0


def test_chores_on_the_screens(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            colony_id = _colony(session).id
        card = client.get(f"/feeders/{colony_id}").text
        token = client.cookies[CSRF_COOKIE]
        client.post(f"/feeders/{colony_id}/chores/usual", data={"csrf_token": token})
        with session_scope() as session:
            feed = session.scalar(
                select(ColonyChore).where(ColonyChore.kind == ColonyChoreKind.FEED)
            )
            assert feed is not None
            feed_id = feed.id
        due_page = client.get("/feeders").text
        done = client.post(
            f"/feeders/{colony_id}/chores/{feed_id}/done",
            data={"csrf_token": token, "note": "granules, carrot", "back": "stock"},
        )
        late = client.post(
            f"/feeders/{colony_id}/chores/{feed_id}/done",
            data={"csrf_token": token, "when": "2999-01-01T10:00"},
        )
        refused = client.post(
            f"/feeders/{colony_id}/chores",
            data={"csrf_token": token, "kind": "clean", "every_days": "999"},
        )
        after = client.get(f"/feeders/{colony_id}").text

    assert "Set up the usual" in card
    assert "To do in the feeder room" in due_page
    assert "Written down." in done.text
    assert "cannot be in the future" in late.text
    assert "Every 1 to 365 days" in refused.text
    assert "granules, carrot" in after
    assert "Feeding the feeders" in after
