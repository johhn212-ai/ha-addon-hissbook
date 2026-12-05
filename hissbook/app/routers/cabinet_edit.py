"""Changing a cabinet from its own screen: its measurements and its compartments."""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import cabinet_forms
from app.db import get_db_session
from app.enums import CompartmentKind
from app.housing import interior_of
from app.models import Cabinet, Compartment, Rack

router = APIRouter(prefix="/housing/cabinets/{cabinet_id}", tags=["housing"])

SessionDep = Annotated[Session, Depends(get_db_session)]

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _cabinet(session: Session, cabinet_id: int) -> Cabinet:
    cabinet = session.get(Cabinet, cabinet_id)
    if cabinet is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return cabinet


def _context(session: Session, cabinet: Cabinet, **extra: Any) -> dict[str, Any]:  # noqa: ANN401
    placed = {
        compartment.rack_id
        for compartment in session.scalars(select(Compartment))
        if compartment.rack_id is not None
    }
    return {
        "cabinet": cabinet,
        "interior": interior_of(cabinet),
        "compartments": list(
            session.scalars(
                select(Compartment)
                .where(Compartment.cabinet_id == cabinet.id)
                .order_by(Compartment.level, Compartment.column)
            )
        ),
        "kinds": list(CompartmentKind),
        "free_racks": [
            rack
            for rack in session.scalars(select(Rack).order_by(Rack.name))
            if rack.id not in placed
        ],
        **extra,
    }


def _refused(
    request: Request, session: Session, cabinet: Cabinet, error: cabinet_forms.CabinetFormError
) -> Response:
    return _templates(request).TemplateResponse(
        request=request,
        name="housing/cabinet_edit.html",
        context=_context(session, cabinet, failure=error.reason, names=error.names),
        status_code=HTTPStatus.BAD_REQUEST,
    )


def _back(request: Request, cabinet_id: int) -> RedirectResponse:
    target = request.url_for("housing_cabinet", cabinet_id=cabinet_id).path
    return RedirectResponse(f"{target}?changed=1", status_code=HTTPStatus.SEE_OTHER)


@router.get("/edit", response_class=HTMLResponse, name="cabinet_edit")
async def edit(request: Request, session: SessionDep, cabinet_id: int) -> Response:
    """Show everything about one cabinet that can be changed."""
    cabinet = _cabinet(session, cabinet_id)
    return _templates(request).TemplateResponse(
        request=request,
        name="housing/cabinet_edit.html",
        context=_context(session, cabinet, failure=None, names=[]),
    )


@router.post("/edit", name="cabinet_save")
async def save(request: Request, session: SessionDep, cabinet_id: int) -> Response:
    """Save the cabinet's measurements."""
    cabinet = _cabinet(session, cabinet_id)
    data = await request.form()
    try:
        cabinet_forms.save_cabinet(session, cabinet, cabinet_forms.parse_cabinet(data))
    except cabinet_forms.CabinetFormError as error:
        session.rollback()
        return _refused(request, session, _cabinet(session, cabinet_id), error)
    session.commit()
    _LOGGER.info("Changed the cabinet %s", cabinet.name)
    return _back(request, cabinet_id)


@router.post("/compartments", name="cabinet_compartment_add")
async def add_compartment(request: Request, session: SessionDep, cabinet_id: int) -> Response:
    """Cut a compartment into the cabinet."""
    cabinet = _cabinet(session, cabinet_id)
    data = await request.form()
    try:
        compartment = cabinet_forms.parse_compartment(session, cabinet, data)
        cabinet_forms.add(session, cabinet, compartment)
    except cabinet_forms.CabinetFormError as error:
        session.rollback()
        return _refused(request, session, _cabinet(session, cabinet_id), error)
    session.commit()
    return _back(request, cabinet_id)


@router.post("/compartments/{compartment_id}/delete", name="cabinet_compartment_delete")
async def delete_compartment(
    request: Request, session: SessionDep, cabinet_id: int, compartment_id: int
) -> Response:
    """Take a compartment out, keeping any rack that stood in it."""
    cabinet = _cabinet(session, cabinet_id)
    compartment = session.get(Compartment, compartment_id)
    if compartment is None or compartment.cabinet_id != cabinet.id:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    try:
        cabinet_forms.remove(session, compartment)
    except cabinet_forms.CabinetFormError as error:
        session.rollback()
        return _refused(request, session, _cabinet(session, cabinet_id), error)
    session.commit()
    return _back(request, cabinet_id)
