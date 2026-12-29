"""Screens for the housing: cabinets drawn to scale, racks, and one box at a time."""

from __future__ import annotations

from http import HTTPStatus
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import (
    diet,
    feeding,
    group_feed,
    home_care,
    place_assign,
    placement,
    places,
    quick,
    substrates,
    tags,
    upkeep,
)
from app import events as event_log
from app.db import get_db_session
from app.digits import is_whole
from app.drawing import cabinet_drawing, rack_drawing
from app.entities import resolve_for_enclosure
from app.enums import EventType, MaintenanceAction
from app.housing import elevation
from app.i18n import local_today
from app.importing import HousingDocumentError, apply_housing_file, apply_housing_text
from app.models import (
    Animal,
    Cabinet,
    Circuit,
    ClimateTarget,
    Compartment,
    Enclosure,
    Placement,
    Rack,
    Room,
    Species,
)
from app.racks import load_columns, rack_view
from app.readings import readings_for
from app.settings import get_settings
from app.species import sorted_by_name
from app.units import area_cm2

router = APIRouter(prefix="/housing", tags=["housing"])

# A housing description is a page or two of YAML. Anything much larger is not
# one, and a panel on a home server should not be made to read it to find out.
MAX_UPLOAD_BYTES: int = 512 * 1024

SessionDep = Annotated[Session, Depends(get_db_session)]

CABINET_HREF = "/housing/cabinets/{id}"
RACK_HREF = "/housing/racks/{id}"
ENCLOSURE_HREF = "/housing/enclosures/{id}"


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _hrefs(request: Request) -> dict[str, str]:
    """Return the link patterns the drawing needs, built from the real routes."""
    return {
        "cabinet_href": request.url_for("housing_cabinet", cabinet_id=0).path.replace(
            "/0", "/{id}"
        ),
        "rack_href": request.url_for("housing_rack", rack_id=0).path.replace("/0", "/{id}"),
        "enclosure_href": request.url_for("housing_enclosure", enclosure_id=0).path.replace(
            "/0", "/{id}"
        ),
    }


def _document_path() -> Path:
    """Where a housing description is looked for on the storage share."""
    return Path(get_settings().housing_file)


def _nearby_documents(path: Path) -> list[str]:
    """Return the descriptions that are in that folder, whatever they are called.

    When the file is not where the setting points, the question is always the
    same: is the name wrong or the folder? Naming what is actually there
    answers both at once. Only the share is mounted into the add-on, so a path
    under the configuration folder finds nothing and says so by being empty.
    """
    folder = path.parent
    if not folder.is_dir():
        return []
    return sorted(item.name for item in folder.iterdir() if item.suffix in {".yaml", ".yml"})[:12]


def group_menu(session: Session, animals: list[Animal]) -> dict[str, Any]:
    """Return what the feed-everyone form offers: the first resident's menu.

    A place or a rack is nearly always one species. Where it is not, an animal
    whose species does not eat what was chosen is left out by the feed itself.
    """
    if not animals:
        return {"group_menu": None, "group_offered": [], "group_count": 0}
    species = session.get(Species, animals[0].species_id)
    menu = diet.menu_for(session, species) if species is not None else None
    return {
        "group_menu": menu,
        "group_offered": feeding.offered(session, menu) if menu is not None else [],
        "group_count": len(animals),
    }


def group_banner(request: Request) -> dict[str, int | None]:
    """Return how many a feed-everyone just fed and left out, from the redirect."""
    fed = request.query_params.get("group_fed")
    skipped = request.query_params.get("group_skipped")
    return {
        "group_fed": int(fed) if is_whole(fed) else None,
        "group_skipped": int(skipped) if is_whole(skipped) else 0,
    }


async def _feed_everyone(
    request: Request, session: SessionDep, animals: list[Animal], target: str
) -> Response:
    form = await request.form()
    payload: dict[str, Any] = {}
    for name in event_log.PAYLOADS[EventType.FEED].model_fields:
        if name in event_log.LISTS:
            values = [value for value in form.getlist(name) if value]
            if values:
                payload[name] = values
        elif form.get(name) not in (None, ""):
            payload[name] = form.get(name)
    outcome = str(form.get("outcome") or "taken")
    payload["accepted"] = "false" if outcome == "refused" else "true"
    if outcome == "pending":
        payload["pending"] = "true"
    result = group_feed.feed_all(
        session,
        animals,
        payload,
        source=str(form.get("feeder") or "") or None,
        note=str(form.get("note") or "") or None,
        user=request.scope.get("state", {}).get("user") or None,
    )
    session.commit()
    tag_id = tags.parse(str(form.get("tag") or ""))
    if tag_id is not None:
        target = request.url_for("tag_actions", tag_id=tag_id).path
    query = f"group_fed={len(result.fed)}&group_skipped={len(result.skipped)}"
    return RedirectResponse(f"{target}?{query}#feed-all", status_code=HTTPStatus.SEE_OTHER)


