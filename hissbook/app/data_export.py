"""Every record the add-on keeps, as one ZIP a keeper can open or bring back.

The nightly backup is a copy of the database file: exact, but readable only by
this add-on. The export is the other half. Each table is written twice — as
CSV for a spreadsheet and as JSON for the way back — with a manifest that
says which add-on, which schema and how many rows.

Values are written exactly as the database holds them. An instant is the UTC
text the database stores, an amount of money is its two-decimal text, a list
is its JSON text and a choice is the value, not a translated label. Only a
picture kept in the database (the breeder's logo) is spelled out as base64,
because neither JSON nor CSV can hold bytes. Nothing is formatted for a
reader, so nothing is lost on the way back: importing an export gives
the same rows, the same identifiers and the same links between them.

Bringing an export back replaces everything, so it is only accepted into a
collection that has nothing of the keeper's own in it yet — a new install, or
one that was just set up. Merging two collections row by row would have to
decide which of two animals called PR-0001 is the real one, and that is not a
question a file can answer.
"""

from __future__ import annotations

import base64
import csv
import io
import json
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from typing import IO, Any, Final

from sqlalchemy import Connection, LargeBinary, Table, column, func, select, table
from sqlalchemy.orm import Session

from app import __version__
from app.catalogue_source import version as catalogue_version
from app.migrate import current_revision
from app.models import Base

FORMAT: Final[str] = "herpkeeper-export"
FORMAT_VERSION: Final[int] = 1
MANIFEST: Final[str] = "manifest.json"
JSON_DIR: Final[str] = "json"
CSV_DIR: Final[str] = "csv"
# A collection of a few hundred animals with years of events is a few
# megabytes; anything past this is not an export of this add-on.
MAX_IMPORT_BYTES: Final[int] = 200 * 1024 * 1024

# What a keeper has made. While any of these holds a row, an import would
# overwrite somebody's collection, so it is refused. The catalogue, the seed
# and the housekeeping tables are not on the list: a fresh install has them
# filled already and the import replaces them with the keeper's own.
KEEPER_TABLES: Final[tuple[str, ...]] = (
    "animal",
    "event",
    "enclosure",
    "cabinet",
    "rack",
    "room",
    "box_model",
    "colony",
    "litter",
    "stock_movement",
    "pairing",
    "clutch",
    "document",
    "reminder",
    "sale",
    "expense",
    "maintenance_item",
    "circuit",
    "entity_binding",
    "placement",
)

REASON_ARCHIVE: Final[str] = "archive"
REASON_FORMAT: Final[str] = "format"
REASON_SCHEMA: Final[str] = "schema"
REASON_TABLE: Final[str] = "table"
REASON_NOT_EMPTY: Final[str] = "not_empty"
REASON_INTEGRITY: Final[str] = "integrity"
REASON_LARGE: Final[str] = "large"


