"""Eggs taken out of a clutch, photos of it, and warnings before it hatches."""

from __future__ import annotations

import io
from datetime import UTC, date, datetime, timedelta
from http import HTTPStatus
from pathlib import Path

import pytest
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import reminders
from app.breeding import (
    REASON_REMOVAL,
    REASON_TOO_MANY,
    BreedingError,
    create_clutch,
    incubating,
    remove_eggs,
    still_to_hatch,
)
from app.db import session_scope
from app.enums import Sex
from app.i18n import local_today
from app.ingress import CSRF_COOKIE
from app.models import Animal, Clutch, Document, Species
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


def _female(session: Session) -> Animal:
    species = session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    female = Animal(uid="PR-0600", name="Máňa", species_id=species.id, sex=Sex.FEMALE)
    session.add(female)
    session.flush()
    return female


def _clutch(session: Session, laid: date | None = None) -> Clutch:
    return create_clutch(
        session, _female(session), laid or local_today() - timedelta(days=20), 8, 6, 2
    )


def test_only_fertile_eggs_lost_lower_what_is_still_to_hatch(seeded_session: Session) -> None:
    clutch = _clutch(seeded_session)
    remove_eggs(seeded_session, clutch, count=2, reason="slug", removed_on=local_today())
    assert still_to_hatch(seeded_session, clutch) == 6
    with pytest.raises(BreedingError) as no_more_slugs:
        remove_eggs(seeded_session, clutch, count=1, reason="infertile", removed_on=local_today())
    assert no_more_slugs.value.reason == REASON_TOO_MANY

    remove_eggs(seeded_session, clutch, count=6, reason="mould", removed_on=local_today())
    assert still_to_hatch(seeded_session, clutch) == 0
    assert clutch not in incubating(seeded_session)


@pytest.mark.parametrize(
    ("count", "reason", "days_after_laying"),
    [(0, "dead", 1), (1, "eaten", 1), (1, "dead", -1), (1, "dead", 9999)],
)
def test_a_removal_that_cannot_be_is_refused(
    seeded_session: Session, count: int, reason: str, days_after_laying: int
) -> None:
    clutch = _clutch(seeded_session)
    with pytest.raises(BreedingError) as refused:
        remove_eggs(
            seeded_session,
            clutch,
            count=count,
            reason=reason,
            removed_on=clutch.laid_date + timedelta(days=days_after_laying),
        )
    assert refused.value.reason == REASON_REMOVAL


def test_a_clutch_is_mentioned_a_week_and_two_days_ahead(seeded_session: Session) -> None:
    clutch = _clutch(seeded_session)
    now = datetime(2026, 11, 30, 9, tzinfo=UTC)
    today = now.date()

    clutch.hatch_from = today + timedelta(days=10)
    assert not [n for n in reminders.gather(seeded_session, now) if n.key.startswith("hatch:")]
    clutch.hatch_from = today + timedelta(days=6)
    week = [n.key for n in reminders.gather(seeded_session, now) if n.key.startswith("hatch:")]
    clutch.hatch_from = today + timedelta(days=2)
    close = [n.key for n in reminders.gather(seeded_session, now) if n.key.startswith("hatch:")]

    assert week == [f"hatch:{clutch.id}:{(today + timedelta(days=6)).isoformat()}:7"]
    assert close == [f"hatch:{clutch.id}:{(today + timedelta(days=2)).isoformat()}:2"]


def test_the_clutch_page_takes_out_eggs(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            clutch_id = _clutch(session).id
        page = client.get(f"/breeding/clutches/{clutch_id}").text
        assert "Eggs taken out" in page
        token = client.cookies[CSRF_COOKIE]
        response = client.post(
            f"/breeding/clutches/{clutch_id}/removals",
            data={"csrf_token": token, "count": "1", "reason": "dead", "note": "stopped growing"},
            follow_redirects=False,
        )
        after = client.get(response.headers["location"]).text

    assert response.status_code == HTTPStatus.SEE_OTHER
    assert "1\u00d7 died in the egg" in after
    assert "stopped growing" in after
    assert "5 fertile eggs are still to hatch." in after


def test_a_photo_of_the_clutch_is_kept_with_the_mother_and_shown_on_the_clutch(
    build_client: ClientFactory, tmp_path: Path
) -> None:
    buffer = io.BytesIO()
    Image.new("RGB", (800, 600), "#e8e0c8").save(buffer, format="PNG")
    with build_client({**ENGLISH, "HERPKEEPER_MEDIA_PATH": str(tmp_path / "media")}) as client:
        with session_scope() as session:
            clutch = _clutch(session)
            clutch_id, female_id = clutch.id, clutch.female_id
        client.get(f"/breeding/clutches/{clutch_id}")
        posted = client.post(
            f"/animals/{female_id}/media",
            data={"csrf_token": client.cookies[CSRF_COOKIE], "clutch_id": str(clutch_id)},
            files={"file": ("eggs.png", buffer.getvalue(), "image/png")},
            follow_redirects=False,
        )
        page = client.get(f"/breeding/clutches/{clutch_id}").text

    assert posted.status_code == HTTPStatus.SEE_OTHER
    assert f"/breeding/clutches/{clutch_id}" in posted.headers["location"]
    assert "/thumb" in page
    with session_scope() as session:
        kept = session.scalar(select(Document).where(Document.clutch_id == clutch_id))
        assert kept is not None
        assert kept.animal_id == female_id
