"""Building housing from a written description instead of by hand.

Nobody wants to type four cabinets, three racks and forty boxes into a form.
A keeper who has a drawing, a supplier's data sheet or just a tidy list writes
it once as YAML and the add-on builds the records from it.

Applying the same document twice changes nothing: every record is matched on
the name a keeper gave it, so a document can be corrected and applied again.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import (
    AxisLabelling,
    CircuitKind,
    CompartmentKind,
    EntityRole,
    Season,
)
from app.housing import add_compartment
from app.models import (
    BoxModel,
    Cabinet,
    Circuit,
    ClimateTarget,
    Compartment,
    Enclosure,
    MaintenanceItem,
    Rack,
    RackColumn,
    Room,
)
from app.racks import create_rack, load_columns

SUPPORTED_VERSION: Final[int] = 1


class HousingDocumentError(ValueError):
    """The document cannot be applied and says why."""


@dataclass
class HousingReport:
    """What applying a document changed."""

    rooms: int = 0
    box_models: int = 0
    racks: int = 0
    cabinets: int = 0
    compartments: int = 0
    circuits: int = 0
    climate_targets: int = 0
    maintenance_items: int = 0
    skipped: list[str] = field(default_factory=list)

    def as_log(self) -> dict[str, Any]:
        """Return the counts in the shape the log lines use."""
        return {
            "rooms": self.rooms,
            "box_models": self.box_models,
            "racks": self.racks,
            "cabinets": self.cabinets,
            "compartments": self.compartments,
            "circuits": self.circuits,
            "climate_targets": self.climate_targets,
            "maintenance_items": self.maintenance_items,
            "skipped": len(self.skipped),
        }


def _require(mapping: dict[str, Any], key: str, where: str) -> Any:  # noqa: ANN401
    if key not in mapping:
        message = f"{where} is missing {key!r}"
        raise HousingDocumentError(message)
    return mapping[key]


def _enum[T](raw: Any, enum: type[T], where: str) -> T:  # noqa: ANN401
    try:
        return enum(str(raw))  # type: ignore[call-arg]
    except ValueError as error:
        allowed = ", ".join(str(member.value) for member in enum)  # type: ignore[attr-defined]
        message = f"{where} has an unknown value {raw!r}; allowed: {allowed}"
        raise HousingDocumentError(message) from error


def _tenths(raw: Any, where: str) -> int | None:  # noqa: ANN401
    """Turn a written degree or percent into whole tenths."""
    if raw is None:
        return None
    try:
        return round(float(raw) * 10)
    except (TypeError, ValueError) as error:
        message = f"{where} is not a number: {raw!r}"
        raise HousingDocumentError(message) from error


def _rooms(session: Session, document: dict[str, Any], report: HousingReport) -> dict[str, Room]:
    rooms: dict[str, Room] = {}
    for entry in document.get("rooms") or []:
        name = str(_require(entry, "name", "a room"))
        room = session.scalar(select(Room).where(Room.name == name))
        if room is None:
            room = Room(name=name, notes=entry.get("notes"))
            session.add(room)
            session.flush()
            report.rooms += 1
        rooms[name] = room
    return rooms


def _box_models(
    session: Session, document: dict[str, Any], report: HousingReport
) -> dict[str, BoxModel]:
    models: dict[str, BoxModel] = {}
    for entry in document.get("box_models") or []:
        code = str(_require(entry, "code", "a box model"))
        model = session.scalar(select(BoxModel).where(BoxModel.code == code))
        if model is None:
            model = BoxModel(
                code=code,
                vendor=entry.get("vendor"),
                name=str(entry.get("name") or code),
                width_mm=int(_require(entry, "width_mm", f"box model {code}")),
                depth_mm=int(_require(entry, "depth_mm", f"box model {code}")),
                height_mm=int(_require(entry, "height_mm", f"box model {code}")),
                notes=entry.get("notes"),
            )
            session.add(model)
            session.flush()
            report.box_models += 1
        models[code] = model
    for model in session.scalars(select(BoxModel)):
        models.setdefault(model.code, model)
    return models


def _racks(
    session: Session,
    document: dict[str, Any],
    rooms: dict[str, Room],
    models: dict[str, BoxModel],
    report: HousingReport,
) -> dict[str, Rack]:
    racks: dict[str, Rack] = {}
    for entry in document.get("racks") or []:
        name = str(_require(entry, "name", "a rack"))
        existing = session.scalar(select(Rack).where(Rack.name == name))
        if existing is not None:
            racks[name] = existing
            report.skipped.append(f"rack {name}")
            continue

        room_name = entry.get("room")
        rack = Rack(
            name=name,
            label=entry.get("label"),
            room_id=rooms[str(room_name)].id if room_name else None,
            shelf_count=int(_require(entry, "shelf_count", f"rack {name}")),
            shelf_pitch_mm=int(_require(entry, "shelf_pitch_mm", f"rack {name}")),
            shelf_thickness_mm=int(entry.get("shelf_thickness_mm", 18)),
            divider_mm=int(entry.get("divider_mm", 0)),
            shelf_labelling=_enum(
                entry.get("shelf_labelling", "number"), AxisLabelling, f"rack {name}"
            ),
            column_labelling=_enum(
                entry.get("column_labelling", "letter"), AxisLabelling, f"rack {name}"
            ),
            shelf_labels=entry.get("shelf_labels"),
            position_template=str(entry.get("position_template", "{rack}-{shelf}{column}")),
            location=entry.get("location"),
            notes=entry.get("notes"),
        )

        columns: list[RackColumn] = []
        for index, raw in enumerate(_require(entry, "columns", f"rack {name}"), start=1):
            repeat = int(raw.get("repeat", 1))
            for _ in range(repeat):
                code = raw.get("box_model")
                model = models.get(str(code)) if code else None
                columns.append(
                    RackColumn(
                        index=len(columns) + 1,
                        label=raw.get("label") if repeat == 1 else None,
                        width_mm=int(_require(raw, "width_mm", f"rack {name} column {index}")),
                        box_model_id=model.id if model else None,
                        box_model=str(code) if code else None,
                        box_width_mm=model.width_mm if model else raw.get("box_width_mm"),
                        box_depth_mm=model.depth_mm if model else raw.get("box_depth_mm"),
                        box_height_mm=model.height_mm if model else raw.get("box_height_mm"),
                    )
                )
        racks[name] = create_rack(session, rack, columns)
        report.racks += 1
    return racks


def _cabinets(
    session: Session,
    document: dict[str, Any],
    rooms: dict[str, Room],
    racks: dict[str, Rack],
    report: HousingReport,
) -> dict[str, Cabinet]:
    cabinets: dict[str, Cabinet] = {}
    for entry in document.get("cabinets") or []:
        name = str(_require(entry, "name", "a cabinet"))
        existing = session.scalar(select(Cabinet).where(Cabinet.name == name))
        if existing is not None:
            cabinets[name] = existing
            report.skipped.append(f"cabinet {name}")
            continue

        room_name = entry.get("room")
        cabinet = Cabinet(
            name=name,
            label=entry.get("label"),
            room_id=rooms[str(room_name)].id if room_name else None,
            width_mm=int(_require(entry, "width_mm", f"cabinet {name}")),
            height_mm=int(_require(entry, "height_mm", f"cabinet {name}")),
            depth_front_mm=entry.get("depth_front_mm"),
            depth_back_mm=entry.get("depth_back_mm"),
            panel_mm=int(entry.get("panel_mm", 18)),
            plinth_mm=int(entry.get("plinth_mm", 0)),
            location=entry.get("location"),
            notes=entry.get("notes"),
        )
        session.add(cabinet)
        session.flush()
        cabinets[name] = cabinet
        report.cabinets += 1

        for level in _require(entry, "levels", f"cabinet {name}"):
            number = int(_require(level, "level", f"cabinet {name} level"))
            y_mm = int(_require(level, "y_mm", f"cabinet {name} level {number}"))
            height_mm = int(_require(level, "height_mm", f"cabinet {name} level {number}"))
            cursor = 0
            for position, section in enumerate(
                _require(level, "sections", f"cabinet {name} level {number}"), start=1
            ):
                where = f"cabinet {name} level {number} section {position}"
                kind = _enum(_require(section, "kind", where), CompartmentKind, where)
                width_mm = int(_require(section, "width_mm", where))
                rack_name = section.get("rack")
                compartment = Compartment(
                    cabinet_id=cabinet.id,
                    level=number,
                    column=position,
                    kind=kind,
                    label=section.get("label"),
                    x_mm=int(section.get("x_mm", cursor)),
                    y_mm=y_mm,
                    width_mm=width_mm,
                    height_mm=int(section.get("height_mm", height_mm)),
                    rack_id=racks[str(rack_name)].id if rack_name else None,
                    notes=section.get("notes"),
                )
                add_compartment(session, cabinet, compartment)
                report.compartments += 1
                _set_floor(session, compartment, section)
                cursor = compartment.x_mm + width_mm + cabinet.panel_mm
    return cabinets


def _set_floor(session: Session, compartment: Compartment, section: dict[str, Any]) -> None:
    if compartment.enclosure_id is None:
        return
    enclosure = session.get(Enclosure, compartment.enclosure_id)
    if enclosure is None:
        return
    enclosure.floor_width_mm = section.get("floor_width_mm")
    enclosure.floor_depth_mm = section.get("floor_depth_mm")
    session.flush()


def _circuits(
    session: Session,
    document: dict[str, Any],
    rooms: dict[str, Room],
    cabinets: dict[str, Cabinet],
    racks: dict[str, Rack],
    report: HousingReport,
) -> None:
    for entry in document.get("circuits") or []:
        name = str(_require(entry, "name", "a circuit"))
        if session.scalar(select(Circuit).where(Circuit.name == name)) is not None:
            report.skipped.append(f"circuit {name}")
            continue
        room_name = entry.get("room")
        cabinet_name = entry.get("cabinet")
        rack_name = entry.get("rack")
        session.add(
            Circuit(
                name=name,
                label=entry.get("label"),
                kind=_enum(entry.get("kind", "heating"), CircuitKind, f"circuit {name}"),
                room_id=rooms[str(room_name)].id if room_name else None,
                cabinet_id=cabinets[str(cabinet_name)].id if cabinet_name else None,
                rack_id=racks[str(rack_name)].id if rack_name else None,
                rated_w=entry.get("rated_w"),
                breaker=entry.get("breaker"),
                bimetal_tenths_c=_tenths(entry.get("bimetal_c"), f"circuit {name} bimetal_c"),
                thermal_fuse_tenths_c=_tenths(
                    entry.get("thermal_fuse_c"), f"circuit {name} thermal_fuse_c"
                ),
                notes=entry.get("notes"),
            )
        )
        report.circuits += 1
    session.flush()


def _climate_targets(session: Session, document: dict[str, Any], report: HousingReport) -> None:
    for entry in document.get("climate_targets") or []:
        enclosure_name = entry.get("enclosure")
        where = f"climate target for {enclosure_name or 'a species'}"
        enclosure = (
            session.scalar(select(Enclosure).where(Enclosure.name == str(enclosure_name)))
            if enclosure_name
            else None
        )
        if enclosure_name and enclosure is None:
            report.skipped.append(f"climate target for unknown {enclosure_name}")
            continue
        role = _enum(_require(entry, "role", where), EntityRole, where)
        season = _enum(entry.get("season", "year_round"), Season, where)
        existing = session.scalar(
            select(ClimateTarget).where(
                ClimateTarget.enclosure_id == (enclosure.id if enclosure else None),
                ClimateTarget.role == role,
                ClimateTarget.season == season,
            )
        )
        if existing is not None:
            report.skipped.append(f"{where} {role.value}")
            continue
        session.add(
            ClimateTarget(
                enclosure_id=enclosure.id if enclosure else None,
                role=role,
                season=season,
                day_min_tenths=_tenths(entry.get("day_min"), where),
                day_max_tenths=_tenths(entry.get("day_max"), where),
                night_min_tenths=_tenths(entry.get("night_min"), where),
                night_max_tenths=_tenths(entry.get("night_max"), where),
                notes=entry.get("notes"),
            )
        )
        report.climate_targets += 1
    session.flush()


def _maintenance(session: Session, document: dict[str, Any], report: HousingReport) -> None:
    from app.enums import MaintenanceKind

    for entry in document.get("maintenance") or []:
        where = "a maintenance item"
        enclosure_name = entry.get("enclosure")
        enclosure = (
            session.scalar(select(Enclosure).where(Enclosure.name == str(enclosure_name)))
            if enclosure_name
            else None
        )
        if enclosure is None:
            report.skipped.append(f"maintenance item for unknown {enclosure_name}")
            continue
        kind = _enum(_require(entry, "kind", where), MaintenanceKind, where)
        label = entry.get("label")
        # The place, the kind and the label are what makes an item that one
        # item, so applying the document again does not add a second of it.
        existing = session.scalar(
            select(MaintenanceItem).where(
                MaintenanceItem.enclosure_id == enclosure.id,
                MaintenanceItem.kind == kind,
                MaintenanceItem.label == label,
            )
        )
        if existing is not None:
            report.skipped.append(f"maintenance item {kind.value} on {enclosure.name}")
            continue
        session.add(
            MaintenanceItem(
                kind=kind,
                label=label,
                enclosure_id=enclosure.id,
                installed_on=entry.get("installed_on"),
                interval_days=entry.get("interval_days"),
                notes=entry.get("notes"),
            )
        )
        report.maintenance_items += 1
    session.flush()


def apply_housing(session: Session, document: dict[str, Any]) -> HousingReport:
    """Build everything a housing document describes, and say what changed."""
    version = int(document.get("version", SUPPORTED_VERSION))
    if version != SUPPORTED_VERSION:
        message = (
            f"housing document version {version} is not supported, expected {SUPPORTED_VERSION}"
        )
        raise HousingDocumentError(message)

    report = HousingReport()
    rooms = _rooms(session, document, report)
    models = _box_models(session, document, report)
    racks = _racks(session, document, rooms, models, report)
    cabinets = _cabinets(session, document, rooms, racks, report)
    _circuits(session, document, rooms, cabinets, racks, report)
    _climate_targets(session, document, report)
    _maintenance(session, document, report)
    return report


def apply_housing_text(session: Session, text: str | bytes, source: str) -> HousingReport:
    """Apply a housing document that came as text rather than from a path.

    A keeper who can open the panel can hand the file to it directly, which is
    the only way that does not depend on knowing where the add-on can reach.
    Anything YAML itself refuses is turned into the same error the rest of the
    importer raises, so one screen can report every way a document can be
    wrong.
    """
    try:
        document = yaml.safe_load(text)
    except yaml.YAMLError as error:
        message = f"{source} is not readable as YAML: {error}"
        raise HousingDocumentError(message) from error
    if not isinstance(document, dict):
        message = f"{source} does not contain a housing document"
        raise HousingDocumentError(message)
    return apply_housing(session, document)


def apply_housing_file(session: Session, path: Path) -> HousingReport:
    """Read a housing document from disk and apply it."""
    with path.open("rb") as handle:
        return apply_housing_text(session, handle.read(), str(path))


def rack_columns_of(session: Session, rack: Rack) -> list[RackColumn]:
    """Return a rack's columns; kept here so a caller needs one import."""
    return load_columns(session, rack)
