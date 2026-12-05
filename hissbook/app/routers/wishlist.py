"""Plans: the board, one plan's card and form, its log, offers, and what comes of it."""

from __future__ import annotations

import json
from decimal import Decimal
from http import HTTPStatus
from typing import Annotated, Any
from urllib.parse import quote, urlencode

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException

from app import media, quarantine
from app import wishlist as service
from app import wishlist_flow as flow
from app.breeding import season_of
from app.db import get_db_session
from app.digits import is_whole
from app.enums import (
    Sex,
    WishKind,
    WishNoteKind,
    WishOfferStatus,
    WishPriority,
    WishStatus,
    Zygosity,
)
from app.i18n import N_, gettext, local_today
from app.models import (
    Animal,
    Expense,
    Gene,
    Pairing,
    Species,
    WishlistItem,
    WishlistNote,
    WishlistOffer,
    WishlistPhoto,
)
from app.morphs import complex_names
from app.species import sorted_by_name

router = APIRouter(prefix="/wishlist", tags=["wishlist"])

SessionDep = Annotated[Session, Depends(get_db_session)]

MAX_FILE_BYTES: int = 512 * 1024
MAX_PICTURES: int = 10
CACHE_CONTROL: str = "private, max-age=31536000, immutable"
ERROR_PICTURE: str = N_("Pick a photo: JPEG, PNG, WebP or HEIC, up to 15 MB.")
ERROR_SHARE: str = N_("The media share cannot be written to right now. Try again later.")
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
                    | Species.id.in_(
                        select(WishlistOffer.species_id).where(
                            WishlistOffer.species_id.is_not(None)
                        )
                    )
                )
            )
        )
    )
    context = {
        "board": flow.board(session, filters, today),
        "offer_groups": flow.offer_list(session, flow.offer_filters(request.query_params))
        if filters.tab == flow.TAB_OFFERS
        else [],
        "offer_filters": flow.offer_filters(request.query_params),
        "offer_statuses": list(WishOfferStatus),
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


# Offers on their own


def _offer_by_id(session: Session, offer_id: int) -> WishlistOffer:
    offer = session.get(WishlistOffer, offer_id)
    if offer is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return offer


def _to_offer(request: Request, offer_id: int, anchor: str = "", **params: str) -> Response:
    target = request.url_for("wishlist_offer", offer_id=offer_id).path
    query = urlencode({key: value for key, value in params.items() if value})
    return RedirectResponse(
        f"{target}{'?' + query if query else ''}{'#' + anchor if anchor else ''}",
        status_code=HTTPStatus.SEE_OTHER,
    )


def _back(request: Request, form: Any, offer: WishlistOffer, **params: str) -> Response:  # noqa: ANN401
    """Return to the plan the step was taken from, or to the offer."""
    if str(form.get("back") or "") == "plan" and offer.item_id is not None:
        return _to_card(request, offer.item_id, "offers", **params)
    back_item = form.get("back_item")
    if is_whole(back_item):
        return _to_card(request, int(str(back_item)), "offers", **params)
    return _to_offer(request, offer.id, **params)


async def _keep_photo(
    request: Request,
    session: Session,
    *,
    item: WishlistItem | None = None,
    offer: WishlistOffer | None = None,
) -> None:
    form = await request.form()
    uploads = [field for field in form.getlist("file") if isinstance(field, UploadFile)]
    if not uploads:
        raise flow.FlowError(gettext(ERROR_PICTURE), "file")
    for upload in uploads[:MAX_PICTURES]:
        raw = await upload.read(media.MAX_BYTES + 1)
        try:
            flow.add_photo(session, raw, upload.filename or "picture", item=item, offer=offer)
        except media.ShareUnavailableError as error:
            raise flow.FlowError(gettext(ERROR_SHARE), "file") from error
        except media.MediaError as error:
            raise flow.FlowError(gettext(ERROR_PICTURE), "file") from error


def _offer_form_context(
    session: Session, form: flow.OfferForm, offer: WishlistOffer | None, item: WishlistItem | None
) -> dict[str, Any]:
    return {
        "form": form,
        "offer": offer,
        "plan": item,
        "species_list": sorted_by_name(list(session.scalars(select(Species)))),
        "sexes": list(Sex),
    }


@router.get("/offers/new", response_class=HTMLResponse, name="wishlist_offer_new")
async def wishlist_offer_new(request: Request, session: SessionDep) -> Response:
    """Show an empty offer form, on its own or for a plan."""
    raw = request.query_params.get("item_id")
    item = session.get(WishlistItem, int(raw)) if raw and is_whole(raw) else None
    form = flow.OfferForm(
        species_id=item.species_id if item else _species_from(request, session),
        sex=item.sex if item else None,
        currency=item.currency if item and item.currency else service.home_currency(),
    )
    return _templates(request).TemplateResponse(
        request=request,
        name="wishlist/offer_form.html",
        context=_offer_form_context(session, form, None, item),
    )


@router.post("/offers", name="wishlist_offer_create")
async def wishlist_offer_create(request: Request, session: SessionDep) -> Response:
    """Keep a new offer, then show it."""
    data = await request.form()
    raw = data.get("item_id")
    item = session.get(WishlistItem, int(str(raw))) if is_whole(raw) else None
    form = flow.parse_offer(data)
    try:
        offer = flow.add_offer(session, item, form)
    except flow.FlowError:
        session.rollback()
        return _templates(request).TemplateResponse(
            request=request,
            name="wishlist/offer_form.html",
            context=_offer_form_context(session, form, None, item),
            status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
        )
    session.commit()
    return _to_offer(request, offer.id, saved="1")


@router.get("/offers/{offer_id}", response_class=HTMLResponse, name="wishlist_offer")
async def wishlist_offer(request: Request, session: SessionDep, offer_id: int) -> Response:
    """Show one offer: what, who, how much, its pictures, the plan it answers."""
    offer = _offer_by_id(session, offer_id)
    item = session.get(WishlistItem, offer.item_id) if offer.item_id else None
    context = {
        "offer": offer,
        "plan": item,
        "species": session.get(Species, offer.species_id) if offer.species_id else None,
        "photos": flow.photos_of(session, offer_id=offer.id),
        "plans": flow.open_plans(session, offer),
        "plan_open": item is not None and item.status in flow.OPEN,
        "saved": bool(request.query_params.get("saved")),
        "error": request.query_params.get("error"),
    }
    return _templates(request).TemplateResponse(
        request=request, name="wishlist/offer.html", context=context
    )


@router.get("/offers/{offer_id}/edit", response_class=HTMLResponse, name="wishlist_offer_edit")
async def wishlist_offer_edit(request: Request, session: SessionDep, offer_id: int) -> Response:
    """Show one offer in its form."""
    offer = _offer_by_id(session, offer_id)
    item = session.get(WishlistItem, offer.item_id) if offer.item_id else None
    return _templates(request).TemplateResponse(
        request=request,
        name="wishlist/offer_form.html",
        context=_offer_form_context(session, flow.offer_form_of(offer), offer, item),
    )


@router.post("/offers/{offer_id}", name="wishlist_offer_update")
async def wishlist_offer_update(request: Request, session: SessionDep, offer_id: int) -> Response:
    """Store a changed offer."""
    offer = _offer_by_id(session, offer_id)
    form = flow.parse_offer(await request.form())
    try:
        flow.update_offer(session, offer, form)
    except flow.FlowError:
        session.rollback()
        item = session.get(WishlistItem, offer.item_id) if offer.item_id else None
        return _templates(request).TemplateResponse(
            request=request,
            name="wishlist/offer_form.html",
            context=_offer_form_context(session, form, offer, item),
            status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
        )
    session.commit()
    return _to_offer(request, offer.id, saved="1")


@router.post("/offers/{offer_id}/photos", name="wishlist_offer_photo_add")
async def wishlist_offer_photo_add(
    request: Request, session: SessionDep, offer_id: int
) -> Response:
    """Keep pictures of an offer."""
    offer = _offer_by_id(session, offer_id)
    try:
        await _keep_photo(request, session, offer=offer)
    except flow.FlowError as error:
        session.rollback()
        return _to_offer(request, offer.id, "photos", error=error.message)
    session.commit()
    return _to_offer(request, offer.id, "photos")


@router.post("/offers/{offer_id}/{action}", name="wishlist_offer_action")
async def wishlist_offer_action(
    request: Request, session: SessionDep, offer_id: int, action: str
) -> Response:
    """Tie, untie, choose, turn down, reconsider, forget an offer, or make a plan of it."""
    offer = _offer_by_id(session, offer_id)
    form = await request.form()
    item = session.get(WishlistItem, offer.item_id) if offer.item_id else None
    try:
        if action == "link":
            raw = form.get("item_id")
            target = session.get(WishlistItem, int(str(raw))) if is_whole(raw) else None
            if target is None:
                raise flow.FlowError(gettext(flow.ERROR_TARGET), "item_id")
            flow.link_offer(session, target, offer)
        elif action == "unlink":
            flow.unlink_offer(session, offer)
        elif action == "choose":
            if item is None:
                raise HTTPException(status_code=HTTPStatus.CONFLICT)
            flow.choose_offer(session, item, offer)
        elif action == "reject":
            flow.reject_offer(session, offer, form.get("reason"))
        elif action == "reopen":
            flow.reopen_offer(session, offer)
        elif action == "plan":
            made = flow.plan_from_offer(session, offer, local_today())
            session.commit()
            return _to_card(request, made.id, saved="1")
        elif action == "delete":
            back_item = offer.item_id
            flow.remove_offer(session, offer)
            session.commit()
            if str(form.get("back") or "") == "plan" and back_item is not None:
                return _to_card(request, back_item, "offers")
            target_list = request.url_for("wishlist_list").path
            return RedirectResponse(
                f"{target_list}?tab=offers&notice=offer_removed",
                status_code=HTTPStatus.SEE_OTHER,
            )
        else:
            raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    except flow.FlowError as error:
        session.rollback()
        return _back(request, form, offer, error=error.message[:300])
    session.commit()
    return _back(request, form, offer)


# Pictures


def _photo(session: Session, photo_id: int) -> WishlistPhoto:
    photo = session.get(WishlistPhoto, photo_id)
    if photo is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return photo


def _send_photo(photo: WishlistPhoto, *, thumbnail: bool) -> Response:
    try:
        path = media.picture_path(photo.path, thumbnail=thumbnail)
    except ValueError as error:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND) from error
    if not path.is_file():
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return FileResponse(path, media_type=photo.mime, headers={"Cache-Control": CACHE_CONTROL})


