"""Every table out as one ZIP, and the same rows back into an empty install."""

from __future__ import annotations

import base64
import csv
import io
import json
import shutil
import zipfile
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from http import HTTPStatus
from pathlib import Path
from typing import Any

import httpx2
import pytest
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session, sessionmaker

from app import data_export, housing_wizard
from app.catalogue_source import version as catalogue_version
from app.db import create_database_engine, session_scope
from app.enums import EventType, ReminderKind, SaleChannel, Sex
from app.ingress import CSRF_COOKIE
from app.models import Animal, BreederProfile, Event, Reminder, Sale, Species
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
MOMENT = datetime(2026, 9, 29, 1, 30, tzinfo=UTC)
# Not valid UTF-8 on purpose: a picture is bytes, not text.
LOGO = b"\x89PNG\r\n\x1a\n\x00\xff\xfe"


def _species_id(session: Session) -> int:
    species = session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    return species.id


def _collection(session: Session) -> None:
    """A small synthetic collection touching the awkward kinds of value.

    The father is entered after his offspring, so a straight insert in
    identifier order would point at an animal that does not exist yet.
    """
    housing_wizard.build_cabinet(
        session,
        {
            "name": "S9",
            "width_mm": "1200",
            "height_mm": "2000",
            "panel_mm": "18",
            "plinth_mm": "60",
            "new_room": "Pokoj",
            "level_kind": ["rack", "terrarium"],
            "level_height_mm": ["900", "600"],
            "level_label": ["", ""],
            "level_shelves": ["3", ""],
            "level_columns": ["2", ""],
        },
    )
    species_id = _species_id(session)
    child = Animal(uid="EX-0001", name="Mladá", species_id=species_id, sex=Sex.FEMALE)
    session.add(child)
    session.flush()
    father = Animal(uid="EX-0002", name="Otec", species_id=species_id, sex=Sex.MALE)
    session.add(father)
    session.flush()
    child.sire_id = father.id
    session.add(
        Event(
            animal_id=child.id,
            type=EventType.WEIGHT,
            ts=MOMENT - timedelta(days=3),
            payload={"grams": "182"},
            note="po svleku",
        )
    )
    session.add(
        Sale(
            animal_id=father.id,
            asking_price=Decimal("2500.50"),
            deposit=Decimal("500"),
            channel=SaleChannel.EXPO,
            reserved_at=MOMENT,
        )
    )
    session.add(
        Reminder(kind=ReminderKind.CUSTOM, note="Veterinář", due_at=MOMENT + timedelta(days=2))
    )
    session.add(BreederProfile(name="Chov", logo_png=LOGO))
    session.flush()


def _raw_rows(connection: Any) -> dict[str, list[tuple[Any, ...]]]:  # noqa: ANN401
    rows: dict[str, list[tuple[Any, ...]]] = {}
    for model in data_export.tables():
        names = ", ".join(f'"{item.name}"' for item in model.columns)
        order = ", ".join(f'"{item.name}"' for item in model.primary_key.columns)
        statement = text(f'SELECT {names} FROM "{model.name}" ORDER BY {order}')  # noqa: S608
        rows[model.name] = [tuple(row) for row in connection.execute(statement)]
    return rows


def _export(session: Session) -> bytes:
    buffer = io.BytesIO()
    data_export.write_export(session, buffer, MOMENT)
    return buffer.getvalue()


@pytest.fixture
def empty_install(tmp_path: Path, template_database: Path) -> Iterator[Engine]:
    """A second database, migrated and seeded like a fresh install."""
    path = tmp_path / "fresh.db"
    shutil.copyfile(template_database, path)
    engine = create_database_engine(path)
    yield engine
    engine.dispose()


def test_the_export_holds_every_table_twice_and_a_manifest(seeded_session: Session) -> None:
    _collection(seeded_session)

    archive = zipfile.ZipFile(io.BytesIO(_export(seeded_session)))

    names = set(archive.namelist())
    for model in data_export.tables():
        assert f"json/{model.name}.json" in names
        assert f"csv/{model.name}.csv" in names
    manifest = json.loads(archive.read("manifest.json"))
    assert manifest["format"] == data_export.FORMAT
    assert manifest["tables"]["animal"] == 2
    assert manifest["schema_revision"]
    assert manifest["catalogue_version"] == catalogue_version()
    assert manifest["created_at"] == MOMENT.isoformat()


def test_the_csv_opens_in_a_spreadsheet(seeded_session: Session) -> None:
    _collection(seeded_session)

    archive = zipfile.ZipFile(io.BytesIO(_export(seeded_session)))
    text_content = archive.read("csv/animal.csv").decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text_content)))

    assert [row["uid"] for row in rows] == ["EX-0001", "EX-0002"]
    assert rows[0]["name"] == "Mladá"
    assert rows[1]["dam_id"] == ""