@router.post("/enclosures/{enclosure_id}/feed", name="housing_enclosure_feed")
async def feed_enclosure(request: Request, session: SessionDep, enclosure_id: int) -> Response:
    """Feed everyone living in one place, one feed each."""
    enclosure = session.get(Enclosure, enclosure_id)
    if enclosure is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    target = request.url_for("housing_enclosure", enclosure_id=enclosure_id).path
    return await _feed_everyone(
        request, session, placement.occupants(session, enclosure.id), target
    )


def _rack_marks(session: Session, rack_id: int) -> dict[str, Any]:
    """Return what the boxes of a rack say they are for, and the species to pick from."""
    boxes = list(session.scalars(select(Enclosure).where(Enclosure.rack_id == rack_id)))
    return {
        "rack_intended": {box.intended_for for box in boxes},
        "rack_species": {box.intended_species_id for box in boxes},
        "species_list": sorted_by_name(list(session.scalars(select(Species)))),
    }


@router.post("/racks/{rack_id}/intended", name="housing_rack_intended")
async def rack_intended(request: Request, session: SessionDep, rack_id: int) -> Response:
    """Say for every box of a rack whether it is meant for adults or the young."""
    if session.get(Rack, rack_id) is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    form = await request.form()
    places.mark_rack(session, rack_id, form.get("intended_for"), form.get("intended_species_id"))
    session.commit()
    target = request.url_for("housing_rack", rack_id=rack_id).path
    return RedirectResponse(f"{target}?changed=1", status_code=HTTPStatus.SEE_OTHER)


@router.post("/racks/{rack_id}/assign", name="housing_rack_assign")
async def rack_assign(request: Request, session: SessionDep, rack_id: int) -> Response:
    """Put animals into the empty boxes of a rack, one pick per box."""
    if session.get(Rack, rack_id) is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    form = await request.form()
    result = place_assign.assign_rack(
        session,
        rack_id,
        form,
        reason=place_assign.reason_of(form.get("reason")),
        confirmed=form.get("confirm") == "1",
    )
    session.commit()
    query = urlencode(
        {
            "placed": str(len(result.placed)),
            "small": ", ".join(f"{animal.uid} → {box.name}" for animal, box in result.too_small),
            "blocked": ", ".join(f"{animal.uid} → {box.name}" for animal, box in result.blocked),
            "twice": ", ".join(animal.uid for animal in result.twice),
        }
    )
    target = request.url_for("housing_rack", rack_id=rack_id).path
    return RedirectResponse(f"{target}?{query}#assign", status_code=HTTPStatus.SEE_OTHER)


@router.post("/enclosures/{enclosure_id}/assign", name="housing_enclosure_assign")
async def enclosure_assign(request: Request, session: SessionDep, enclosure_id: int) -> Response:
    """Put an animal into this place, with the size check in front of it."""
    place = session.get(Enclosure, enclosure_id)
    if place is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    form = await request.form()
    raw = form.get("animal_id")
    animal = session.get(Animal, int(str(raw))) if is_whole(raw) else None
    target = request.url_for("housing_enclosure", enclosure_id=place.id).path
    if animal is None or animal.deleted_at is not None or animal.status in place_assign.GONE:
        return RedirectResponse(f"{target}?assign=gone#assign", status_code=HTTPStatus.SEE_OTHER)
    reason = place_assign.reason_of(form.get("reason"))
    note = str(form.get("note") or "").strip()[:200] or None
    outcome = place_assign.assign(
        session,
        animal,
        place,
        reason=reason,
        confirmed=form.get("confirm") == "1",
        note=note,
    )
    session.commit()
    query = urlencode(
        {"assign": outcome, "animal_id": str(animal.id), "reason": reason.value, "note": note or ""}
    )
    return RedirectResponse(f"{target}?{query}#assign", status_code=HTTPStatus.SEE_OTHER)


