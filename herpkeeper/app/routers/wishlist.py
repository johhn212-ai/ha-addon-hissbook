"""Plans: the list, one plan's form, making an animal of it, and a file of plans."""

from __future__ import annotations

import json
from http import HTTPStatus
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException

from app import wishlist as service
from app.breeding import season_of
from app.db import get_db_session
from app.digits import is_whole
from app.enums import Sex, WishKind, WishStatus, Zygosity
from app.i18n import local_today
from app.models import Animal, Gene, Pairing, Species, WishlistItem
from app.morphs import complex_names
from app.species import sorted_by_name

router = APIRouter(prefix="/wishlist", tags=["wishlist"])

SessionDep = Annotated[Session, Depends(get_db_session)]

MAX_FILE_BYTES: int = 512 * 1024


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _next_season(today_season: str) -> str:
    start = int(today_season[:4]) + 1
    return f"{start}/{(start + 1) % 100:02d}"


def _form_context(
    session: Session, form: service.WishForm, item: WishlistItem | None
) -> dict[str, Any]:
    species = sorted_by_name(list(session.scalars(select(Species))))
    species_id = form.species_id
    genes = (
        list(
            session.scalars(
                select(Gene).where(Gene.species_id == species_id).order_by(Gene.name, Gene.id)
            )
        )
        if species_id
        else []
    )
    animals = list(
        session.scalars(select(Animal).where(Animal.deleted_at.is_(None)).order_by(Animal.uid))
    )
    pairings = list(session.scalars(select(Pairing).order_by(Pairing.season.desc(), Pairing.id)))
    by_id = {animal.id: animal for animal in animals}
    return {
        "form": form,
        "item": item,
        "species_list": species,
        "genes": genes,
        "lines": [],
        "zygosities": list(Zygosity),
        "complex_names": complex_names(session),
        "kinds": list(WishKind),
        "statuses": list(WishStatus),
        "sexes": list(Sex),
        "animals": animals,
        "pairings": pairings,
        "animal_by_id": by_id,
        "checks": service.genetics_check(session, item) if item is not None else [],
        "result": session.get(Animal, item.result_animal_id)
        if item is not None and item.result_animal_id
        else None,
    }


@router.get("", response_class=HTMLResponse, name="wishlist_list")
async def wishlist_list(request: Request, session: SessionDep) -> Response:
    """Show the plans, narrowed by kind, status and season, with the season's capacity."""
    filters = service.filters_of(request.query_params)
    current = season_of(local_today())
    season = filters.season or _next_season(current)
    plans = service.listed(session, filters)
    species = {item.id: item for item in session.scalars(select(Species))}
    animals = {
        animal.id: animal
        for animal in session.scalars(
            select(Animal).where(
                Animal.id.in_(
                    {plan.pair_with_id for plan in plans if plan.pair_with_id}
                    | {plan.result_animal_id for plan in plans if plan.result_animal_id}
                )
            )
        )
    }
    context = {
        "plans": plans,
        "filters": filters,
        "kinds": list(WishKind),
        "statuses": list(WishStatus),
        "seasons": sorted({*service.seasons(session), current, _next_season(current)}),
        "capacity": service.capacity(session, season),
        "species_by_id": species,
        "animal_by_id": animals,
        "imported": request.query_params.get("imported"),
        "import_error": request.query_params.get("import_error"),
    }
    return _templates(request).TemplateResponse(
        request=request, name="wishlist/list.html", context=context
    )


def _species_from(request: Request, session: Session) -> int | None:
    raw = request.query_params.get("species_id")
    if raw and is_whole(raw) and session.get(Species, int(raw)) is not None:
        return int(raw)
    return session.scalar(select(Species.id).where(Species.code == "python_regius"))


@router.get("/new", response_class=HTMLResponse, name="wishlist_new")
async def wishlist_new(request: Request, session: SessionDep) -> Response:
    """Show an empty plan form."""
    kind = request.query_params.get("kind")
    form = service.WishForm(
        kind=WishKind(kind) if kind in {item.value for item in WishKind} else WishKind.PURCHASE,
        species_id=_species_from(request, session),
        season_target=_next_season(season_of(local_today())),
    )
    return _templates(request).TemplateResponse(
        request=request, name="wishlist/form.html", context=_form_context(session, form, None)
    )


