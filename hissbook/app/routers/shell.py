"""The pages the menus lead to that are not a record of their own.

More lists every part of the panel for a phone, whose bottom bar has room for
four; New entry gathers the forms that add something; Find takes whatever was
typed or scanned into the box at the top and opens what it names.
"""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Annotated, Any, Final
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import animals as service
from app import codes
from app.db import get_db_session
from app.models import Animal

router = APIRouter(tags=["shell"])

SessionDep = Annotated[Session, Depends(get_db_session)]

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

# As long as the box at the top takes; a scanner adds nothing past its code.
MAX_TYPED: Final[int] = 80


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _to(
    request: Request, name: str, query: dict[str, str] | None = None, **params: int
) -> Response:
    target = request.url_for(name, **params).path
    if query:
        target = f"{target}?{urlencode(query)}"
    return RedirectResponse(target, status_code=HTTPStatus.SEE_OTHER)


@router.get("/menu", response_class=HTMLResponse, name="menu")
async def menu(request: Request) -> Response:
    """List every part of the panel, for a screen too narrow for the side menu."""
    return _templates(request).TemplateResponse(request=request, name="shell/menu.html")


@router.get("/new", response_class=HTMLResponse, name="new_entry")
async def new_entry(request: Request) -> Response:
    """Offer every way of adding something, one tap from any page."""
    return _templates(request).TemplateResponse(request=request, name="shell/new.html")


@router.get("/find", name="find")
async def find(request: Request, session: SessionDep) -> Response:
    """Open what was typed or scanned: an animal, a place, or the animals that match.

    A code or an identifier opens its animal. A place's label carries the
    prefix, so a scanned place opens the place. A bare word is an animal's
    name before it is a place's — a terrarium is often named after who lives
    in it, and the animal is what a keeper types a name to find — and a place
    only when no animal is called that. Anything else searches the animals by
    identifier and name: one match opens it, more open the list narrowed to
    them, so a keeper who typed a name never lands on a page that says no.
    """
    typed = (request.query_params.get("q") or "").strip()[:MAX_TYPED]
    if not typed:
        return _templates(request).TemplateResponse(request=request, name="shell/find.html")

    animal = codes.find(session, typed)
    if animal is not None:
        return _to(request, "animals_detail", animal_id=animal.id)
    labelled = typed.upper().startswith(codes.PREFIX)
    place = codes.find_place(session, typed)
    if place is not None and labelled:
        return _to(request, "housing_enclosure", enclosure_id=place.id)

    # The whole name is compared here rather than in SQL: SQLite folds the case
    # of ASCII letters only, and Šárka typed as šárka is still Šárka.
    wanted = typed.casefold()
    named = [
        candidate
        for candidate in session.scalars(select(Animal).where(Animal.deleted_at.is_(None)))
        if (candidate.name or "").casefold() == wanted
    ]
    if len(named) == 1:
        return _to(request, "animals_detail", animal_id=named[0].id)
    if place is not None and not named:
        return _to(request, "housing_enclosure", enclosure_id=place.id)

    matches = service.list_animals(session, service.AnimalFilters(search=typed))
    if len(matches) == 1:
        return _to(request, "animals_detail", animal_id=matches[0].animal.id)
    _LOGGER.debug("A search from the top box matched %d animals", len(matches))
    return _to(request, "animals_list", query={"search": typed})
