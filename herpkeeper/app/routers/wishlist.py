"""Plans: the board, one plan's card and form, its log, offers, and what comes of it."""

from __future__ import annotations

import json
from decimal import Decimal
from http import HTTPStatus
from typing import Annotated, Any
from urllib.parse import quote, urlencode

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException

from app import quarantine
from app import wishlist as service
from app import wishlist_flow as flow
from app.breeding import season_of
from app.db import get_db_session
from app.digits import is_whole
from app.enums import (
    Sex,
    WishKind,
    WishNoteKind,
    WishPriority,
    WishStatus,
    Zygosity,
)
from app.i18n import gettext, local_today
from app.models import (
    Animal,
    Expense,
    Gene,
    Pairing,
    Species,
    WishlistItem,
    WishlistNote,
    WishlistOffer,
)
from app.morphs import complex_names
from app.species import sorted_by_name

router = APIRouter(prefix="/wishlist", tags=["wishlist"])

SessionDep = Annotated[Session, Depends(get_db_session)]

MAX_FILE_BYTES: int = 512 * 1024
# Kinds a new plan can be; a passed-over offer now lives under its plan.
NEW_KINDS: tuple[WishKind, ...] = (
    WishKind.PURCHASE,
    WishKind.HOLDBACK,
    WishKind.PAIRING_IDEA,
    WishKind.EQUIPMENT,
)


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _next_season(today_season: str) -> str:
    start = int(today_season[:4]) + 1
    return f"{start}/{(start + 1) % 100:02d}"


def _item(session: Session, item_id: int) -> WishlistItem:
    item = session.get(WishlistItem, item_id)
    if item is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return item


def _offer(session: Session, item: WishlistItem, offer_id: int) -> WishlistOffer:
    offer = session.get(WishlistOffer, offer_id)
    if offer is None or offer.item_id != item.id:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return offer


def _to_card(request: Request, item_id: int, anchor: str = "", **params: str) -> Response:
    target = request.url_for("wishlist_item", item_id=item_id).path
    query = urlencode({key: value for key, value in params.items() if value})
    return RedirectResponse(
        f"{target}{'?' + query if query else ''}{'#' + anchor if anchor else ''}",
        status_code=HTTPStatus.SEE_OTHER,
    )


def _refused(request: Request, item_id: int, error: flow.FlowError, anchor: str = "") -> Response:
    return _to_card(request, item_id, anchor, error=error.message[:300])


def _plain(amount: Decimal | None) -> str:
    """Return an amount as a form field shows it: 14500, not 14500.00."""
    return "" if amount is None else f"{amount.normalize():f}"


# The board


@router.get("", response_class=HTMLResponse, name="wishlist_list")
async def wishlist_list(request: Request, session: SessionDep) -> Response:
    """Show the board: tabs by kind, groups by status, cards, with capacity and money."""
    today = local_today()
    filters = flow.board_filters(request.query_params)
    current = season_of(today)
    season = filters.season or _next_season(current)
    species = sorted_by_name(
        list(
            session.scalars(
                select(Species).where(
                    Species.id.in_(
                        select(WishlistItem.species_id).where(WishlistItem.species_id.is_not(None))
                    )
                )
            )
        )
    )
    context = {
        "board": flow.board(session, filters, today),
        "filters": filters,
        "tabs": flow.TABS,
        "priorities": list(WishPriority),
        "seasons": sorted({*service.seasons(session), current, _next_season(current)}),
        "season": season,
        "capacity": service.capacity(session, season),
        "money": flow.season_money(session, season),
        "due": flow.decisions_due(session, today),
        "species_list": species,
        "species_by_id": {row.id: row for row in session.scalars(select(Species))},
        "today": today,
        "imported": request.query_params.get("imported"),
        "import_error": request.query_params.get("import_error"),
        "budget_error": request.query_params.get("budget_error"),
        "notice": request.query_params.get("notice"),
    }
    return _templates(request).TemplateResponse(
        request=request, name="wishlist/list.html", context=context
    )


@router.post("/budget", name="wishlist_budget")
async def wishlist_budget(request: Request, session: SessionDep) -> Response:
    """Set what a season may cost."""
    form = await request.form()
    season = str(form.get("season") or "")
    target = request.url_for("wishlist_list").path
    try:
        flow.set_budget(session, season, form.get("budget_czk"))
    except flow.FlowError as error:
        session.rollback()
        query = urlencode({"season": season, "budget_error": error.message})
        return RedirectResponse(f"{target}?{query}", status_code=HTTPStatus.SEE_OTHER)
    session.commit()
    return RedirectResponse(
        f"{target}?{urlencode({'season': season})}#money", status_code=HTTPStatus.SEE_OTHER
    )


