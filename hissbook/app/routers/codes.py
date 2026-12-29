"""Printing the labels, and finding an animal from the code on one."""

from __future__ import annotations

import asyncio
import logging
from http import HTTPStatus
from typing import Annotated, Any, Final
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException

from app import codes, diet, health, home_care, media, placement, quick, scanning, tags, upkeep
from app.db import get_db_session
from app.digits import is_whole
from app.enums import AnimalStatus, MaintenanceAction
from app.i18n import local_today
from app.models import Animal, Cabinet, Enclosure, Rack, Species
from app.routers.housing import group_banner, group_menu
from app.routers.media import read_capped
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
    as_tag = request.query_params.get("as") == "tag"
    context = {
        "labels": codes.labels_for(session, animals, as_tag=as_tag),
        "as_tag": as_tag,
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
    as_tag = request.query_params.get("as") == "tag"
    context = {
        "labels": codes.places_for(session, cabinet=cabinet, rack=rack, as_tag=as_tag),
        "as_tag": as_tag,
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
    # A Home Assistant tag, typed or read by a scanner as its whole address.
    if tags.parse(raw) is not None:
        return RedirectResponse(
            request.url_for("tag_actions", tag_id=tags.parse(raw)).path,
            status_code=HTTPStatus.SEE_OTHER,
        )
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


@router.post("/scan/photo", name="scan_photo")
async def scan_photo(request: Request) -> Response:
    """Read the code in a photograph of a label and open what it names.

    For a phone without the Home Assistant app's scanner. The photograph is
    read and forgotten; what it said goes the same way as a scanned code.
    """
    form = await request.form()
    field = form.get("photo")
    raw = await read_capped(field, media.MAX_BYTES) if isinstance(field, UploadFile) else b""
    try:
        text = await asyncio.to_thread(scanning.read_code, raw)
    except media.MediaError as error:
        _LOGGER.info("A photograph of a label could not be read: %s", error)
        text = None
    if text is None:
        return _templates(request).TemplateResponse(
            request=request,
            name="codes/unknown.html",
            context={"no_code": True, "typed": "", "known_shape": False, "prefix": codes.PREFIX},
            status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
        )
    target = request.url_for("scan_code").path
    return RedirectResponse(
        f"{target}?{urlencode({'code': text})}", status_code=HTTPStatus.SEE_OTHER
    )


@router.get("/tag/{tag_id}", response_class=HTMLResponse, name="tag_actions")
async def tag_actions(request: Request, session: SessionDep, tag_id: str) -> Response:
    """Show the quick actions for the animal or place a scanned tag points at."""
    found = tags.resolve(session, tag_id)
    if found is None:
        return _templates(request).TemplateResponse(
            request=request,
            name="codes/unknown.html",
            context={"typed": tag_id[:80], "known_shape": True, "prefix": codes.PREFIX},
            status_code=HTTPStatus.NOT_FOUND,
        )
    if found.colony is not None:
        # A cage of feeders: its card opens on what is due, with Done beside each.
        target = request.url_for("feeders_colony", colony_id=found.colony.id).path
        return RedirectResponse(f"{target}?tag=1#care", status_code=HTTPStatus.SEE_OTHER)
    place = found.place
    resident = found.animal
    residents: list[Animal] = []
    if resident is not None:
        if resident.enclosure_id:
            place = session.get(Enclosure, resident.enclosure_id)
    elif place is not None:
        residents = placement.occupants(session, place.id)
        # Somebody living alone is who the food on this label is for.
        if len(residents) == 1:
            resident = residents[0]
    today = local_today()
    answer = quick.outcome(
        request,
        session,
        {resident.id} if resident is not None else {one.id for one in residents},
        place.id if place is not None else None,
    )
    context: dict[str, Any] = {
        "found": found,
        "tag_id": tags.parse(tag_id),
        "today": today,
        "feed_today": today,
        "animal": resident,
        "species": None,
        "place": place,
        "home": home_care.of(session, place.id) if place is not None else None,
        "residents": residents,
        "doses": [],
        "cleaning": [],
        "maintenance_actions": list(MaintenanceAction),
        **answer,
    }
    named = [event for event in (answer["logged"],) if event is not None]
    if resident is not None:
        species = session.get(Species, resident.species_id)
        log = quick.context(session, resident, species, place)
        named = quick.named_feeds(session, log, answer["logged"])
        context |= {
            **log,
            "species": species,
            "doses": [
                dose for dose in health.doses_due(session, today) if dose.animal.id == resident.id
            ],
        }
    if found.place is not None:
        context["cleaning"] = [
            entry for entry in upkeep.for_enclosure(session, found.place.id) if not entry.retired
        ]
        context["resident_tags"] = {one.id: tags.tag_id_for(one) for one in residents}
        if len(residents) > 1:
            context |= group_menu(session, residents) | group_banner(request)
    context["feeders_named"] = diet.feeders_named(session, named)
    return _templates(request).TemplateResponse(
        request=request, name="codes/tap.html", context=context
    )