def test_values_are_written_as_the_database_holds_them(seeded_session: Session) -> None:
    _collection(seeded_session)

    archive = zipfile.ZipFile(io.BytesIO(_export(seeded_session)))
    sale = json.loads(archive.read("json/sale.json"))[0]
    event = json.loads(archive.read("json/event.json"))[0]

    assert sale["asking_price"] == "2500.50"
    assert sale["deposit"] == "500.00"
    assert sale["channel"] == "expo"
    assert sale["reserved_at"].startswith("2026-09-29 01:30:00")
    assert json.loads(event["payload"]) == {"grams": "182"}


def test_an_export_comes_back_row_for_row(seeded_session: Session, empty_install: Engine) -> None:
    _collection(seeded_session)
    seeded_session.commit()
    original = _raw_rows(seeded_session.connection())
    exported = _export(seeded_session)

    with sessionmaker(bind=empty_install)() as session:
        report = data_export.read_export(session, io.BytesIO(exported))
        session.commit()
    with empty_install.connect() as connection:
        restored = _raw_rows(connection)

    assert restored == original
    assert report.tables == len(data_export.tables())
    assert report.counts["animal"] == 2
    assert report.rows == sum(len(rows) for rows in original.values())


def test_the_restored_collection_reads_the_same(
    seeded_session: Session, empty_install: Engine
) -> None:
    _collection(seeded_session)
    seeded_session.commit()
    exported = _export(seeded_session)

    with sessionmaker(bind=empty_install)() as session:
        data_export.read_export(session, io.BytesIO(exported))
        session.commit()
        child = session.scalar(select(Animal).where(Animal.uid == "EX-0001"))
        sale = session.scalar(select(Sale))

        assert child is not None
        assert child.sire_id is not None
        father = session.get(Animal, child.sire_id)
        assert father is not None
        assert father.uid == "EX-0002"
        assert sale is not None
        assert sale.asking_price == Decimal("2500.50")
        assert sale.reserved_at == MOMENT


def test_an_install_with_records_of_its_own_is_left_alone(seeded_session: Session) -> None:
    _collection(seeded_session)
    seeded_session.commit()
    exported = _export(seeded_session)

    with pytest.raises(data_export.ExportError) as raised:
        data_export.read_export(seeded_session, io.BytesIO(exported))

    assert raised.value.reason == data_export.REASON_NOT_EMPTY
    assert "animal" in raised.value.names


def test_an_export_of_another_schema_is_refused(
    seeded_session: Session, empty_install: Engine
) -> None:
    source = zipfile.ZipFile(io.BytesIO(_export(seeded_session)))
    changed = io.BytesIO()
    with zipfile.ZipFile(changed, "w") as target:
        for name in source.namelist():
            content = source.read(name)
            if name == "manifest.json":
                manifest = json.loads(content)
                manifest["schema_revision"] = "0001"
                manifest["app_version"] = "0.0.1"
                content = json.dumps(manifest).encode()
            target.writestr(name, content)

    with (
        sessionmaker(bind=empty_install)() as session,
        pytest.raises(data_export.ExportError) as raised,
    ):
        data_export.read_export(session, io.BytesIO(changed.getvalue()))

    assert raised.value.reason == data_export.REASON_SCHEMA
    assert raised.value.names == ["0.0.1"]


def test_a_file_that_is_not_a_zip_is_refused(empty_install: Engine) -> None:
    with (
        sessionmaker(bind=empty_install)() as session,
        pytest.raises(data_export.ExportError) as raised,
    ):
        data_export.read_export(session, io.BytesIO(b"not an archive"))

    assert raised.value.reason == data_export.REASON_ARCHIVE


def _without(exported: bytes, missing: str, replace: dict[str, bytes] | None = None) -> bytes:
    source = zipfile.ZipFile(io.BytesIO(exported))
    changed = io.BytesIO()
    with zipfile.ZipFile(changed, "w") as target:
        for name in source.namelist():
            if name == missing:
                continue
            target.writestr(name, (replace or {}).get(name, source.read(name)))
    return changed.getvalue()


def test_an_export_missing_a_table_is_refused(
    seeded_session: Session, empty_install: Engine
) -> None:
    exported = _without(_export(seeded_session), "json/animal.json")

    with (
        sessionmaker(bind=empty_install)() as session,
        pytest.raises(data_export.ExportError) as raised,
    ):
        data_export.read_export(session, io.BytesIO(exported))

    assert raised.value.reason == data_export.REASON_TABLE


def test_a_row_with_a_column_the_table_does_not_have_is_refused(
    seeded_session: Session, empty_install: Engine
) -> None:
    _collection(seeded_session)
    seeded_session.commit()
    exported = _export(seeded_session)
    rows = json.loads(zipfile.ZipFile(io.BytesIO(exported)).read("json/animal.json"))
    rows[0]["colour_of_the_lid"] = "green"
    changed = _without(exported, "", {"json/animal.json": json.dumps(rows).encode()})

    with (
        sessionmaker(bind=empty_install)() as session,
        pytest.raises(data_export.ExportError) as raised,
    ):
        data_export.read_export(session, io.BytesIO(changed))

    assert raised.value.reason == data_export.REASON_FORMAT
    assert raised.value.names == ["animal"]


