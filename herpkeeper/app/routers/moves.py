"""Moving an animal from the screen, with the size check in front of it."""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import placement
from app.db import get_db_session
from app.digits import is_whole
from app.enums import PlacementReason
from app.models import Animal, Cabinet, Compartment, Enclosure, Rack, Species

router = APIRouter(prefix="/animals/{animal_id}/place", tags=["placement"])

SessionDep = Annotated[Session, Depends(get_db_session)]

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

MAX_NOTE: Final[int] = 200


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _animal(session: Session, animal_id: int) -> Animal:
    animal = session.scalar(
        select(Animal).where(Animal.id == animal_id, Animal.deleted_at.is_(None))
    )
    if animal is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return animal


def _where(session: Session, place: Enclosure) -> str:
    """Return a short line saying where in the housing a place is."""
    if place.rack_id is not None:
        rack = session.get(Rack, place.rack_id)
        if rack is not None:
            return rack.label or rack.name
    compartment = session.scalar(select(Compartment).where(Compartment.enclosure_id == place.id))
    if compartment is not None:
        cabinet = session.get(Cabinet, compartment.cabinet_id)
        if cabinet is not None:
            return cabinet.label or cabinet.name
    return ""


def _context(session: Session, animal: Animal, **extra: Any) -> dict[str, Any]:  # noqa: ANN401
    places = list(session.scalars(select(Enclosure).order_by(Enclosure.name)))
    verdicts = placement.judge_all(session, animal, places)
    taken = {
        other.enclosure_id
        for other in session.scalars(
            select(Animal).where(
                Animal.deleted_at.is_(None),
                Animal.enclosure_id.is_not(None),
                Animal.id != animal.id,
            )
        )
    }
    return {
        "animal": animal,
        "species": session.get(Species, animal.species_id),
        "current": session.get(Enclosure, animal.enclosure_id) if animal.enclosure_id else None,
        "places": places,
        "verdicts": verdicts,
        "occupied": taken,
        "where": {place.id: _where(session, place) for place in places},
        "reasons": list(PlacementReason),
        "history": placement.history(session, animal.id),
        **extra,
    }


@router.get("", response_class=HTMLResponse, name="placement_form")
async def form(request: Request, session: SessionDep, animal_id: int) -> Response:
    """Show where the animal is, where it could go, and what it has outgrown."""
    animal = _animal(session, animal_id)
    return _templates(request).TemplateResponse(
        request=request,
        name="animals/place.html",
        context=_context(session, animal, failure=None, warned=None),
    )


def _selected(session: Session, raw: Any) -> Enclosure | None:  # noqa: ANN401
    if not isinstance(raw, str) or not is_whole(raw):
        return None
    return session.get(Enclosure, int(raw))


@router.post("", name="placement_move")
async def record(request: Request, session: SessionDep, animal_id: int) -> Response:
    """Move the animal, unless a strict rule or an unconfirmed warning stops it."""
    animal = _animal(session, animal_id)
    data = await request.form()
    raw = data.get("enclosure_id")
    target = _selected(session, raw)
    if target is None and raw not in (None, "", "none"):
        return _templates(request).TemplateResponse(
            request=request,
            name="animals/place.html",
            context=_context(session, animal, failure=placement.REASON_GONE, warned=None),
            status_code=HTTPStatus.BAD_REQUEST,
        )

    if (target.id if target else None) == animal.enclosure_id:
        return _templates(request).TemplateResponse(
            request=request,
            name="animals/place.html",
            context=_context(session, animal, failure=placement.REASON_SAME_PLACE, warned=None),
            status_code=HTTPStatus.BAD_REQUEST,
        )

    reason = PlacementReason.MOVE
    chosen = data.get("reason")
    if isinstance(chosen, str):
        try:
            reason = PlacementReason(chosen)
        except ValueError:
            reason = PlacementReason.MOVE

    if target is not None:
        verdict = placement.judge(session, animal, target)
        confirmed = data.get("confirm") == "1"
        if verdict.blocks:
            # The keeper asked for this rule to be enforced, so it is.
            return _templates(request).TemplateResponse(
                request=request,
                name="animals/place.html",
                context=_context(session, animal, failure=placement.REASON_TOO_SMALL, warned=None),
                status_code=HTTPStatus.BAD_REQUEST,
            )
        if verdict.too_small and not confirmed:
            # Said once, plainly, and then it is the keeper's call.
            return _templates(request).TemplateResponse(
                request=request,
                name="animals/place.html",
                context=_context(session, animal, failure=None, warned=target.id),
                status_code=HTTPStatus.OK,
            )

    note = data.get("note")
    placement.move(
        session,
        animal,
        target,
        reason=reason,
        note=note[:MAX_NOTE] if isinstance(note, str) else None,
    )
    session.commit()
    _LOGGER.info("Moved %s to %s", animal.uid, target.name if target else "nowhere")
    detail = request.url_for("animals_detail", animal_id=animal.id).path
    return RedirectResponse(f"{detail}?moved=1", status_code=HTTPStatus.SEE_OTHER)
