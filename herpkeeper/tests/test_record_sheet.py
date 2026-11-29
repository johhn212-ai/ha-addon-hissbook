"""The animal's whole record as a PDF."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from http import HTTPStatus

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import certificate, health, quarantine, record_sheet
from app.db import session_scope
from app.enums import EventType
from app.events import record
from app.models import Animal, Species
from tests.conftest import ClientFactory

pytestmark = pytest.mark.skipif(
    not certificate.fonts_available(), reason="DejaVu Sans is not installed here"
)
TODAY = date(2026, 11, 29)


def _animal(session: Session) -> tuple[Animal, Species]:
    species = session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    animal = Animal(uid="PR-0950", name="Žofka", species_id=species.id)
    session.add(animal)
    session.flush()
    return animal, species


def test_the_record_prints_everything_on_file(seeded_session: Session) -> None:
    animal, species = _animal(seeded_session)
    start = datetime(2026, 6, 1, 9, tzinfo=UTC)
    for week in range(8):
        record(
            seeded_session,
            EventType.WEIGHT,
            animal=animal,
            payload={"grams": 900 + 15 * week},
            ts=start + timedelta(weeks=week),
        )
    record(seeded_session, EventType.SHED, animal=animal, payload={"retained": ["eyecaps"]})
    record(seeded_session, EventType.FEED, animal=animal, payload={"accepted": True})
    case = health.open_case(
        seeded_session, animal, title="stomatitida", opened_on=None, note=None, today=TODAY
    )
    health.add_entry(seeded_session, case, kind="vet", day=None, text="výtěr", today=TODAY)
    quarantine.start(
        seeded_session, animal, started_on=None, planned_days="30", reason="nové", today=TODAY
    )

    pdf = record_sheet.render(
        seeded_session, record_sheet.data_for(seeded_session, animal, species, "Normal", TODAY)
    )

    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 5000


def test_an_animal_with_nothing_on_file_still_prints(seeded_session: Session) -> None:
    animal, species = _animal(seeded_session)
    pdf = record_sheet.render(
        seeded_session, record_sheet.data_for(seeded_session, animal, species, "Normal", TODAY)
    )
    assert pdf.startswith(b"%PDF")


def test_the_card_links_the_record_and_serves_it(build_client: ClientFactory) -> None:
    with build_client({"HERPKEEPER_LANGUAGE": "cs"}) as client:
        with session_scope() as session:
            animal_id = _animal(session)[0].id
        page = client.get(f"/animals/{animal_id}").text
        response = client.get(f"/animals/{animal_id}/record.pdf")

    assert f"/animals/{animal_id}/record.pdf" in page
    assert response.status_code == HTTPStatus.OK
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")