# The form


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
    kinds = list(NEW_KINDS)
    if form.kind not in kinds:
        kinds.append(form.kind)
    return {
        "form": form,
        "item": item,
        "species_list": species,
        "genes": genes,
        "lines": [],
        "zygosities": list(Zygosity),
        "complex_names": complex_names(session),
        "kinds": kinds,
        "statuses": [status for status in WishStatus if status in flow.OPEN]
        if item is None or item.status in flow.OPEN
        else list(WishStatus),
        "priorities": list(WishPriority),
        "sexes": list(Sex),
        "animals": animals,
        "pairings": pairings,
        "animal_by_id": {animal.id: animal for animal in animals},
    }


def _species_from(request: Request, session: Session) -> int | None:
    raw = request.query_params.get("species_id")
    if raw and is_whole(raw) and session.get(Species, int(raw)) is not None:
        return int(raw)
    return session.scalar(select(Species.id).where(Species.code == "python_regius"))


@router.get("/new", response_class=HTMLResponse, name="wishlist_new")
async def wishlist_new(request: Request, session: SessionDep) -> Response:
    """Show an empty plan form, of the kind the tab it was opened from holds."""
    kind = request.query_params.get("kind")
    form = service.WishForm(
        kind=WishKind(kind) if kind in {item.value for item in NEW_KINDS} else WishKind.PURCHASE,
        species_id=_species_from(request, session),
        season_target=_next_season(season_of(local_today())),
    )
    return _templates(request).TemplateResponse(
        request=request, name="wishlist/form.html", context=_form_context(session, form, None)
    )


async def _store(request: Request, session: Session, item: WishlistItem | None) -> Response:
    form = service.parse_form(await request.form())
    if item is not None and item.status in flow.CLOSED:
        # The status of a closed plan is changed by opening it again, so that
        # the closing day and the reason stay true.
        form.status = item.status
    elif form.status in flow.CLOSED:
        form.status = item.status if item is not None else WishStatus.IDEA
    service.validate(session, form)
    if not form.valid:
        return _templates(request).TemplateResponse(
            request=request,
            name="wishlist/form.html",
            context=_form_context(session, form, item),
            status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
        )
    before = flow.snapshot(item)
    plan = service.save(session, form, item)
    if item is None:
        flow.log(session, plan, gettext("Plan written"))
    else:
        flow.log_changes(session, plan, before)
    session.commit()
    return _to_card(request, plan.id, saved="1")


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
        reason = quote(str(error)[:300])
        return RedirectResponse(f"{target}?import_error={reason}", status_code=HTTPStatus.SEE_OTHER)
    session.commit()
    return RedirectResponse(f"{target}?imported={added}", status_code=HTTPStatus.SEE_OTHER)


# One plan


@router.get("/{item_id}", response_class=HTMLResponse, name="wishlist_item")
async def wishlist_item(request: Request, session: SessionDep, item_id: int) -> Response:
    """Show one plan: what it is, its offers, its log, and the steps it can take."""
    item = _item(session, item_id)
    today = local_today()
    animal_ids = {item.pair_with_id, item.result_animal_id} - {None}
    animals = (
        {row.id: row for row in session.scalars(select(Animal).where(Animal.id.in_(animal_ids)))}
        if animal_ids
        else {}
    )
    pairings = [
        session.get(Pairing, pairing_id) for pairing_id in service.pairings_of(session, item.id)
    ]
    pairing_animals = {
        row.id: row
        for row in session.scalars(
            select(Animal).where(
                Animal.id.in_(
                    {pairing.male_id for pairing in pairings if pairing}
                    | {pairing.female_id for pairing in pairings if pairing}
                )
            )
        )
    }
    genes = service.genes_of(session, item.id)
    gene_names = {
        gene.id: gene
        for gene in session.scalars(select(Gene).where(Gene.id.in_({row.gene_id for row in genes})))
    }
    context = {
        "item": item,
        "species": session.get(Species, item.species_id) if item.species_id else None,
        "partner": animals.get(item.pair_with_id) if item.pair_with_id else None,
        "result": animals.get(item.result_animal_id) if item.result_animal_id else None,
        "pairings": [pairing for pairing in pairings if pairing is not None],
        "pairing_animals": pairing_animals,
        "genes": genes,
        "gene_by_id": gene_names,
        "checks": service.genetics_check(session, item),
        "notes": flow.notes_of(session, item.id),
        "note_kinds": list(flow.TYPED_NOTES),
        "offers": flow.offers_of(session, item.id),
        "sexes": list(Sex),
        "expense": session.get(Expense, item.expense_id) if item.expense_id else None,
        "due": flow.due_state(item, today),
        "today": today,
        "is_open": item.status in flow.OPEN,
        "makes_animal": item.kind in flow.MAKES_AN_ANIMAL,
        "costs_money": item.kind in flow.COSTS_MONEY,
        "default_paid": _plain(flow.default_paid(session, item)),
        "quarantine_days": quarantine.DEFAULT_DAYS,
        "next_season": flow.next_season(item.season_target, today),
        "targets": flow.adoptable_targets(session, item)
        if item.kind is WishKind.REJECTED_CANDIDATE
        else [],
        "saved": bool(request.query_params.get("saved")),
        "error": request.query_params.get("error"),
        "done": request.query_params.get("done"),
    }
    return _templates(request).TemplateResponse(
        request=request, name="wishlist/item.html", context=context
    )


