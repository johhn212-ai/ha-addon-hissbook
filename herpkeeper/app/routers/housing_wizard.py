"""The guide for new housing: pick what to build, see it drawn, create it."""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import housing_wizard as wizard
from app.db import get_db_session
from app.enums import CompartmentKind
from app.models import Room
from app.racks import MAX_COLUMNS, MAX_SHELVES
from app.units import area_cm2

router = APIRouter(prefix="/housing/new", tags=["housing"])

SessionDep = Annotated[Session, Depends(get_db_session)]

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

ACTION_CREATE: Final[str] = "create"

# A cabinet as most keepers start one: a rack of tubs at the bottom and a
# terrarium above it, in 18 mm board. The keeper changes the figures; the
# point of the defaults is that the first preview already shows something.
CABINET_DEFAULTS: Final[dict[str, str]] = {
    "width_mm": "1200",
    "height_mm": "2000",
    "depth_front_mm": "600",
    "inner_depth_mm": "",
    "panel_mm": "18",
    "plinth_mm": "60",
    "pattern": wizard.Pattern.SHELF_COLUMN.value,
}
CABINET_LEVELS: Final[list[dict[str, str]]] = [
    {"kind": "rack", "height_mm": "900", "label": "", "shelves": "5", "columns": "3"},
    {"kind": "terrarium", "height_mm": "600", "label": "", "shelves": "", "columns": ""},
]
RACK_DEFAULTS: Final[dict[str, str]] = {
    "shelf_count": "6",
    "column_count": "2",
    "width_mm": "420",
    "shelf_pitch_mm": "150",
    "shelf_thickness_mm": "18",
    "divider_mm": "18",
    "pattern": wizard.Pattern.SHELF_COLUMN.value,
}
PLACE_DEFAULTS: Final[dict[str, str]] = {
    "kind": "terrarium",
    "floor_width_mm": "1000",
    "floor_depth_mm": "500",
}

# Values the form sends and the page puts back when it is shown again.
FIELDS: Final[tuple[str, ...]] = (
    "name",
    "label",
    "width_mm",
    "height_mm",
    "depth_front_mm",
    "inner_depth_mm",
    "panel_mm",
    "plinth_mm",
    "location",
    "notes",
    "pattern",
    "room_id",
    "new_room",
    "shelf_count",
    "column_count",
    "shelf_pitch_mm",
    "shelf_thickness_mm",
    "divider_mm",
    "box_model_id",
    "box_width_mm",
    "box_depth_mm",
    "box_height_mm",
    "kind",
    "floor_width_mm",
    "floor_depth_mm",
)


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _kind(raw: str) -> wizard.WizardKind:
    try:
        return wizard.WizardKind(raw)
    except ValueError as error:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND) from error


def _levels_of(form: Any) -> list[dict[str, str]]:  # noqa: ANN401
    """Return the level rows as sent, so a refused form keeps what was typed."""
    columns = {
        "kind": wizard.values_of(form, "level_kind"),
        "height_mm": wizard.values_of(form, "level_height_mm"),
        "label": wizard.values_of(form, "level_label"),
        "shelves": wizard.values_of(form, "level_shelves"),
        "columns": wizard.values_of(form, "level_columns"),
    }
    count = len(columns["height_mm"])
    rows: list[dict[str, str]] = []
    for index in range(count):
        row = {key: values[index] if index < len(values) else "" for key, values in columns.items()}
        if row["height_mm"].strip():
            rows.append(row)
    return rows


def _outcome(
    session: Session,
    kind: wizard.WizardKind,
    form: Any,  # noqa: ANN401
) -> wizard.CabinetOutcome | wizard.RackOutcome | wizard.PlaceOutcome:
    if kind is wizard.WizardKind.CABINET:
        return wizard.build_cabinet(session, form)
    if kind is wizard.WizardKind.RACK:
        return wizard.build_rack(session, form)
    return wizard.build_place(session, form)


def _shown(
    outcome: wizard.CabinetOutcome | wizard.RackOutcome | wizard.PlaceOutcome,
) -> dict[str, Any]:
    """Return what the page shows of a built plan, as plain values.

    Read before the rollback: the records the plan was built from are thrown
    away with it, and nothing on the page may reach back into them.
    """
    return {
        "summary": _summary(outcome),
        "drawing": outcome.drawing,
        "problems": list(outcome.problems),
        "error": None,
    }