@router.get("/photos/{photo_id}", name="wishlist_photo")
async def wishlist_photo(session: SessionDep, photo_id: int) -> Response:
    """Send a picture of a plan or an offer."""
    return _send_photo(_photo(session, photo_id), thumbnail=False)


@router.get("/photos/{photo_id}/thumb", name="wishlist_photo_thumb")
async def wishlist_photo_thumb(session: SessionDep, photo_id: int) -> Response:
    """Send the thumbnail of a picture."""
    return _send_photo(_photo(session, photo_id), thumbnail=True)


@router.post("/photos/{photo_id}/delete", name="wishlist_photo_delete")
async def wishlist_photo_delete(request: Request, session: SessionDep, photo_id: int) -> Response:
    """Forget a picture."""
    photo = _photo(session, photo_id)
    item_id, offer_id = photo.item_id, photo.offer_id
    flow.remove_photo(session, photo)
    session.commit()
    if item_id is not None:
        return _to_card(request, item_id, "photos")
    return _to_offer(request, offer_id or 0, "photos")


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
        "loose_offers": flow.loose_offers(session, item) if item.status in flow.OPEN else [],
        "photos": flow.photos_of(session, item_id=item.id),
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


# Offers under a plan


@router.post("/{item_id}/offers", name="wishlist_offer_add")
async def wishlist_offer_add(request: Request, session: SessionDep, item_id: int) -> Response:
    """Keep a new offer under a plan."""
    item = _item(session, item_id)
    form = flow.parse_offer(await request.form())
    try:
        flow.add_offer(session, item, form)
    except flow.FlowError as error:
        session.rollback()
        return _refused(request, item.id, error, "offers")
    session.commit()
    return _to_card(request, item.id, "offers")