@router.get("/{item_id}/edit", response_class=HTMLResponse, name="wishlist_edit")
async def wishlist_edit(request: Request, session: SessionDep, item_id: int) -> Response:
    """Show one plan in its form."""
    item = _item(session, item_id)
    form = service.form_of(session, item)
    requested = request.query_params.get("species_id")
    if requested and is_whole(requested) and session.get(Species, int(requested)) is not None:
        form.species_id = int(requested)
    return _templates(request).TemplateResponse(
        request=request, name="wishlist/form.html", context=_form_context(session, form, item)
    )


@router.post("/{item_id}", name="wishlist_update")
async def wishlist_update(request: Request, session: SessionDep, item_id: int) -> Response:
    """Store a changed plan."""
    return await _store(request, session, _item(session, item_id))


@router.post("/{item_id}/status", name="wishlist_status")
async def wishlist_status(request: Request, session: SessionDep, item_id: int) -> Response:
    """Move an open plan between idea and planned, from its card or the board."""
    item = _item(session, item_id)
    form = await request.form()
    try:
        flow.set_status(session, item, form.get("status"))
    except flow.FlowError as error:
        session.rollback()
        return _refused(request, item.id, error)
    session.commit()
    back = str(form.get("back") or "")
    if back == "board":
        target = request.url_for("wishlist_list").path
        query = str(form.get("query") or "")
        return RedirectResponse(
            f"{target}{'?' + query if query else ''}#plan-{item.id}",
            status_code=HTTPStatus.SEE_OTHER,
        )
    return _to_card(request, item.id)


@router.post("/{item_id}/notes", name="wishlist_note_add")
async def wishlist_note_add(request: Request, session: SessionDep, item_id: int) -> Response:
    """Write a line into a plan's log."""
    item = _item(session, item_id)
    form = await request.form()
    try:
        flow.add_note(session, item, form.get("kind"), form.get("body"))
    except flow.FlowError as error:
        session.rollback()
        return _refused(request, item.id, error, "log")
    session.commit()
    return _to_card(request, item.id, "log")


@router.post("/{item_id}/notes/{note_id}/delete", name="wishlist_note_delete")
async def wishlist_note_delete(
    request: Request, session: SessionDep, item_id: int, note_id: int
) -> Response:
    """Forget a typed line of the log."""
    item = _item(session, item_id)
    note = session.get(WishlistNote, note_id)
    if note is None or note.item_id != item.id:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    if note.kind is WishNoteKind.STATUS:
        raise HTTPException(status_code=HTTPStatus.CONFLICT)
    flow.remove_note(session, note)
    session.commit()
    return _to_card(request, item.id, "log")


@router.post("/{item_id}/postpone", name="wishlist_postpone")
async def wishlist_postpone(request: Request, session: SessionDep, item_id: int) -> Response:
    """Move an open plan to the next season."""
    item = _item(session, item_id)
    try:
        season = flow.postpone(session, item, local_today())
    except flow.FlowError as error:
        session.rollback()
        return _refused(request, item.id, error)
    session.commit()
    return _to_card(request, item.id, done=f"postponed:{season}")


@router.post("/{item_id}/close", name="wishlist_close")
async def wishlist_close(request: Request, session: SessionDep, item_id: int) -> Response:
    """Close a plan as come true without an animal, or as dropped, with the reason."""
    item = _item(session, item_id)
    form = await request.form()
    try:
        result = flow.outcome(form.get("outcome"))
        if result is WishStatus.DONE and item.kind in flow.MAKES_AN_ANIMAL:
            # An animal that came true is made by fulfilling the plan.
            raise HTTPException(status_code=HTTPStatus.CONFLICT)
        flow.close(session, item, result, form.get("reason"), local_today())
    except flow.FlowError as error:
        session.rollback()
        return _refused(request, item.id, error)
    session.commit()
    return _to_card(request, item.id, done="closed")