def test_the_logo_travels_as_base64(seeded_session: Session) -> None:
    _collection(seeded_session)
    seeded_session.commit()

    archive = zipfile.ZipFile(io.BytesIO(_export(seeded_session)))
    written = json.loads(archive.read("json/breeder_profile.json"))[0]["logo_png"]
    in_csv = csv.DictReader(
        io.StringIO(archive.read("csv/breeder_profile.csv").decode("utf-8-sig"))
    )

    assert base64.b64decode(written, validate=True) == LOGO
    assert next(in_csv)["logo_png"] == written


@pytest.mark.parametrize("damaged", ["not base64!", "čeština", 12])
def test_a_logo_that_is_not_base64_is_refused(
    seeded_session: Session, empty_install: Engine, damaged: object
) -> None:
    _collection(seeded_session)
    seeded_session.commit()
    exported = _export(seeded_session)
    rows = json.loads(zipfile.ZipFile(io.BytesIO(exported)).read("json/breeder_profile.json"))
    rows[0]["logo_png"] = damaged
    changed = _without(exported, "", {"json/breeder_profile.json": json.dumps(rows).encode()})

    with (
        sessionmaker(bind=empty_install)() as session,
        pytest.raises(data_export.ExportError) as raised,
    ):
        data_export.read_export(session, io.BytesIO(changed))

    assert raised.value.reason == data_export.REASON_FORMAT
    assert raised.value.names == ["breeder_profile"]


def test_links_that_do_not_hold_refuse_the_whole_export(
    seeded_session: Session, empty_install: Engine
) -> None:
    _collection(seeded_session)
    seeded_session.commit()
    exported = _export(seeded_session)
    rows = json.loads(zipfile.ZipFile(io.BytesIO(exported)).read("json/event.json"))
    rows[0]["animal_id"] = 987654
    changed = _without(exported, "", {"json/event.json": json.dumps(rows).encode()})

    with sessionmaker(bind=empty_install)() as session:
        with pytest.raises(data_export.ExportError) as raised:
            data_export.read_export(session, io.BytesIO(changed))
        session.rollback()
        remaining = session.scalar(select(Species).where(Species.code == "python_regius"))

    assert raised.value.reason == data_export.REASON_INTEGRITY
    assert raised.value.names == ["event"]
    assert remaining is not None


def test_the_export_name_carries_the_moment() -> None:
    assert data_export.export_name(MOMENT) == "hissbook-export-20260929-0130.zip"


def _token(client: httpx2.Client) -> str:
    client.get("/data")
    return client.cookies[CSRF_COOKIE]


def test_the_overview_leads_to_the_data_screen(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/")

    assert "/data" in page.text


def test_the_export_is_offered_as_a_download(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        response = client.get("/data/export")

    assert response.status_code == HTTPStatus.OK
    assert response.headers["content-type"] == "application/zip"
    assert "attachment" in response.headers["content-disposition"]
    assert "hissbook-export-" in response.headers["content-disposition"]
    assert "manifest.json" in zipfile.ZipFile(io.BytesIO(response.content)).namelist()


def test_an_empty_install_offers_to_bring_an_export_back(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        exported = client.get("/data/export").content
        page = client.get("/data")
        response = client.post(
            "/data/import",
            data={"csrf_token": _token(client)},
            files={"archive": ("export.zip", exported, "application/zip")},
            follow_redirects=False,
        )
        after = client.get(response.headers["location"])

    assert 'name="archive"' in page.text
    assert response.status_code == HTTPStatus.SEE_OTHER
    assert "The export was brought back" in after.text


def test_an_install_with_animals_does_not_offer_the_import(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            session.add(Animal(uid="EX-0009", species_id=_species_id(session), sex=Sex.MALE))
        exported = client.get("/data/export").content
        page = client.get("/data")
        response = client.post(
            "/data/import",
            data={"csrf_token": _token(client)},
            files={"archive": ("export.zip", exported, "application/zip")},
            follow_redirects=False,
        )

    assert 'name="archive"' not in page.text
    assert "animal" in page.text
    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "nothing was changed" in response.text


def test_bringing_back_something_that_is_not_an_export_says_so(
    build_client: ClientFactory,
) -> None:
    with build_client(ENGLISH) as client:
        response = client.post(
            "/data/import",
            data={"csrf_token": _token(client)},
            files={"archive": ("photo.zip", b"PK-not-really", "application/zip")},
            follow_redirects=False,
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "Choose the ZIP file of an export." in response.text