async def _store(request: Request, session: Session, item: WishlistItem | None) -> Response:
    form = service.parse_form(await request.form())
    service.validate(session, form)
    if not form.valid:
        return _templates(request).TemplateResponse(
            request=request,
            name="wishlist/form.html",
            context=_form_context(session, form, item),
            status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
        )
    plan = service.save(session, form, item)
    session.commit()
    return RedirectResponse(
        request.url_for("wishlist_item", item_id=plan.id).path + "?saved=1",
        status_code=HTTPStatus.SEE_OTHER,
    )


@router.post("", name="wishlist_create")
async def wishlist_create(request: Request, session: SessionDep) -> Response:
    """Store a new plan."""
    return await _store(request, session, None)


@router.post("/import", name="wishlist_import")
async def wishlist_import(request: Request, session: SessionDep) -> Response:
    """Add the plans of a handoff file; a broken file adds nothing."""
    target = request.url_for("wishlist_list").path
    form = await request.form()
    upload = form.get("file")
    if not isinstance(upload, UploadFile):
        raise HTTPException(status_code=HTTPStatus.BAD_REQUEST)
    raw = await upload.read(MAX_FILE_BYTES + 1)
    try:
        if len(raw) > MAX_FILE_BYTES:
            message = "the file is too large"
            raise service.PlanFileError(message)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            message = "the file is not JSON"
            raise service.PlanFileError(message) from error
        added = service.import_plans(session, data)
    except service.PlanFileError as error:
        session.rollback()
        reason = str(error)[:300].replace("&", " ").replace("#", " ")
        return RedirectResponse(f"{target}?import_error={reason}", status_code=HTTPStatus.SEE_OTHER)
    session.commit()
    return RedirectResponse(f"{target}?imported={added}", status_code=HTTPStatus.SEE_OTHER)


def _item(session: Session, item_id: int) -> WishlistItem:
    item = session.get(WishlistItem, item_id)
    if item is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return item


@router.get("/{item_id}", response_class=HTMLResponse, name="wishlist_item")
async def wishlist_item(request: Request, session: SessionDep, item_id: int) -> Response:
    """Show one plan in its form, with the genetics check and the way to fulfil it."""
    item = _item(session, item_id)
    form = service.form_of(session, item)
    requested = request.query_params.get("species_id")
    if requested and is_whole(requested) and session.get(Species, int(requested)) is not None:
        form.species_id = int(requested)
    context = _form_context(session, form, item)
    context["saved"] = bool(request.query_params.get("saved"))
    return _templates(request).TemplateResponse(
        request=request, name="wishlist/form.html", context=context
    )


@router.post("/{item_id}", name="wishlist_update")
async def wishlist_update(request: Request, session: SessionDep, item_id: int) -> Response:
    """Store a changed plan."""
    return await _store(request, session, _item(session, item_id))


@router.post("/{item_id}/fulfil", name="wishlist_fulfil")
async def wishlist_fulfil(request: Request, session: SessionDep, item_id: int) -> Response:
    """Make the animal the plan came true as, then open its form to finish it."""
    item = _item(session, item_id)
    if item.species_id is None or item.result_animal_id is not None:
        raise HTTPException(status_code=HTTPStatus.CONFLICT)
    animal = service.fulfil(session, item)
    session.commit()
    return RedirectResponse(
        request.url_for("animals_edit", animal_id=animal.id).path,
        status_code=HTTPStatus.SEE_OTHER,
    )


@router.post("/{item_id}/delete", name="wishlist_delete")
async def wishlist_delete(request: Request, session: SessionDep, item_id: int) -> Response:
    """Forget a plan."""
    service.remove(session, _item(session, item_id))
    session.commit()
    return RedirectResponse(request.url_for("wishlist_list").path, status_code=HTTPStatus.SEE_OTHER)