@router.post("/racks/{rack_id}/feed", name="housing_rack_feed")
async def feed_rack(request: Request, session: SessionDep, rack_id: int) -> Response:
    """Feed everyone in every box of a rack, one feed each."""
    rack = session.get(Rack, rack_id)
    if rack is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    target = request.url_for("housing_rack", rack_id=rack_id).path
    return await _feed_everyone(
        request, session, group_feed.residents_of_rack(session, rack), target
    )


@router.get("", response_class=HTMLResponse, name="housing_list")
async def list_housing(request: Request, session: SessionDep) -> Response:
    """Show every cabinet drawn to scale, plus the racks and boxes outside one."""
    hrefs = _hrefs(request)
    document = _document_path()
    cabinets = []
    for cabinet in session.scalars(select(Cabinet).order_by(Cabinet.name)):
        view = elevation(session, cabinet)
        cabinets.append(
            {
                "cabinet": cabinet,
                "view": view,
                # No boxes on the overview: at this size their codes would be
                # a few pixels tall. The rack is named instead, and the boxes
                # are drawn on the cabinet's own page.
                "drawing": cabinet_drawing(view, **hrefs, with_boxes=False),
                "room": session.get(Room, cabinet.room_id) if cabinet.room_id else None,
            }
        )

    placed_racks = set(session.scalars(select(Compartment.rack_id)))
    loose_racks = []
    for rack in session.scalars(select(Rack).order_by(Rack.name)):
        if rack.id in placed_racks:
            continue
        view = rack_view(session, rack)
        loose_racks.append(
            {
                "rack": rack,
                "view": view,
                "drawing": rack_drawing(view, enclosure_href=hrefs["enclosure_href"]),
            }
        )

    placed_enclosures = set(session.scalars(select(Compartment.enclosure_id)))
    loose = list(
        session.scalars(
            select(Enclosure).where(Enclosure.rack_id.is_(None)).order_by(Enclosure.name)
        )
    )
    context = {
        "cabinets": cabinets,
        "loose_racks": loose_racks,
        # One scale for the whole screen: the widest thing on it fills its card
        # and everything else is drawn against that, so the sizes read true.
        "widest": max(
            [entry["cabinet"].width_mm for entry in cabinets]
            + [entry["view"].width_mm for entry in loose_racks]
            + [1]
        ),
        "loose_enclosures": [item for item in loose if item.id not in placed_enclosures],
        "places": sum(entry["view"].places for entry in cabinets)
        + sum(entry["view"].total for entry in loose_racks),
        "occupied": sum(entry["view"].occupied for entry in cabinets)
        + sum(entry["view"].occupied for entry in loose_racks),
        "document_path": document,
        "document_folder": document.parent,
        "nearby": _nearby_documents(document),
        "imported": request.query_params.get("imported"),
        "import_error": request.query_params.get("error"),
    }
    return _templates(request).TemplateResponse(
        request=request, name="housing/list.html", context=context
    )


@router.get("/cabinets/{cabinet_id}", response_class=HTMLResponse, name="housing_cabinet")
async def housing_cabinet(request: Request, session: SessionDep, cabinet_id: int) -> Response:
    """Show one cabinet: its elevation and what every compartment holds."""
    cabinet = session.get(Cabinet, cabinet_id)
    if cabinet is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    view = elevation(session, cabinet)
    context = {
        "cabinet": cabinet,
        "changed": bool(request.query_params.get("changed")),
        "room": session.get(Room, cabinet.room_id) if cabinet.room_id else None,
        "view": view,
        "drawing": cabinet_drawing(view, **_hrefs(request)),
        "circuits": list(session.scalars(select(Circuit).where(Circuit.cabinet_id == cabinet.id))),
    }
    return _templates(request).TemplateResponse(
        request=request, name="housing/cabinet.html", context=context
    )


