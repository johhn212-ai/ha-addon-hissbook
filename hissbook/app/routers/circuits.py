"""The electrical circuits of the housing: listed, changed, added, removed."""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import circuit_forms
from app.db import get_db_session
from app.enums import CircuitKind
from app.models import Cabinet, Circuit, Rack

router = APIRouter(prefix="/housing/circuits", tags=["housing"])

SessionDep = Annotated[Session, Depends(get_db_session)]

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _circuit(session: Session, circuit_id: int) -> Circuit:
    circuit = session.get(Circuit, circuit_id)
    if circuit is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return circuit


def _context(session: Session, **extra: Any) -> dict[str, Any]:  # noqa: ANN401
    return {
        "circuits": list(session.scalars(select(Circuit).order_by(Circuit.name))),
        "cabinets": list(session.scalars(select(Cabinet).order_by(Cabinet.name))),
        "racks": list(session.scalars(select(Rack).order_by(Rack.name))),
        "kinds": list(CircuitKind),
        "failure": None,
        "changed": False,
        **extra,
    }


def _back(request: Request) -> RedirectResponse:
    target = request.url_for("circuits_list").path
    return RedirectResponse(f"{target}?changed=1", status_code=HTTPStatus.SEE_OTHER)


def _refused(request: Request, session: Session, reason: str) -> Response:
    return _templates(request).TemplateResponse(
        request=request,
        name="housing/circuits.html",
        context=_context(session, failure=reason),
        status_code=HTTPStatus.BAD_REQUEST,
    )


@router.get("", response_class=HTMLResponse, name="circuits_list")
async def circuits_list(request: Request, session: SessionDep) -> Response:
    """Show every circuit with a form to change it, and one to add another."""
    return _templates(request).TemplateResponse(
        request=request,
        name="housing/circuits.html",
        context=_context(session, changed=bool(request.query_params.get("changed"))),
    )


@router.post("", name="circuit_add")
async def circuit_add(request: Request, session: SessionDep) -> Response:
    """Add a circuit."""
    data = await request.form()
    try:
        circuit = circuit_forms.save_circuit(
            session, None, circuit_forms.parse_circuit(session, data)
        )
    except circuit_forms.CircuitError as error:
        session.rollback()
        return _refused(request, session, error.reason)
    session.commit()
    _LOGGER.info("Added the circuit %s", circuit.name)
    return _back(request)


@router.post("/{circuit_id}", name="circuit_save")
async def circuit_save(request: Request, session: SessionDep, circuit_id: int) -> Response:
    """Save a changed circuit."""
    circuit = _circuit(session, circuit_id)
    data = await request.form()
    try:
        circuit_forms.save_circuit(session, circuit, circuit_forms.parse_circuit(session, data))
    except circuit_forms.CircuitError as error:
        session.rollback()
        return _refused(request, session, error.reason)
    session.commit()
    _LOGGER.info("Changed the circuit %s", circuit.name)
    return _back(request)


@router.post("/{circuit_id}/delete", name="circuit_delete")
async def circuit_delete(request: Request, session: SessionDep, circuit_id: int) -> Response:
    """Remove a circuit."""
    circuit = _circuit(session, circuit_id)
    name = circuit.name
    circuit_forms.remove_circuit(session, circuit)
    session.commit()
    _LOGGER.info("Removed the circuit %s", name)
    return _back(request)
