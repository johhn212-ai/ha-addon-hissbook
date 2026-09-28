"""The plant catalogue: what can be picked for an animal, and what must not grow in its pen.

It sits under the catalogue, and its router is mounted before the catalogue's:
`/catalogue/{species_id}` would otherwise take `/catalogue/plants` for a species
and refuse it for not being a number.
"""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import plants
from app.db import get_db_session
from app.enums import RecordSource
from app.i18n import get_language, gettext
from app.models import Plant, Species

router = APIRouter(prefix="/catalogue", tags=["plants"])

SessionDep = Annotated[Session, Depends(get_db_session)]

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _plant_or_404(session: Session, plant_id: int) -> Plant:
    found = session.get(Plant, plant_id)
    if found is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return found


def _species_or_404(session: Session, species_id: int) -> Species:
    found = session.get(Species, species_id)
    if found is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return found


def _taken(session: Session, form: plants.PlantForm, plant: Plant | None) -> None:
    found = session.scalar(select(Plant).where(Plant.code == form.code))
    if found is not None and (plant is None or found.id != plant.id):
        form.errors["code"] = gettext(plants.ERROR_PLANT_TAKEN)


def _form_page(
    request: Request,
    form: plants.PlantForm,
    plant: Plant | None,
    status: HTTPStatus = HTTPStatus.OK,
) -> Response:
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/plant_form.html",
        context={"form": form, "plant": plant},
        status_code=status,
    )


@router.get("/plants", response_class=HTMLResponse, name="catalogue_plants")
async def plant_list(request: Request, session: SessionDep) -> Response:
    """Show the plants that can be fed, by food group, and the poisonous ones."""
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/plants.html",
        context={
            "shelves": plants.shelves(session),
            "poisonous": plants.poisonous_entries(session),
        },
    )


@router.get("/plants/new", response_class=HTMLResponse, name="catalogue_plant_new")
async def new_plant(request: Request) -> Response:
    """Show the empty plant form."""
    return _form_page(request, plants.PlantForm(), None)


@router.post("/plants/new", name="catalogue_plant_create")
async def create_plant(request: Request, session: SessionDep) -> Response:
    """Write down a plant the add-on did not know."""
    form = plants.parse_plant_form(await request.form())
    _taken(session, form, None)
    if not form.valid or form.food_group is None:
        return _form_page(request, form, None, HTTPStatus.BAD_REQUEST)
    plant = Plant(code=form.code, name_i18n=form.name_i18n, food_group=form.food_group)
    plants.write_plant(plant, form, get_language())
    session.add(plant)
    session.commit()
    _LOGGER.info("Wrote down the plant %s", plant.code)
    target = request.url_for("catalogue_plant", plant_id=plant.id).path
    return RedirectResponse(f"{target}?created=1", status_code=HTTPStatus.SEE_OTHER)


@router.get("/plants/{plant_id}", response_class=HTMLResponse, name="catalogue_plant")
async def plant_card(request: Request, session: SessionDep, plant_id: int) -> Response:
    """Show one plant, and what every species that has a verdict makes of it."""
    plant = _plant_or_404(session, plant_id)
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/plant.html",
        context={
            "plant": plant,
            "rated": plants.rated_for(session, plant),
            "shipped": plant.source is RecordSource.BUILTIN,
        },
    )


@router.get("/plants/{plant_id}/edit", response_class=HTMLResponse, name="catalogue_plant_edit")
async def edit_plant(request: Request, session: SessionDep, plant_id: int) -> Response:
    """Show the plant form filled in."""
    plant = _plant_or_404(session, plant_id)
    return _form_page(request, plants.form_of_plant(plant, get_language()), plant)


@router.post("/plants/{plant_id}/edit", name="catalogue_plant_save")
async def save_plant(request: Request, session: SessionDep, plant_id: int) -> Response:
    """Save a change to a plant. A shipped one keeps its code, as a species does."""
    plant = _plant_or_404(session, plant_id)
    form = plants.parse_plant_form(await request.form())
    if plant.source is RecordSource.BUILTIN:
        form.code = plant.code
        form.errors.pop("code", None)
    _taken(session, form, plant)
    if not form.valid:
        return _form_page(request, form, plant, HTTPStatus.BAD_REQUEST)
    plants.write_plant(plant, form, get_language())
    session.commit()
    _LOGGER.info("Saved the plant %s", plant.code)
    target = request.url_for("catalogue_plant", plant_id=plant.id).path
    return RedirectResponse(f"{target}?saved=1", status_code=HTTPStatus.SEE_OTHER)


@router.post("/plants/{plant_id}/delete", name="catalogue_plant_delete")
async def delete_plant(request: Request, session: SessionDep, plant_id: int) -> Response:
    """Take a plant away, with every species' verdict on it."""
    plant = _plant_or_404(session, plant_id)
    plants.delete(session, plant)
    session.commit()
    _LOGGER.info("Removed the plant %s", plant_id)
    target = request.url_for("catalogue_plants").path
    return RedirectResponse(f"{target}?removed=1", status_code=HTTPStatus.SEE_OTHER)


@router.get("/{species_id}/plants", response_class=HTMLResponse, name="catalogue_plant_verdicts")
async def edit_verdicts(request: Request, session: SessionDep, species_id: int) -> Response:
    """Show what the species makes of each plant, to be changed."""
    species = _species_or_404(session, species_id)
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/plant_verdicts_form.html",
        context={
            "species": species,
            "form": plants.verdicts_form_of(session, species, get_language()),
        },
    )


@router.post("/{species_id}/plants", name="catalogue_plant_verdicts_save")
async def save_verdicts(request: Request, session: SessionDep, species_id: int) -> Response:
    """Save what the species makes of each plant.

    What the feed form suggests for the species' animals changes with it, at once.
    """
    species = _species_or_404(session, species_id)
    form = plants.parse_verdicts_form(await request.form(), plants.every(session))
    if not form.valid:
        return _templates(request).TemplateResponse(
            request=request,
            name="catalogue/plant_verdicts_form.html",
            context={"species": species, "form": form},
            status_code=HTTPStatus.BAD_REQUEST,
        )
    changed = plants.save_verdicts(session, species, form, get_language())
    session.commit()
    _LOGGER.info("Saved the plant verdicts of %s, %s lines changed", species.code, changed)
    target = request.url_for("catalogue_species", species_id=species.id).path
    return RedirectResponse(f"{target}?saved=1#plants", status_code=HTTPStatus.SEE_OTHER)