@router.post("/{item_id}/reopen", name="wishlist_reopen")
async def wishlist_reopen(request: Request, session: SessionDep, item_id: int) -> Response:
    """Open a closed plan again."""
    item = _item(session, item_id)
    flow.reopen(session, item)
    session.commit()
    return _to_card(request, item.id, done="reopened")


@router.post("/{item_id}/fulfil", name="wishlist_fulfil")
async def wishlist_fulfil(request: Request, session: SessionDep, item_id: int) -> Response:
    """Make the plan come true: the animal, the expense, the quarantine, as confirmed."""
    item = _item(session, item_id)
    if item.status in flow.CLOSED or item.result_animal_id is not None:
        raise HTTPException(status_code=HTTPStatus.CONFLICT)
    if item.kind not in flow.MAKES_AN_ANIMAL and item.kind not in flow.COSTS_MONEY:
        raise HTTPException(status_code=HTTPStatus.CONFLICT)
    form = await request.form()
    try:
        confirmed = flow.parse_fulfilment(form, item)
        animal = flow.fulfil(session, item, confirmed, local_today())
    except flow.FlowError as error:
        session.rollback()
        return _refused(request, item.id, error)
    session.commit()
    if animal is not None:
        return RedirectResponse(
            request.url_for("animals_detail", animal_id=animal.id).path + "?from_plan=1",
            status_code=HTTPStatus.SEE_OTHER,
        )
    return _to_card(request, item.id, done="fulfilled")


@router.post("/{item_id}/delete", name="wishlist_delete")
async def wishlist_delete(request: Request, session: SessionDep, item_id: int) -> Response:
    """Forget a closed plan with its log and offers."""
    item = _item(session, item_id)
    try:
        flow.remove(session, item)
    except flow.FlowError as error:
        session.rollback()
        return _refused(request, item.id, error)
    session.commit()
    target = request.url_for("wishlist_list").path
    return RedirectResponse(
        f"{target}?tab=archive&notice=removed", status_code=HTTPStatus.SEE_OTHER
    )


# Offers


@router.post("/{item_id}/offers", name="wishlist_offer_add")
async def wishlist_offer_add(request: Request, session: SessionDep, item_id: int) -> Response:
    """Keep an offer under a plan."""
    item = _item(session, item_id)
    form = flow.parse_offer(await request.form())
    try:
        flow.add_offer(session, item, form)
    except flow.FlowError as error:
        session.rollback()
        return _refused(request, item.id, error, "offers")
    session.commit()
    return _to_card(request, item.id, "offers")


@router.post("/{item_id}/offers/{offer_id}/{action}", name="wishlist_offer_action")
async def wishlist_offer_action(
    request: Request, session: SessionDep, item_id: int, offer_id: int, action: str
) -> Response:
    """Choose, pass over, reconsider or forget one offer."""
    item = _item(session, item_id)
    offer = _offer(session, item, offer_id)
    form = await request.form()
    try:
        if action == "choose":
            flow.choose_offer(session, item, offer)
        elif action == "reject":
            flow.reject_offer(session, item, offer, form.get("reason"))
        elif action == "reopen":
            flow.reopen_offer(session, item, offer)
        elif action == "delete":
            flow.remove_offer(session, item, offer)
        else:
            raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    except flow.FlowError as error:
        session.rollback()
        return _refused(request, item.id, error, "offers")
    session.commit()
    return _to_card(request, item.id, "offers")


@router.post("/{item_id}/adopt", name="wishlist_adopt")
async def wishlist_adopt(request: Request, session: SessionDep, item_id: int) -> Response:
    """Move an old passed-over candidate under the plan it was offered for."""
    item = _item(session, item_id)
    form = await request.form()
    raw = form.get("target_id")
    target = session.get(WishlistItem, int(str(raw))) if is_whole(raw) else None
    if target is None:
        return _refused(request, item.id, flow.FlowError(gettext(flow.ERROR_TARGET)))
    try:
        flow.adopt(session, item, target)
    except flow.FlowError as error:
        session.rollback()
        return _refused(request, item.id, error)
    session.commit()
    return _to_card(request, target.id, "offers", done="adopted")


__all__ = ["router"]