def _preview(
    session: Session,
    kind: wizard.WizardKind,
    form: Any,  # noqa: ANN401
) -> dict[str, Any]:
    """Build the plan, describe it and throw it away again.

    The rollback is the whole trick: the preview is the real thing, built with
    the same functions as the real thing, and then not kept.
    """
    try:
        outcome = _outcome(session, kind, form)
    except wizard.WizardError as error:
        session.rollback()
        return {"summary": None, "drawing": None, "problems": [], "error": error}
    shown = _shown(outcome)
    session.rollback()
    return shown


def _summary(
    outcome: wizard.CabinetOutcome | wizard.RackOutcome | wizard.PlaceOutcome,
) -> dict[str, Any]:
    """Copy what the preview shows out of the records into plain values."""
    if isinstance(outcome, wizard.CabinetOutcome):
        cabinet = outcome.cabinet
        return {
            "name": cabinet.name,
            "label": cabinet.label,
            "room": outcome.room.name if outcome.room else None,
            "width_mm": cabinet.width_mm,
            "height_mm": cabinet.height_mm,
            "depth_mm": cabinet.depth_front_mm,
            "inside_width_mm": outcome.interior.width_mm,
            "inside_height_mm": outcome.interior.height_mm,
            "reserve_mm": outcome.reserve_mm,
            "places": outcome.places,
            "boxes": outcome.boxes,
            "levels": [
                {
                    "number": level.number,
                    "kind": level.compartment.kind,
                    "label": level.compartment.label,
                    "height_mm": level.compartment.height_mm,
                    "shelves": level.rack.shelf_count if level.rack else None,
                    "columns": (level.boxes // level.rack.shelf_count) if level.rack else None,
                    "boxes": level.boxes,
                    "first_code": level.first_code,
                    "last_code": level.last_code,
                    "box_width_mm": level.box_width_mm,
                    "box_height_mm": level.box_height_mm,
                    "floor_width_mm": level.floor_width_mm,
                    "floor_depth_mm": level.floor_depth_mm,
                }
                for level in reversed(outcome.levels)
            ],
        }
    if isinstance(outcome, wizard.RackOutcome):
        rack = outcome.rack
        return {
            "name": rack.name,
            "label": rack.label,
            "room": outcome.room.name if outcome.room else None,
            "shelves": rack.shelf_count,
            "columns": len(outcome.columns),
            "boxes": outcome.boxes,
            "first_code": outcome.first_code,
            "last_code": outcome.last_code,
            "width_mm": outcome.width_mm,
            "height_mm": outcome.height_mm,
            "box_height_mm": outcome.box_height_mm,
            "column_width_mm": outcome.columns[0].width_mm,
        }
    place = outcome.place
    return {
        "name": place.name,
        "kind": place.kind,
        "room": outcome.room.name if outcome.room else None,
        "floor_width_mm": place.floor_width_mm,
        "floor_depth_mm": place.floor_depth_mm,
        "floor_area_cm2": area_cm2(place.floor_width_mm, place.floor_depth_mm),
    }


def _context(
    session: Session,
    kind: wizard.WizardKind,
    values: dict[str, str],
    levels: list[dict[str, str]],
    preview: dict[str, Any],
) -> dict[str, Any]:
    return {
        "kind": kind,
        "values": values,
        "levels": levels,
        "level_kinds": list(CompartmentKind),
        "place_kinds": list(wizard.PLACE_KINDS),
        "patterns": list(wizard.Pattern),
        "rooms": list(session.scalars(select(Room).order_by(Room.name))),
        "box_models": wizard.box_models(session),
        "max_shelves": MAX_SHELVES,
        "max_columns": MAX_COLUMNS,
        "max_levels": wizard.MAX_LEVELS,
        **preview,
    }


def _defaults(
    session: Session, kind: wizard.WizardKind
) -> tuple[dict[str, str], list[dict[str, str]]]:
    name = wizard.suggest_name(session, kind)
    if kind is wizard.WizardKind.CABINET:
        return {"name": name, **CABINET_DEFAULTS}, [dict(row) for row in CABINET_LEVELS]
    if kind is wizard.WizardKind.RACK:
        return {"name": name, **RACK_DEFAULTS}, []
    return {"name": name, **PLACE_DEFAULTS}, []


def _form_values(form: Any) -> dict[str, str]:  # noqa: ANN401
    return {key: str(form.get(key) or "") for key in FIELDS}


def _flatten(values: dict[str, str], levels: list[dict[str, str]]) -> dict[str, Any]:
    """Turn the defaults into what a submitted form would look like."""
    form: dict[str, Any] = dict(values)
    form["level_kind"] = [row["kind"] for row in levels]
    form["level_height_mm"] = [row["height_mm"] for row in levels]
    form["level_label"] = [row["label"] for row in levels]
    form["level_shelves"] = [row["shelves"] for row in levels]
    form["level_columns"] = [row["columns"] for row in levels]
    return form


def _target(
    request: Request, outcome: wizard.CabinetOutcome | wizard.RackOutcome | wizard.PlaceOutcome
) -> str:
    if isinstance(outcome, wizard.CabinetOutcome):
        path = request.url_for("housing_cabinet", cabinet_id=outcome.cabinet.id).path
    elif isinstance(outcome, wizard.RackOutcome):
        path = request.url_for("housing_rack", rack_id=outcome.rack.id).path
    else:
        path = request.url_for("housing_enclosure", enclosure_id=outcome.place.id).path
    return f"{path}?changed=1"


@router.get("", response_class=HTMLResponse, name="housing_new")
async def choose(request: Request) -> Response:
    """Ask what is being built."""
    return _templates(request).TemplateResponse(
        request=request, name="housing/new.html", context={"kinds": list(wizard.WizardKind)}
    )


@router.get("/{kind}", response_class=HTMLResponse, name="housing_new_kind")
async def start(request: Request, session: SessionDep, kind: str) -> Response:
    """Show the guide for one kind, filled with figures that already draw."""
    chosen = _kind(kind)
    values, levels = _defaults(session, chosen)
    preview = _preview(session, chosen, _flatten(values, levels))
    return _templates(request).TemplateResponse(
        request=request,
        name="housing/wizard.html",
        context=_context(session, chosen, values, levels, preview),
    )


@router.post("/{kind}/preview", response_class=HTMLResponse, name="housing_new_preview")
async def preview(request: Request, session: SessionDep, kind: str) -> Response:
    """Return only the drawing and the summary, for the page to swap in."""
    chosen = _kind(kind)
    form = await request.form()
    context = _context(
        session, chosen, _form_values(form), _levels_of(form), _preview(session, chosen, form)
    )
    return _templates(request).TemplateResponse(
        request=request, name="housing/wizard_preview.html", context=context
    )


@router.post("/{kind}", name="housing_new_save")
async def save(request: Request, session: SessionDep, kind: str) -> Response:
    """Create what the plan describes, or show the plan again with its preview."""
    chosen = _kind(kind)
    form = await request.form()
    values = _form_values(form)
    levels = _levels_of(form)

    if form.get("action") != ACTION_CREATE:
        context = _context(session, chosen, values, levels, _preview(session, chosen, form))
        return _templates(request).TemplateResponse(
            request=request, name="housing/wizard.html", context=context
        )

    try:
        outcome = _outcome(session, chosen, form)
    except wizard.WizardError as error:
        session.rollback()
        failed = {"summary": None, "drawing": None, "problems": [], "error": error}
        context = _context(session, chosen, values, levels, failed)
        return _templates(request).TemplateResponse(
            request=request,
            name="housing/wizard.html",
            context=context,
            status_code=HTTPStatus.BAD_REQUEST,
        )

    if outcome.problems:
        # A plan that does not fit is shown, not written: the preview names
        # what is wrong and nothing half right is left in the housing.
        shown = _shown(outcome)
        session.rollback()
        context = _context(session, chosen, values, levels, shown)
        return _templates(request).TemplateResponse(
            request=request,
            name="housing/wizard.html",
            context=context,
            status_code=HTTPStatus.BAD_REQUEST,
        )

    target = _target(request, outcome)
    session.commit()
    _LOGGER.info("The guide built the %s %s", chosen.value, values.get("name"))
    return RedirectResponse(target, status_code=HTTPStatus.SEE_OTHER)
