"""Printing the labels, and finding an animal from the code on one."""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import codes
from app.db import get_db_session
from app.digits import is_whole
from app.enums import AnimalStatus
from app.models import Animal, Cabinet, Rack, Species
from app.species import sorted_by_name

router = APIRouter(tags=["codes"])

SessionDep = Annotated[Session, Depends(get_db_session)]

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

# An animal that has left the collection does not need a label printed for it.
NOT_LABELLED: Final[frozenset[AnimalStatus]] = frozenset({AnimalStatus.SOLD, AnimalStatus.DECEASED})


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _chosen(session: Session, request: Request) -> tuple[list[Animal], int | None, bool]:
    """Return the animals to print, the species asked for, and whether the gone are in."""
    raw = request.query_params.get("species_id")
    species_id = int(raw) if raw and is_whole(raw) else None
    everyone = request.query_params.get("all") == "1"

    statement = select(Animal).where(Animal.deleted_at.is_(None)).order_by(Animal.uid)
    if species_id is not None:
        statement = statement.where(Animal.species_id == species_id)
    animals = [
        animal
        for animal in session.scalars(statement)
        if everyone or animal.status not in NOT_LABELLED
    ]
    return animals, species_id, everyone


def _asked_for[Holder: (Cabinet, Rack)](
    session: Session, model: type[Holder], raw: str | None
) -> Holder | None:
    """Return the cabinet or rack a query names, None when it names none.

    A sheet asked for a cabinet that is not there must not quietly print every
    place in the collection instead, so an unknown one is a missing page.
    """
    if not raw:
        return None
    found = session.get(model, int(raw)) if is_whole(raw) else None
    if found is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return found


@router.get("/labels", response_class=HTMLResponse, name="labels_sheet")
async def sheet(request: Request, session: SessionDep) -> Response:
    """Show a sheet of labels, laid out to be printed and cut."""
    animals, species_id, everyone = _chosen(session, request)
    context = {
        "labels": codes.labels_for(session, animals),
        "species_list": sorted_by_name(list(session.scalars(select(Species)))),
        "species_id": species_id,
        "everyone": everyone,
    }
    return _templates(request).TemplateResponse(
        request=request, name="codes/sheet.html", context=context
    )


@router.get("/labels/places", response_class=HTMLResponse, name="place_labels_sheet")
async def place_sheet(request: Request, session: SessionDep) -> Response:
    """Show a sheet of labels for the places of a cabinet, of a rack, or all of them."""
    cabinet = _asked_for(session, Cabinet, request.query_params.get("cabinet_id"))
    rack = _asked_for(session, Rack, request.query_params.get("rack_id"))
    context = {
        "labels": codes.places_for(session, cabinet=cabinet, rack=rack),
        "cabinet": cabinet,
        "rack": rack,
    }
    return _templates(request).TemplateResponse(
        request=request, name="codes/places.html", context=context
    )


@router.get("/scan", name="scan_code")
async def scan(request: Request, session: SessionDep) -> Response:
    """Open the animal a scanned or typed code names."""
    raw = request.query_params.get("code")
    animal = codes.find(session, raw)
    if animal is not None:
        target = request.url_for("animals_detail", animal_id=animal.id).path
        return RedirectResponse(target, status_code=HTTPStatus.SEE_OTHER)
    # Not an animal: the label on a box or a terrarium carries the place's name.
    place = codes.find_place(session, raw)
    if place is not None:
        target = request.url_for("housing_enclosure", enclosure_id=place.id).path
        return RedirectResponse(target, status_code=HTTPStatus.SEE_OTHER)

    _LOGGER.info("A code was scanned that this collection does not know")
    known = codes.parse_code(raw) is not None
    context = {
        "typed": (raw or "").strip()[:80],
        "known_shape": known,
        "prefix": codes.PREFIX,
    }
    return _templates(request).TemplateResponse(
        request=request,
        name="codes/unknown.html",
        context=context,
        status_code=HTTPStatus.NOT_FOUND,
    )