@router.post("/{item_id}/offers/link", name="wishlist_offer_link")
async def wishlist_offer_link(request: Request, session: SessionDep, item_id: int) -> Response:
    """Tie an offer from the offers list to a plan."""
    item = _item(session, item_id)
    form = await request.form()
    raw = form.get("offer_id")
    offer = session.get(WishlistOffer, int(str(raw))) if is_whole(raw) else None
    if offer is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    try:
        flow.link_offer(session, item, offer)
    except flow.FlowError as error:
        session.rollback()
        return _refused(request, item.id, error, "offers")
    session.commit()
    return _to_card(request, item.id, "offers")


@router.post("/{item_id}/photos", name="wishlist_photo_add")
async def wishlist_photo_add(request: Request, session: SessionDep, item_id: int) -> Response:
    """Keep a picture of a plan."""
    item = _item(session, item_id)
    try:
        await _keep_photo(request, session, item=item)
    except flow.FlowError as error:
        session.rollback()
        return _refused(request, item.id, error, "photos")
    session.commit()
    return _to_card(request, item.id, "photos")


@router.post("/{item_id}/adopt", name="wishlist_adopt")
async def wishlist_adopt(request: Request, session: SessionDep, item_id: int) -> Response:
    """Turn an old passed-over candidate into an offer, on its own or under a plan."""
    item = _item(session, item_id)
    form = await request.form()
    raw = form.get("target_id")
    target = session.get(WishlistItem, int(str(raw))) if is_whole(raw) else None
    if raw not in (None, "", "none") and target is None:
        return _refused(request, item.id, flow.FlowError(gettext(flow.ERROR_TARGET)))
    try:
        offer = flow.adopt(session, item, target)
    except flow.FlowError as error:
        session.rollback()
        return _refused(request, item.id, error)
    session.commit()
    if target is not None:
        return _to_card(request, target.id, "offers", done="adopted")
    return _to_offer(request, offer.id, saved="1")


__all__ = ["router"]
