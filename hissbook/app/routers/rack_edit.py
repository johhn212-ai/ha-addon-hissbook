"""Changing a rack from its own screen: its shape, its shelves, its columns."""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import rack_forms, racks
from app.db import get_db_session
from app.models import Animal, BoxModel, Compartment, Enclosure, Rack

router = APIRouter(prefix="/housing/racks/{rack_id}", tags=["housing"])

SessionDep = Annotated[Session, Depends(get_db_session)]

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _rack(session: Session, rack_id: int) -> Rack:
    rack = session.get(Rack, rack_id)
    if rack is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return rack


def _occupants(session: Session, rack: Rack) -> dict[int, int]:
    """Return how many animals live in each column of a rack."""
    boxes = {
        enclosure.id: enclosure
        for enclosure in session.scalars(select(Enclosure).where(Enclosure.rack_id == rack.id))
    }
    counted: dict[int, int] = {}
    for animal in session.scalars(
        select(Animal).where(Animal.deleted_at.is_(None), Animal.enclosure_id.in_(boxes))
    ):
        box = boxes[animal.enclosure_id]  # type: ignore[index]
        if box.column is not None:
            counted[box.column] = counted.get(box.column, 0) + 1
    return counted


def _context(session: Session, rack: Rack, **extra: Any) -> dict[str, Any]:  # noqa: ANN401
    columns = racks.load_columns(session, rack)
    compartment = session.scalar(select(Compartment).where(Compartment.rack_id == rack.id))
    return {
        "rack": rack,
        "columns": columns,
        "occupants": _occupants(session, rack),
        "box_models": list(session.scalars(select(BoxModel).order_by(BoxModel.code))),
        "width_mm": racks.required_width_mm(rack, columns),
        "height_mm": racks.required_height_mm(rack),
        "box_height_mm": racks.box_height_mm(rack),
        "compartment": compartment,
        "max_shelves": racks.MAX_SHELVES,
        "max_columns": racks.MAX_COLUMNS,
        **extra,
    }


def _refused(
    request: Request, session: Session, rack: Rack, error: rack_forms.RackFormError
) -> Response:
    return _templates(request).TemplateResponse(
        request=request,
        name="housing/rack_edit.html",
        context=_context(session, rack, failure=error.reason, names=error.names),
        status_code=HTTPStatus.BAD_REQUEST,
    )


def _back(request: Request, rack_id: int) -> RedirectResponse:
    target = request.url_for("housing_rack", rack_id=rack_id).path
    return RedirectResponse(f"{target}?changed=1", status_code=HTTPStatus.SEE_OTHER)


@router.get("/edit", response_class=HTMLResponse, name="rack_edit")
async def edit(request: Request, session: SessionDep, rack_id: int) -> Response:
    """Show everything about one rack that can be changed."""
    rack = _rack(session, rack_id)
    return _templates(request).TemplateResponse(
        request=request,
        name="housing/rack_edit.html",
        context=_context(session, rack, failure=None, names=[]),
    )


@router.post("/edit", name="rack_save")
async def save(request: Request, session: SessionDep, rack_id: int) -> Response:
    """Save the rack's shape, and rebuild the grid if the shelves changed."""
    rack = _rack(session, rack_id)
    data = await request.form()
    try:
        rack_forms.save_rack(session, rack, rack_forms.parse_rack(data))
    except rack_forms.RackFormError as error:
        session.rollback()
        return _refused(request, session, _rack(session, rack_id), error)
    session.commit()
    _LOGGER.info("Changed the rack %s", rack.name)
    return _back(request, rack_id)


@router.post("/columns", name="rack_column_add")
async def add_column(request: Request, session: SessionDep, rack_id: int) -> Response:
    """Add a column and the boxes that come with it."""
    rack = _rack(session, rack_id)
    data = await request.form()
    try:
        rack_forms.add_column(session, rack, rack_forms.parse_column(session, data))
    except rack_forms.RackFormError as error:
        session.rollback()
        return _refused(request, session, _rack(session, rack_id), error)
    session.commit()
    return _back(request, rack_id)


@router.post("/columns/{index}/delete", name="rack_column_delete")
async def delete_column(
    request: Request, session: SessionDep, rack_id: int, index: int
) -> Response:
    """Remove a column, refusing to take an occupied box with it."""
    rack = _rack(session, rack_id)
    try:
        rack_forms.remove_column(session, rack, index)
    except rack_forms.RackFormError as error:
        session.rollback()
        return _refused(request, session, _rack(session, rack_id), error)
    session.commit()
    return _back(request, rack_id)