@router.get("/racks/{rack_id}", response_class=HTMLResponse, name="housing_rack")
async def housing_rack(request: Request, session: SessionDep, rack_id: int) -> Response:
    """Show one rack: its grid, what sits in each box and what feeds it."""
    rack = session.get(Rack, rack_id)
    if rack is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    view = rack_view(session, rack)
    compartment = session.scalar(select(Compartment).where(Compartment.rack_id == rack.id))
    cabinet = session.get(Cabinet, compartment.cabinet_id) if compartment is not None else None
    shelves = list(reversed(view.shelves))
    context = {
        "rack": rack,
        "changed": bool(request.query_params.get("changed")),
        "view": view,
        "shelves": shelves,
        "columns": load_columns(session, rack),
        "drawing": rack_drawing(view, enclosure_href=_hrefs(request)["enclosure_href"]),
        "cabinet": cabinet,
        "compartment": compartment,
        "circuits": list(session.scalars(select(Circuit).where(Circuit.rack_id == rack.id))),
        **group_menu(session, group_feed.residents_of_rack(session, rack)),
        **_rack_marks(session, rack.id),
        **_rack_assign_context(request, session, rack),
        **group_banner(request),
    }
    return _templates(request).TemplateResponse(
        request=request, name="housing/rack.html", context=context
    )


def _assign_context(request: Request, session: Session, place: Enclosure) -> dict[str, Any]:
    """Return what the form putting an animal into a place needs, and what it last did."""
    raw = request.query_params.get("animal_id")
    last = session.get(Animal, int(raw)) if raw and is_whole(raw) else None
    return {
        "assign_candidates": place_assign.candidates(session, place),
        "assign_reasons": list(place_assign.REASONS),
        "assign_outcome": request.query_params.get("assign"),
        "assign_animal": last,
        "assign_reason": request.query_params.get("reason") or "move",
        "assign_note": request.query_params.get("note") or "",
        "assign_fit": placement.judge(session, last, place) if last is not None else None,
    }


def _rack_assign_context(request: Request, session: Session, rack: Rack) -> dict[str, Any]:
    """Return the empty boxes of a rack, the animals to put in them, and what was last done."""
    boxes = list(
        session.scalars(
            select(Enclosure)
            .where(Enclosure.rack_id == rack.id)
            .order_by(Enclosure.shelf.desc(), Enclosure.column, Enclosure.name)
        )
    )
    taken = set(
        session.scalars(
            select(Animal.enclosure_id).where(
                Animal.deleted_at.is_(None), Animal.enclosure_id.in_([box.id for box in boxes])
            )
        )
    )
    empty = [box for box in boxes if box.id not in taken]
    params = request.query_params
    return {
        "empty_boxes": empty,
        "rack_candidates": place_assign.candidates(session, empty[0]) if empty else [],
        "assign_reasons": list(place_assign.REASONS),
        "rack_placed": params.get("placed"),
        "rack_small": params.get("small"),
        "rack_blocked": params.get("blocked"),
        "rack_twice": params.get("twice"),
    }


