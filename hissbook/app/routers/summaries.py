"""Summaries: a species on one sheet, and the care of one animal to print.

The animal's summary also sits on its own page; this router carries the two
sheets on pages of their own, laid out to fit one printed page.
"""

from __future__ import annotations

from http import HTTPStatus
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import animals as service
from app import summaries
from app.db import get_db_session
from app.i18n import local_today
from app.models import Species

router = APIRouter(tags=["catalogue"])

SessionDep = Annotated[Session, Depends(get_db_session)]


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


@router.get(
    "/catalogue/{species_id}/summary", response_class=HTMLResponse, name="catalogue_summary"
)
async def species_summary(request: Request, session: SessionDep, species_id: int) -> Response:
    """Show a species on one sheet: warmth, food, supplements, floor, the listing."""
    species = session.get(Species, species_id)
    if species is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/summary.html",
        context={"summary": summaries.species_summary(session, species), "today": local_today()},
    )


@router.get("/animals/{animal_id}/care", response_class=HTMLResponse, name="animals_care")
async def animal_care(request: Request, session: SessionDep, animal_id: int) -> Response:
    """Show the care of one animal as a sheet to print and hang on its place."""
    animal = service.get_animal(session, animal_id)
    species = session.get(Species, animal.species_id) if animal is not None else None
    if animal is None or species is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return _templates(request).TemplateResponse(
        request=request,
        name="animals/care.html",
        context={
            "summary": summaries.animal_summary(session, animal, species),
            "today": local_today(),
        },
    )
