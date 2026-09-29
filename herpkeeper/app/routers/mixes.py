"""Substrate mixes: the card of each recipe, its calculator, and a species' layer.

The list of mixes lives on the substrates page of the catalogue; this router
carries a mix's own card with the calculator, the form that writes a mix
down or changes it, and the form for the layer of one species. It is
included before the catalogue router, whose `/{species_id}` would otherwise
be asked about `/catalogue/mixes/...` first.
"""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import mixes
from app.db import get_db_session
from app.digits import is_whole
from app.enums import RecordSource
from app.i18n import get_language
from app.models import Enclosure, Species, SubstrateMix

router = APIRouter(prefix="/catalogue", tags=["catalogue"])

SessionDep = Annotated[Session, Depends(get_db_session)]

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _mix_or_404(session: Session, mix_id: int) -> SubstrateMix:
    found = session.get(SubstrateMix, mix_id)
    if found is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return found


def _species_or_404(session: Session, species_id: int) -> Species:
    found = session.get(Species, species_id)
    if found is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return found


def _optional[Row: (Species, Enclosure)](
    session: Session, kind: type[Row], raw: str | None
) -> Row | None:
    """Return the row a query parameter names, or None for anything else."""
    if raw is None or not is_whole(raw):
        return None
    return session.get(kind, int(raw))


def _form_page(
    request: Request,
    form: mixes.MixForm,
    mix: SubstrateMix | None,
    status: HTTPStatus = HTTPStatus.OK,
) -> Response:
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/mix_form.html",
        context={"form": form, "mix": mix},
        status_code=status,
    )


def _to_mix(request: Request, mix: SubstrateMix, flag: str) -> RedirectResponse:
    target = request.url_for("catalogue_mix", mix_id=mix.id).path
    return RedirectResponse(f"{target}?{flag}=1", status_code=HTTPStatus.SEE_OTHER)


@router.get("/mixes/new", response_class=HTMLResponse, name="catalogue_mix_new")
async def new_mix(request: Request, session: SessionDep) -> Response:
    """Show the empty mix form."""
    return _form_page(request, mixes.empty_form(session), None)


@router.post("/mixes/new", name="catalogue_mix_create")
async def create_mix(request: Request, session: SessionDep) -> Response:
    """Write down a mix of the keeper's own."""
    form = mixes.parse_form(session, await request.form())
    mixes.code_taken(session, form, None)
    if not form.valid:
        return _form_page(request, form, None, HTTPStatus.BAD_REQUEST)
    mix = SubstrateMix(code=form.code, name_i18n=form.name_i18n, source=RecordSource.OWN)
    session.add(mix)
    session.flush()
    mixes.write(session, mix, form, get_language())
    mix.customised = False
    session.commit()
    _LOGGER.info("Wrote down the mix %s", mix.code)
    return _to_mix(request, mix, "created")


@router.get("/mixes/{mix_id}", response_class=HTMLResponse, name="catalogue_mix")
async def mix_card(request: Request, session: SessionDep, mix_id: int) -> Response:
    """Show one mix: its parts, how it is made, who is kept on it, and the calculator."""
    mix = _mix_or_404(session, mix_id)
    query = request.query_params
    species = _optional(session, Species, query.get("species"))
    place = _optional(session, Enclosure, query.get("place"))
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/mix.html",
        context={
            "card": mixes.card_of(session, mix),
            "calc": mixes.calculate(session, mix, query, species=species, place=place),
            "places": mixes.places(session),
            "created": query.get("created") == "1",
            "saved": query.get("saved") == "1",
        },
    )


@router.get("/mixes/{mix_id}/edit", response_class=HTMLResponse, name="catalogue_mix_edit")
async def edit_mix(request: Request, session: SessionDep, mix_id: int) -> Response:
    """Show the mix form filled in."""
    mix = _mix_or_404(session, mix_id)
    return _form_page(request, mixes.form_of(session, mix, get_language()), mix)


@router.post("/mixes/{mix_id}/edit", name="catalogue_mix_save")
async def save_mix(request: Request, session: SessionDep, mix_id: int) -> Response:
    """Save a change to a mix. A shipped one keeps its code, as a species does."""
    mix = _mix_or_404(session, mix_id)
    form = mixes.parse_form(session, await request.form())
    if mix.source is RecordSource.BUILTIN:
        form.code = mix.code
        form.errors.pop("code", None)
    mixes.code_taken(session, form, mix)
    if not form.valid:
        return _form_page(request, form, mix, HTTPStatus.BAD_REQUEST)
    mixes.write(session, mix, form, get_language())
    session.commit()
    _LOGGER.info("Saved the mix %s", mix.code)
    return _to_mix(request, mix, "saved")


@router.post("/mixes/{mix_id}/delete", name="catalogue_mix_delete")
async def delete_mix(request: Request, session: SessionDep, mix_id: int) -> Response:
    """Take away a mix no species' layer names."""
    mix = _mix_or_404(session, mix_id)
    if not mixes.delete(session, mix):
        session.rollback()
        raise HTTPException(status_code=HTTPStatus.CONFLICT)
    session.commit()
    _LOGGER.info("Removed the mix %s", mix_id)
    target = request.url_for("catalogue_substrates").path
    return RedirectResponse(f"{target}?removed_mix=1#mixes", status_code=HTTPStatus.SEE_OTHER)


def _bedding_page(
    request: Request,
    session: Session,
    species: Species,
    form: mixes.BeddingForm,
    status: HTTPStatus = HTTPStatus.OK,
) -> Response:
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/bedding_form.html",
        context={"species": species, "form": form, "mixes": mixes.every(session)},
        status_code=status,
    )


@router.get("/{species_id}/bedding", response_class=HTMLResponse, name="catalogue_bedding")
async def edit_bedding(request: Request, session: SessionDep, species_id: int) -> Response:
    """Show the layer of one species, to be changed."""
    species = _species_or_404(session, species_id)
    return _bedding_page(
        request, session, species, mixes.bedding_form_of(session, species, get_language())
    )


@router.post("/{species_id}/bedding", name="catalogue_bedding_save")
async def save_bedding(request: Request, session: SessionDep, species_id: int) -> Response:
    """Save the layer of one species; an empty form takes it away."""
    species = _species_or_404(session, species_id)
    form = mixes.parse_bedding_form(session, await request.form())
    if not form.valid:
        return _bedding_page(request, session, species, form, HTTPStatus.BAD_REQUEST)
    changed = mixes.save_bedding(session, species, form, get_language())
    session.commit()
    _LOGGER.info("Saved the layer of %s, changed: %s", species.code, changed)
    target = request.url_for("catalogue_species", species_id=species.id).path
    return RedirectResponse(f"{target}?saved=1#substrates", status_code=HTTPStatus.SEE_OTHER)