@router.get("/enclosures/{enclosure_id}", response_class=HTMLResponse, name="housing_enclosure")
async def housing_enclosure(request: Request, session: SessionDep, enclosure_id: int) -> Response:
    """Show one box or terrarium: who lives there, its readings and its upkeep."""
    enclosure = session.get(Enclosure, enclosure_id)
    if enclosure is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)

    # A terrarium often holds more than one animal: a pair of dragons, two
    # tortoises, a clutch of juveniles. Everyone living there is listed.
    animals = placement.occupants(session, enclosure.id)
    animal = animals[0] if animals else None
    rack = session.get(Rack, enclosure.rack_id) if enclosure.rack_id else None
    compartment = session.scalar(
        select(Compartment).where(Compartment.enclosure_id == enclosure.id)
    )
    if compartment is None and rack is not None:
        compartment = session.scalar(select(Compartment).where(Compartment.rack_id == rack.id))
    cabinet = session.get(Cabinet, compartment.cabinet_id) if compartment is not None else None

    entities = resolve_for_enclosure(session, enclosure)
    targets = list(
        session.scalars(
            select(ClimateTarget)
            .where(ClimateTarget.enclosure_id == enclosure.id)
            .order_by(ClimateTarget.role)
        )
    )
    if not targets and animal is not None:
        targets = list(
            session.scalars(
                select(ClimateTarget)
                .where(ClimateTarget.species_id == animal.species_id)
                .order_by(ClimateTarget.role)
            )
        )

    floor_width = enclosure.floor_width_mm
    floor_depth = enclosure.floor_depth_mm
    if floor_width is None and enclosure.rack_id is not None and enclosure.column is not None:
        # A box in a rack takes its floor from the column it sits in.
        column = next(
            (
                item
                for item in load_columns(session, rack)
                if rack is not None and item.index == enclosure.column
            ),
            None,
        )
        if column is not None:
            floor_width = column.box_width_mm
            floor_depth = column.box_depth_mm

    species_by_id = {
        species.id: species
        for species in (session.get(Species, sid) for sid in {a.species_id for a in animals})
        if species is not None
    }
    residents = [
        {
            "animal": resident,
            "species": species_by_id.get(resident.species_id),
            "fit": placement.judge(session, resident, enclosure),
        }
        for resident in animals
    ]

    context = {
        "enclosure": enclosure,
        "intended_species": (
            session.get(Species, enclosure.intended_species_id)
            if enclosure.intended_species_id is not None
            else None
        ),
        "floor_area_cm2": area_cm2(floor_width, floor_depth),
        "animal": animal,
        "residents": residents,
        **group_menu(session, animals),
        **group_banner(request),
        "fit": residents[0]["fit"] if residents else None,
        "species": species_by_id.get(animal.species_id) if animal is not None else None,
        "rack": rack,
        "cabinet": cabinet,
        "compartment": compartment,
        "entities": entities,
        "readings": readings_for(session, enclosure, entities),
        "targets": targets,
        "changed": bool(request.query_params.get("changed")),
        "home": home_care.of(session, enclosure.id),
        **quick.outcome(request, session, (), enclosure.id),
        "maintenance": upkeep.for_enclosure(session, enclosure.id),
        "substrate_by_id": substrates.by_id(session),
        "clashes": substrates.clashes(session, enclosure.id),
        "maintenance_actions": list(MaintenanceAction),
        "today": local_today(),
        **_assign_context(request, session, enclosure),
        "history": list(
            session.scalars(
                select(Placement)
                .where(Placement.enclosure_id == enclosure.id)
                .order_by(Placement.moved_at.desc())
                .limit(10)
            )
        ),
    }
    return _templates(request).TemplateResponse(
        request=request, name="housing/enclosure.html", context=context
    )


@router.post("/upload", name="housing_upload")
async def housing_upload(request: Request, session: SessionDep) -> Response:
    """Build the housing from a file handed straight to the panel.

    This is the way that asks nothing of the keeper beyond having the file: no
    share, no path, no add-on option. Reading it from the share stays for a
    description kept under version control or written by something else.
    """
    target = request.url_for("housing_list").path
    form = await request.form()
    upload = form.get("document")
    if not hasattr(upload, "read"):
        return RedirectResponse(f"{target}?error=empty", status_code=HTTPStatus.SEE_OTHER)

    raw = await upload.read()  # type: ignore[union-attr]
    if not raw:
        return RedirectResponse(f"{target}?error=empty", status_code=HTTPStatus.SEE_OTHER)
    if len(raw) > MAX_UPLOAD_BYTES:
        return RedirectResponse(f"{target}?error=large", status_code=HTTPStatus.SEE_OTHER)

    name = getattr(upload, "filename", None) or "upload"
    try:
        report = apply_housing_text(session, raw.decode("utf-8"), name)
    except UnicodeDecodeError:
        session.rollback()
        return RedirectResponse(f"{target}?error=encoding", status_code=HTTPStatus.SEE_OTHER)
    except HousingDocumentError:
        session.rollback()
        return RedirectResponse(f"{target}?error=document", status_code=HTTPStatus.SEE_OTHER)

    session.commit()
    built = report.cabinets + report.racks + report.compartments
    return RedirectResponse(f"{target}?imported={built}", status_code=HTTPStatus.SEE_OTHER)


@router.post("/import", name="housing_import")
async def housing_import(request: Request, session: SessionDep) -> Response:
    """Build the housing from the description left on the storage share."""
    path = _document_path()
    target = request.url_for("housing_list").path
    if not path.is_file():
        return RedirectResponse(f"{target}?error=missing", status_code=HTTPStatus.SEE_OTHER)
    try:
        report = apply_housing_file(session, path)
    except HousingDocumentError:
        session.rollback()
        return RedirectResponse(f"{target}?error=document", status_code=HTTPStatus.SEE_OTHER)
    session.commit()
    built = report.cabinets + report.racks + report.compartments
    return RedirectResponse(f"{target}?imported={built}", status_code=HTTPStatus.SEE_OTHER)