class ExportError(Exception):
    """An export that cannot be brought back, with the reason and what it names."""

    def __init__(self, reason: str, names: list[str] | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.names = names or []


@dataclass
class ImportReport:
    """What bringing an export back wrote."""

    tables: int = 0
    rows: int = 0
    counts: dict[str, int] = field(default_factory=dict)


def tables() -> list[Table]:
    """Return every table of the model, each after the tables it points at."""
    return list(Base.metadata.sorted_tables)


def _raw(model: Table) -> Any:  # noqa: ANN401
    """Return a lightweight table whose columns carry no type.

    Reading and writing through it hands the database's own values straight
    through: no time zone is attached, no amount parsed, no list decoded. That
    is what makes the round trip exact.
    """
    return table(model.name, *(column(item.name) for item in model.columns))


def _binary_columns(model: Table) -> list[str]:
    """Return the columns that hold bytes, which travel as base64 text."""
    return [item.name for item in model.columns if isinstance(item.type, LargeBinary)]


def _rows(connection: Connection, model: Table) -> list[dict[str, Any]]:
    raw = _raw(model)
    keys = [item.name for item in model.primary_key.columns] or [model.columns[0].name]
    order = [raw.c[name] for name in keys]
    result = connection.execute(select(*raw.c).order_by(*order))
    names = [item.name for item in model.columns]
    rows = [dict(zip(names, row, strict=True)) for row in result]
    for name in _binary_columns(model):
        for row in rows:
            if row[name] is not None:
                row[name] = base64.b64encode(row[name]).decode("ascii")
    return rows


def _csv(names: list[str], rows: list[dict[str, Any]]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(names)
    for row in rows:
        writer.writerow(["" if row[name] is None else row[name] for name in names])
    # A byte order mark, so a spreadsheet opens the Czech names as UTF-8.
    return ("﻿" + buffer.getvalue()).encode("utf-8")


def export_name(moment: datetime) -> str:
    """Return the file name an export made at this moment is offered under."""
    return f"hissbook-export-{moment.strftime('%Y%m%d-%H%M')}.zip"


def write_export(session: Session, target: IO[bytes], moment: datetime) -> dict[str, int]:
    """Write every table into a ZIP and return how many rows each had."""
    connection = session.connection()
    counts: dict[str, int] = {}
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for model in tables():
            rows = _rows(connection, model)
            names = [item.name for item in model.columns]
            counts[model.name] = len(rows)
            archive.writestr(
                f"{JSON_DIR}/{model.name}.json",
                json.dumps(rows, ensure_ascii=False, indent=1),
            )
            archive.writestr(f"{CSV_DIR}/{model.name}.csv", _csv(names, rows))
        manifest = {
            "format": FORMAT,
            "format_version": FORMAT_VERSION,
            "app_version": __version__,
            # The edition of the catalogue the add-on shipped when the export was made.
            "catalogue_version": catalogue_version(),
            "schema_revision": current_revision(connection.engine),
            "created_at": moment.isoformat(),
            "tables": counts,
        }
        archive.writestr(MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=1))
    return counts


def occupied_tables(session: Session) -> list[str]:
    """Return the keeper's tables that already hold something."""
    connection = session.connection()
    known = {model.name: model for model in tables()}
    busy: list[str] = []
    for name in KEEPER_TABLES:
        model = known.get(name)
        if model is None:
            continue
        count = connection.execute(select(func.count()).select_from(_raw(model))).scalar_one()
        if count:
            busy.append(name)
    return busy


def _load(archive: zipfile.ZipFile, name: str) -> Any:  # noqa: ANN401
    try:
        with archive.open(name) as handle:
            return json.load(handle)
    except KeyError as error:
        raise ExportError(REASON_TABLE, [name]) from error
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ExportError(REASON_FORMAT, [name]) from error


def _manifest(archive: zipfile.ZipFile, revision: str | None) -> dict[str, Any]:
    manifest = _load(archive, MANIFEST)
    if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
        raise ExportError(REASON_FORMAT)
    if manifest.get("format_version") != FORMAT_VERSION:
        raise ExportError(REASON_FORMAT)
    if manifest.get("schema_revision") != revision:
        # An export from another schema would need that version's migrations
        # run over it first. Refusing says which version made it instead.
        raise ExportError(REASON_SCHEMA, [str(manifest.get("app_version") or "?")])
    return manifest


def _checked_rows(archive: zipfile.ZipFile, model: Table) -> list[dict[str, Any]]:
    rows = _load(archive, f"{JSON_DIR}/{model.name}.json")
    names = {item.name for item in model.columns}
    if not isinstance(rows, list):
        raise ExportError(REASON_FORMAT, [model.name])
    for row in rows:
        if not isinstance(row, dict) or set(row) != names:
            raise ExportError(REASON_FORMAT, [model.name])
        if any(isinstance(value, dict | list) for value in row.values()):
            # Lists and objects travel as the JSON text the column stores.
            raise ExportError(REASON_FORMAT, [model.name])
    for name in _binary_columns(model):
        for row in rows:
            if row[name] is None:
                continue
            try:
                row[name] = base64.b64decode(row[name], validate=True)
            except (TypeError, ValueError) as error:
                raise ExportError(REASON_FORMAT, [model.name]) from error
    return rows


def read_export(session: Session, source: IO[bytes]) -> ImportReport:
    """Replace every table with the rows of an export.

    Refused, with nothing changed, when the file is not an export of this
    schema or when the collection already holds anything of the keeper's own.
    The caller commits; foreign keys are checked before that, so an export
    whose links do not hold is refused rather than half applied.
    """
    connection = session.connection()
    try:
        archive = zipfile.ZipFile(source)
    except zipfile.BadZipFile as error:
        raise ExportError(REASON_ARCHIVE) from error
    with archive:
        _manifest(archive, current_revision(connection.engine))
        models = tables()
        loaded = {model.name: _checked_rows(archive, model) for model in models}

        busy = occupied_tables(session)
        if busy:
            raise ExportError(REASON_NOT_EMPTY, busy)

        # An animal may point at a parent entered after it, so the links are
        # checked when everything is in rather than row by row.
        connection.exec_driver_sql("PRAGMA defer_foreign_keys = ON")
        for model in reversed(models):
            connection.execute(_raw(model).delete())
        report = ImportReport()
        for model in models:
            rows = loaded[model.name]
            if rows:
                connection.execute(_raw(model).insert(), rows)
            report.counts[model.name] = len(rows)
            report.rows += len(rows)
            report.tables += 1

        violations = connection.exec_driver_sql("PRAGMA foreign_key_check")
        broken = sorted({str(row[0]) for row in violations})
        if broken:
            raise ExportError(REASON_INTEGRITY, broken)
    return report


__all__ = [
    "FORMAT",
    "FORMAT_VERSION",
    "KEEPER_TABLES",
    "MAX_IMPORT_BYTES",
    "REASON_ARCHIVE",
    "REASON_FORMAT",
    "REASON_INTEGRITY",
    "REASON_LARGE",
    "REASON_NOT_EMPTY",
    "REASON_SCHEMA",
    "REASON_TABLE",
    "ExportError",
    "ImportReport",
    "export_name",
    "occupied_tables",
    "read_export",
    "tables",
    "write_export",
]
