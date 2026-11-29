"""Changing one place from its own card: its name, its floor, its targets,
its entities and the parts fitted to it."""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import places, substrates
from app.db import get_db_session
from app.enums import EnclosureKind, EntityRole, MaintenanceKind, Season
from app.models import ClimateTarget, Enclosure, EntityBinding, MaintenanceItem, Rack, Species
from app.species import sorted_by_name

router = APIRouter(prefix="/housing", tags=["housing"])

SessionDep = Annotated[Session, Depends(get_db_session)]

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _place(session: Session, enclosure_id: int) -> Enclosure:
    enclosure = session.get(Enclosure, enclosure_id)
    if enclosure is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return enclosure


def _card(request: Request, enclosure_id: int, **params: str | int) -> RedirectResponse:
    target = request.url_for("housing_enclosure", enclosure_id=enclosure_id).path
    query = "&".join(f"{key}={value}" for key, value in params.items() if value != "")
    return RedirectResponse(
        f"{target}?{query}" if query else target, status_code=HTTPStatus.SEE_OTHER
    )


def _context(session: Session, enclosure: Enclosure, **extra: Any) -> dict[str, Any]:  # noqa: ANN401
    return {
        "enclosure": enclosure,
        "rack": session.get(Rack, enclosure.rack_id) if enclosure.rack_id else None,
        "kinds": list(EnclosureKind),
        "species_list": sorted_by_name(list(session.scalars(select(Species)))),
        "roles": list(EntityRole),
        "seasons": list(Season),
        "part_kinds": list(MaintenanceKind),
        "targets": list(
            session.scalars(
                select(ClimateTarget)
                .where(ClimateTarget.enclosure_id == enclosure.id)
                .order_by(ClimateTarget.role, ClimateTarget.season)
            )
        ),
        "bindings": list(
            session.scalars(
                select(EntityBinding)
                .where(EntityBinding.enclosure_id == enclosure.id)
                .order_by(EntityBinding.role)
            )
        ),
        "parts": list(
            session.scalars(
                select(MaintenanceItem)
                .where(MaintenanceItem.enclosure_id == enclosure.id)
                .order_by(MaintenanceItem.id)
            )
        ),
        "substrate_choices": substrates.choices_for(session, enclosure.id),
        "substrate_by_id": substrates.by_id(session),
        "clashes": substrates.clashes(session, enclosure.id),
        **extra,
    }


@router.get("/enclosures/{enclosure_id}/edit", response_class=HTMLResponse, name="place_edit")
async def edit(request: Request, session: SessionDep, enclosure_id: int) -> Response:
    """Show everything about one place that can be changed here."""
    enclosure = _place(session, enclosure_id)
    return _templates(request).TemplateResponse(
        request=request,
        name="housing/edit.html",
        context=_context(session, enclosure, failure=None, saved=None),
    )


def _refused(request: Request, session: Session, enclosure: Enclosure, reason: str) -> Response:
    return _templates(request).TemplateResponse(
        request=request,
        name="housing/edit.html",
        context=_context(session, enclosure, failure=reason, saved=None),
        status_code=HTTPStatus.BAD_REQUEST,
    )


@router.post("/enclosures/{enclosure_id}/edit", name="place_save")
async def save(request: Request, session: SessionDep, enclosure_id: int) -> Response:
    """Save the name, the kind, the floor and the notes."""
    enclosure = _place(session, enclosure_id)
    data = await request.form()
    try:
        places.save_place(session, enclosure, places.parse_place(data))
    except places.PlaceError as error:
        session.rollback()
        return _refused(request, session, _place(session, enclosure_id), error.reason)
    session.commit()
    _LOGGER.info("Changed the place %s", enclosure.name)
    return _card(request, enclosure_id, changed=1)


@router.post("/enclosures/{enclosure_id}/targets", name="place_target_save")
async def save_target(request: Request, session: SessionDep, enclosure_id: int) -> Response:
    """Add or replace one target range."""
    enclosure = _place(session, enclosure_id)
    data = await request.form()
    try:
        places.save_target(session, enclosure, data)
    except places.PlaceError as error:
        session.rollback()
        return _refused(request, session, _place(session, enclosure_id), error.reason)
    session.commit()
    return _card(request, enclosure_id, changed=1)


@router.post("/targets/{target_id}/delete", name="place_target_delete")
async def delete_target(request: Request, session: SessionDep, target_id: int) -> Response:
    """Take a target range away, so the species default applies again."""
    target = session.get(ClimateTarget, target_id)
    if target is None or target.enclosure_id is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    enclosure_id = target.enclosure_id
    places.remove_target(session, target)
    session.commit()
    return _card(request, enclosure_id, changed=1)


@router.post("/enclosures/{enclosure_id}/entities", name="place_binding_save")
async def save_binding(request: Request, session: SessionDep, enclosure_id: int) -> Response:
    """Attach a Home Assistant entity to this place."""
    enclosure = _place(session, enclosure_id)
    data = await request.form()
    try:
        places.save_binding(session, enclosure, data)
    except places.PlaceError as error:
        session.rollback()
        return _refused(request, session, _place(session, enclosure_id), error.reason)
    session.commit()
    return _card(request, enclosure_id, changed=1)


@router.post("/entities/{binding_id}/delete", name="place_binding_delete")
async def delete_binding(request: Request, session: SessionDep, binding_id: int) -> Response:
    """Detach an entity from this place."""
    binding = session.get(EntityBinding, binding_id)
    if binding is None or binding.enclosure_id is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    enclosure_id = binding.enclosure_id
    places.remove_binding(session, binding)
    session.commit()
    return _card(request, enclosure_id, changed=1)


@router.post("/enclosures/{enclosure_id}/parts", name="place_part_save")
async def save_part(request: Request, session: SessionDep, enclosure_id: int) -> Response:
    """Add a part that wears out to this place."""
    enclosure = _place(session, enclosure_id)
    data = await request.form()
    try:
        places.save_part(session, enclosure, data)
    except places.PlaceError as error:
        session.rollback()
        return _refused(request, session, _place(session, enclosure_id), error.reason)
    session.commit()
    return _card(request, enclosure_id, changed=1)


@router.post("/parts/{item_id}/edit", name="place_part_update")
async def update_part(request: Request, session: SessionDep, item_id: int) -> Response:
    """Change a part fitted to this place."""
    item = session.get(MaintenanceItem, item_id)
    if item is None or item.enclosure_id is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    enclosure_id = item.enclosure_id
    data = await request.form()
    try:
        places.update_part(session, item, data)
    except places.PlaceError as error:
        session.rollback()
        return _refused(request, session, _place(session, enclosure_id), error.reason)
    session.commit()
    return _card(request, enclosure_id, changed=1)


@router.post("/parts/{item_id}/delete", name="place_part_delete")
async def delete_part(request: Request, session: SessionDep, item_id: int) -> Response:
    """Take a part off this place, along with everything recorded about it."""
    item = session.get(MaintenanceItem, item_id)
    if item is None or item.enclosure_id is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    enclosure_id = item.enclosure_id
    places.remove_part(session, item)
    session.commit()
    return _card(request, enclosure_id, changed=1)
