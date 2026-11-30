"""The feeder screens: what there is to feed with, and writing down what changed.

One screen for the stock across every species, and one card per colony. The card
shows what that kind of colony actually has: litters for a rodent colony,
harvests and counts for a roach bin, purchases with their age for a box of
crickets. Offering all three on every card would mean offering a litter of
crickets.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import colony_care as care
from app import events as event_service
from app import feeder_forms as forms
from app import feeder_records as records
from app import feeders as service
from app import plan
from app.db import get_db_session
from app.enums import FeederKind, StockReason
from app.i18n import N_, get_timezone, gettext, local_text, local_today
from app.models import (
    Colony,
    ColonyBreeders,
    ColonyChore,
    ColonyChoreLog,
    Enclosure,
    FeederItem,
    FeederSpecies,
    Litter,
    StockMovement,
)

router = APIRouter(prefix="/feeders", tags=["feeders"])

SessionDep = Annotated[Session, Depends(get_db_session)]

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

# How much of a colony's history is worth having on its card. Enough to see the
# last few weeks of a working colony without turning the card into a ledger.
HISTORY: Final[int] = 40

ERROR_CHORE_WHEN: Final[str] = N_(
    "The time is not right: it cannot be in the future or more than five years back."
)
ERROR_SALE_COUNT: Final[str] = N_("Write how many were sold, a whole number from 1.")
ERROR_SALE_STOCK: Final[str] = N_(
    "There are only %(count)s of this size here by the records. Correct the count first."
)


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _user(request: Request) -> str | None:
    state: dict[str, Any] = request.scope.get("state", {})
    user = state.get("user")
    return user if isinstance(user, str) and user else None


def _stock_context(session: Session, **extra: Any) -> dict[str, Any]:  # noqa: ANN401
    today = local_today()
    # Some thirty feeder species are shipped; the stock shows the ones a colony
    # keeps, and any other whose records count to something - a feed written
    # against a size nobody keeps a colony of is a mismatch worth seeing.
    kept = set(session.scalars(select(Colony.species_id)))
    blocks = [
        block
        for block in service.stock(session, today)
        if block.species.id in kept or any(size.quantity for size in block.sizes)
    ]
    batch_warnings = [
        batch
        for block in blocks
        if block.species.kind is FeederKind.CRICKET
        for batch in service.batches_of(session, block.species.id, None, today)
        if batch.stale
    ]
    return {
        "blocks": blocks,
        "chores_due": care.due(session, today),
        "colonies": service.colonies(session),
        "species_by_id": {block.species.id: block.species for block in blocks},
        "batch_warnings": batch_warnings,
        "today": today,
        **extra,
    }


def _colony_context(session: Session, colony: Colony, **extra: Any) -> dict[str, Any]:  # noqa: ANN401
    today = local_today()
    feeder = session.get(FeederSpecies, colony.species_id)
    if feeder is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    items = service.items_of(session, feeder.id)
    context: dict[str, Any] = {
        "colony": colony,
        "feeder": feeder,
        "items": items,
        "stock": service.stock_of(session, feeder, items, today),
        "history": service.movements_of(session, colony.id, HISTORY),
        "items_by_id": {item.id: item for item in items},
        "litters": [],
        "batches": [],
        "enclosure": (
            session.get(Enclosure, colony.enclosure_id) if colony.enclosure_id is not None else None
        ),
        "today": today,
        "errors": {},
        "failed_form": None,
        "can_delete": not service.has_history(session, colony.id),
        "footprint": records.footprint(session, colony),
        "group": records.group_of(session, colony.id),
        "breeding": None,
        "all_litters": [],
        "editable": records.editable,
        "notice": None,
        "move_targets": records.move_targets(session, colony),
        "chores": care.states(session, colony.id, today),
        "chore_log": care.log_of(session, colony.id),
        "chore_names": {chore.id: chore for chore in care.chores_of(session, colony.id)},
        "usual_chores": care.USUAL.get(colony.kind, ()),
        "now_local": datetime.now(get_timezone()).strftime("%Y-%m-%dT%H:%M"),
    }
    if feeder.kind is FeederKind.RODENT:
        context["litters"] = service.litters_of(session, colony.id, items, today)
        context["all_litters"] = service.litters_of(
            session, colony.id, items, today, include_spent=True
        )
        context["breeding"] = records.breeding(session, colony, context["group"], today)
    if feeder.kind is FeederKind.CRICKET:
        # Batches are the species', not the colony's: what is left of a purchase
        # is worked out from the stock, and the stock of a size is one number for
        # the whole room rather than one per bin.
        context["batches"] = service.batches_of(session, feeder.id, items, today)
    context.update(extra)
    return context


def _colony_or_404(session: Session, colony_id: int) -> Colony:
    colony = session.get(Colony, colony_id)
    if colony is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return colony


def _size_of(session: Session, colony: Colony, item_id: int) -> FeederItem | None:
    """Return the size, but only if it belongs to the species of this colony."""
    item = session.get(FeederItem, item_id)
    if item is None or item.species_id != colony.species_id:
        return None
    return item


def _litter_of(session: Session, colony: Colony, litter_id: int) -> Litter | None:
    litter = session.get(Litter, litter_id)
    if litter is None or litter.colony_id != colony.id:
        return None
    return litter


@router.get("", response_class=HTMLResponse, name="feeders_stock")
async def stock_screen(request: Request, session: SessionDep) -> Response:
    """Show the whole feeder stock, one block per species."""
    return _templates(request).TemplateResponse(
        request=request,
        name="feeders/stock.html",
        context=_stock_context(session, errors={}),
    )


@router.get("/plan", response_class=HTMLResponse, name="feeders_plan")
async def plan_screen(request: Request, session: SessionDep) -> Response:
    """Show the fortnight: what the animals need and when the litters run short."""
    today = datetime.now(UTC).astimezone(get_timezone()).date()
    return _templates(request).TemplateResponse(
        request=request,
        name="feeders/plan.html",
        context={"plan": plan.build(session, today)},
    )


@router.post("/threshold", name="feeders_threshold")
async def set_threshold(request: Request, session: SessionDep) -> Response:
    """Set the count below which one size counts as low."""
    data = await request.form()
    item_id, value, errors = forms.parse_threshold_form(data)
    item = session.get(FeederItem, item_id) if item_id else None
    if item is None:
        errors.setdefault("item_id", gettext(forms.ERROR_UNKNOWN_SIZE))
    if errors:
        return _templates(request).TemplateResponse(
            request=request,
            name="feeders/stock.html",
            context=_stock_context(session, errors=errors),
            status_code=HTTPStatus.BAD_REQUEST,
        )
    if item is not None:
        item.min_stock = value
        session.commit()
        _LOGGER.info("Low stock threshold for feeder item %s set to %s", item.id, value)
    target = request.url_for("feeders_stock").path
    return RedirectResponse(f"{target}?threshold=1", status_code=HTTPStatus.SEE_OTHER)


@router.post("/per-litre", name="feeders_per_litre")
async def set_per_litre(request: Request, session: SessionDep) -> Response:
    """Set roughly how many of one size fill a litre, or clear it."""
    data = await request.form()
    item_id, value, errors = forms.parse_per_litre_form(data)
    item = session.get(FeederItem, item_id) if item_id else None
    if item is None:
        errors.setdefault("item_id", gettext(forms.ERROR_UNKNOWN_SIZE))
    if errors:
        return _templates(request).TemplateResponse(
            request=request,
            name="feeders/stock.html",
            context=_stock_context(session, errors=errors),
            status_code=HTTPStatus.BAD_REQUEST,
        )
    if item is not None:
        item.per_litre = value
        session.commit()
        _LOGGER.info("Count per litre for feeder item %s set to %s", item.id, value)
    target = request.url_for("feeders_stock").path
    return RedirectResponse(f"{target}?per_litre=1", status_code=HTTPStatus.SEE_OTHER)


def _colony_form_context(session: Session, **extra: Any) -> dict[str, Any]:  # noqa: ANN401
    return {
        "species_list": service.species(session),
        "enclosures": list(session.scalars(select(Enclosure).order_by(Enclosure.name))),
        "today": local_today(),
        **extra,
    }


@router.get("/new", response_class=HTMLResponse, name="feeders_colony_new")
async def new_colony(request: Request, session: SessionDep) -> Response:
    """Show the empty colony form.

    The two selects start on a pair that goes together. Which kinds of colony a
    species can be kept in is not something the browser can work out without
    scripting, so what is offered first is what saves; a species the chosen kind
    does not fit is answered by the form rather than by silence.
    """
    offered = service.species(session)
    form = forms.ColonyForm(founded_at=local_today())
    # Opened from a feeder's card, the form starts on that feeder. Anything
    # else in the address - a number that is no feeder, a word - is ignored.
    wanted = request.query_params.get("species_id", "")
    chosen = next((one for one in offered if wanted.isdigit() and one.id == int(wanted)), None)
    if chosen is None and offered:
        chosen = offered[0]
    if chosen is not None:
        form.species_id = chosen.id
        form.kind = service.KINDS_FOR[chosen.kind][0]
    return _templates(request).TemplateResponse(
        request=request,
        name="feeders/colony_form.html",
        context=_colony_form_context(session, form=form, colony=None),
    )


def _validated_colony(
    session: Session, form: forms.ColonyForm, colony: Colony | None
) -> FeederSpecies | None:
    """Check the parts of the colony form the parser cannot check on its own."""
    feeder = session.get(FeederSpecies, form.species_id) if form.species_id else None
    if feeder is None:
        form.errors.setdefault("species_id", gettext(forms.ERROR_NOT_A_CHOICE))
        return None
    if form.kind not in service.KINDS_FOR[feeder.kind]:
        form.errors["kind"] = gettext(forms.ERROR_KIND_MISMATCH)
    if form.enclosure_id is not None and session.get(Enclosure, form.enclosure_id) is None:
        form.errors["enclosure_id"] = gettext(forms.ERROR_NOT_A_CHOICE)
    taken = session.scalar(select(Colony).where(Colony.name == form.name))
    if taken is not None and (colony is None or taken.id != colony.id):
        form.errors["name"] = gettext(forms.ERROR_NAME_TAKEN)
    return feeder


@router.post("/new", name="feeders_colony_create")
async def create_colony(request: Request, session: SessionDep) -> Response:
    """Write down a new colony."""
    data = await request.form()
    form = forms.parse_colony_form(data, local_today())
    _validated_colony(session, form, None)
    if not form.valid:
        return _templates(request).TemplateResponse(
            request=request,
            name="feeders/colony_form.html",
            context=_colony_form_context(session, form=form, colony=None),
            status_code=HTTPStatus.BAD_REQUEST,
        )

    colony = Colony(
        name=form.name,
        kind=form.kind,
        species_id=form.species_id,
        enclosure_id=form.enclosure_id,
        founded_at=form.founded_at,
        active=form.active,
    )
    session.add(colony)
    session.commit()
    _LOGGER.info("Created colony %s", colony.id)
    target = request.url_for("feeders_colony", colony_id=colony.id).path
    return RedirectResponse(f"{target}?created=1", status_code=HTTPStatus.SEE_OTHER)


@router.get("/{colony_id}", response_class=HTMLResponse, name="feeders_colony")
async def colony_card(request: Request, session: SessionDep, colony_id: int) -> Response:
    """Show one colony: its stock, what it holds, and its history."""
    colony = _colony_or_404(session, colony_id)
    notice = next(
        (
            key
            for key in (
                "group",
                "litter_saved",
                "litter_removed",
                "record_saved",
                "record_removed",
                "notes",
                "moved_in",
                "sold",
                "chore_done",
                "chore_saved",
                "chore_removed",
            )
            if request.query_params.get(key)
        ),
        None,
    )
    return _templates(request).TemplateResponse(
        request=request,
        name="feeders/colony.html",
        context=_colony_context(session, colony, notice=notice),
    )


def _corrected(request: Request, colony: Colony, what: str, anchor: str) -> Response:
    target = request.url_for("feeders_colony", colony_id=colony.id).path
    return RedirectResponse(f"{target}?{what}=1#{anchor}", status_code=HTTPStatus.SEE_OTHER)


def _not_corrected(
    request: Request, session: Session, colony: Colony, which: str, error: records.RecordError
) -> Response:
    session.rollback()
    return _refused(request, session, colony, which, {error.key or which: error.message})


@router.post("/{colony_id}/breeders", name="feeders_breeders_set")
async def set_breeders(request: Request, session: SessionDep, colony_id: int) -> Response:
    """Write the breeding group from a day on."""
    colony = _colony_or_404(session, colony_id)
    try:
        records.set_group(session, colony, await request.form(), local_today())
    except records.RecordError as error:
        return _not_corrected(request, session, colony, "group", error)
    session.commit()
    return _corrected(request, colony, "group", "group")


@router.post("/{colony_id}/breeders/{entry_id}/delete", name="feeders_breeders_delete")
async def delete_breeders(
    request: Request, session: SessionDep, colony_id: int, entry_id: int
) -> Response:
    """Forget one entry of the breeding group's history."""
    colony = _colony_or_404(session, colony_id)
    entry = session.get(ColonyBreeders, entry_id)
    if entry is None or entry.colony_id != colony.id:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    records.remove_group_entry(session, entry)
    session.commit()
    return _corrected(request, colony, "group", "group")


@router.post("/{colony_id}/notes", name="feeders_colony_notes")
async def save_notes(request: Request, session: SessionDep, colony_id: int) -> Response:
    """Keep notes about the colony."""
    colony = _colony_or_404(session, colony_id)
    records.save_notes(colony, (await request.form()).get("notes"))
    session.commit()
    return _corrected(request, colony, "notes", "notes")


@router.post("/{colony_id}/litters/{litter_id}/edit", name="feeders_litter_edit")
async def edit_litter(
    request: Request, session: SessionDep, colony_id: int, litter_id: int
) -> Response:
    """Correct a litter."""
    colony = _colony_or_404(session, colony_id)
    litter = _litter_of(session, colony, litter_id)
    if litter is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    try:
        records.update_litter(session, litter, await request.form(), local_today())
    except records.RecordError as error:
        return _not_corrected(request, session, colony, "litter_edit", error)
    session.commit()
    return _corrected(request, colony, "litter_saved", "litters")


@router.post("/{colony_id}/litters/{litter_id}/delete", name="feeders_litter_delete")
async def delete_litter(
    request: Request, session: SessionDep, colony_id: int, litter_id: int
) -> Response:
    """Take a litter away with the corrections written against it."""
    colony = _colony_or_404(session, colony_id)
    litter = _litter_of(session, colony, litter_id)
    if litter is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    try:
        records.remove_litter(session, litter)
    except records.RecordError as error:
        return _not_corrected(request, session, colony, "litter_edit", error)
    session.commit()
    return _corrected(request, colony, "litter_removed", "litters")


@router.post("/{colony_id}/litters/move", name="feeders_litter_move")
async def move_litter(request: Request, session: SessionDep, colony_id: int) -> Response:
    """Move young of a litter into another colony of the same species."""
    colony = _colony_or_404(session, colony_id)
    try:
        moved = records.move_litter(session, colony, await request.form(), local_today())
    except records.RecordError as error:
        return _not_corrected(request, session, colony, "move", error)
    session.commit()
    target = request.url_for("feeders_colony", colony_id=moved.colony_id).path
    return RedirectResponse(f"{target}?moved_in=1#litters", status_code=HTTPStatus.SEE_OTHER)


def _movement_of(session: Session, colony: Colony, movement_id: int) -> StockMovement:
    movement = session.get(StockMovement, movement_id)
    if movement is None or movement.colony_id != colony.id:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return movement


@router.post("/{colony_id}/records/{movement_id}/edit", name="feeders_record_edit")
async def edit_record(
    request: Request, session: SessionDep, colony_id: int, movement_id: int
) -> Response:
    """Correct one record of the colony."""
    colony = _colony_or_404(session, colony_id)
    movement = _movement_of(session, colony, movement_id)
    try:
        records.update_movement(session, movement, await request.form(), local_today())
    except records.RecordError as error:
        return _not_corrected(request, session, colony, "record", error)
    session.commit()
    return _corrected(request, colony, "record_saved", "history")


@router.post("/{colony_id}/records/{movement_id}/delete", name="feeders_record_delete")
async def delete_record(
    request: Request, session: SessionDep, colony_id: int, movement_id: int
) -> Response:
    """Take one record of the colony away."""
    colony = _colony_or_404(session, colony_id)
    movement = _movement_of(session, colony, movement_id)
    try:
        records.remove_movement(session, movement)
    except records.RecordError as error:
        return _not_corrected(request, session, colony, "record", error)
    session.commit()
    return _corrected(request, colony, "record_removed", "history")


@router.get("/{colony_id}/edit", response_class=HTMLResponse, name="feeders_colony_edit")
async def edit_colony(request: Request, session: SessionDep, colony_id: int) -> Response:
    """Show the colony form filled in."""
    colony = _colony_or_404(session, colony_id)
    form = forms.ColonyForm(
        name=colony.name,
        kind=colony.kind,
        species_id=colony.species_id,
        enclosure_id=colony.enclosure_id,
        founded_at=colony.founded_at,
        active=colony.active,
    )
    return _templates(request).TemplateResponse(
        request=request,
        name="feeders/colony_form.html",
        context=_colony_form_context(session, form=form, colony=colony),
    )


@router.post("/{colony_id}/edit", name="feeders_colony_save")
async def save_colony(request: Request, session: SessionDep, colony_id: int) -> Response:
    """Save a change to a colony.

    The species is fixed once the colony exists. Changing it would leave every
    movement and every litter written against it pointing at sizes of another
    animal, which is not an edit but a different colony.
    """
    colony = _colony_or_404(session, colony_id)
    data = await request.form()
    form = forms.parse_colony_form(data, local_today(), require_species=False)
    form.species_id = colony.species_id
    _validated_colony(session, form, colony)
    if not form.valid:
        return _templates(request).TemplateResponse(
            request=request,
            name="feeders/colony_form.html",
            context=_colony_form_context(session, form=form, colony=colony),
            status_code=HTTPStatus.BAD_REQUEST,
        )

    colony.name = form.name
    colony.kind = form.kind
    colony.enclosure_id = form.enclosure_id
    colony.founded_at = form.founded_at
    colony.active = form.active
    session.commit()
    _LOGGER.info("Saved colony %s", colony.id)
    target = request.url_for("feeders_colony", colony_id=colony.id).path
    return RedirectResponse(f"{target}?saved=1", status_code=HTTPStatus.SEE_OTHER)


def _refused(
    request: Request,
    session: Session,
    colony: Colony,
    which: str,
    errors: dict[str, str],
    status: HTTPStatus = HTTPStatus.BAD_REQUEST,
) -> Response:
    """Send the colony card back with the messages on the form that failed."""
    return _templates(request).TemplateResponse(
        request=request,
        name="feeders/colony.html",
        context=_colony_context(session, colony, errors=errors, failed_form=which),
        status_code=status,
    )


def _done(request: Request, colony: Colony, what: str) -> Response:
    target = request.url_for("feeders_colony", colony_id=colony.id).path
    return RedirectResponse(f"{target}?{what}=1", status_code=HTTPStatus.SEE_OTHER)


@router.post("/{colony_id}/delete", name="feeders_colony_delete")
async def remove_colony(request: Request, session: SessionDep, colony_id: int) -> Response:
    """Take a colony away, with everything written against it once that is confirmed.

    An empty colony goes at once. One with records goes only with the
    confirmation the dialog sends, which named what will go with it.
    """
    colony = _colony_or_404(session, colony_id)
    data = await request.form()
    found = records.footprint(session, colony)
    if not found.empty and data.get("confirm") != "1":
        return _refused(
            request,
            session,
            colony,
            "delete",
            {"delete": gettext(forms.ERROR_COLONY_HAS_HISTORY)},
            HTTPStatus.CONFLICT,
        )
    records.remove_colony(session, colony)
    session.commit()
    _LOGGER.info("Removed colony %s with %s records", colony_id, found.records)
    target = request.url_for("feeders_stock").path
    return RedirectResponse(f"{target}?removed=1", status_code=HTTPStatus.SEE_OTHER)


@router.post("/{colony_id}/litter", name="feeders_litter_add")
async def add_litter(request: Request, session: SessionDep, colony_id: int) -> Response:
    """Write down a litter."""
    colony = _colony_or_404(session, colony_id)
    feeder = session.get(FeederSpecies, colony.species_id)
    if feeder is None or feeder.kind is not FeederKind.RODENT:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)

    data = await request.form()
    today = local_today()
    form = forms.parse_litter_form(data, today)
    raw_size = str(data.get("size_id") or "")
    if raw_size.isdigit():
        # Young already in the cage with no day of birth written: the day is
        # worked out from the size they are now, the middle of its age range.
        item = _size_of(session, colony, int(raw_size))
        born = service.born_for_size(item, today) if item is not None else None
        if born is None:
            form.errors["size_id"] = gettext(forms.ERROR_UNKNOWN_SIZE)
        else:
            form.born_date = born
            estimate = gettext("born about %(day)s, by size %(size)s") % {
                "day": born.strftime("%d. %m. %Y"),
                "size": local_text(item.name_i18n) if item else "",
            }
            form.note = f"{estimate} — {form.note}" if form.note else estimate
    if not form.valid:
        return _refused(request, session, colony, "litter", form.errors)

    service.add_litter(session, colony, form.born_date, form.count_born, form.note)
    session.commit()
    _LOGGER.info("Recorded a litter of %s in colony %s", form.count_born, colony.id)
    return _done(request, colony, "litter")


@router.post("/{colony_id}/sale", name="feeders_sale")
async def sell(request: Request, session: SessionDep, colony_id: int) -> Response:
    """Write feeders sold out of the colony, with what they brought in."""
    colony = _colony_or_404(session, colony_id)
    data = await request.form()
    today = local_today()
    errors: dict[str, str] = {}
    raw_item = str(data.get("item_id") or "")
    item = _size_of(session, colony, int(raw_item)) if raw_item.isdigit() else None
    if item is None:
        errors["item_id"] = gettext(forms.ERROR_UNKNOWN_SIZE)
    raw_count = str(data.get("count") or "").strip()
    count = int(raw_count) if raw_count.isdigit() else 0
    if not 1 <= count <= forms.MAX_COUNT:
        errors["count"] = gettext(ERROR_SALE_COUNT)
    try:
        day = records.day_of(data.get("day"), today)
    except records.RecordError as error:
        errors["day"] = error.message
        day = today
    try:
        price = records.money_of(data.get("price_total"))
    except records.RecordError as error:
        errors["price_total"] = error.message
        price = None
    if errors or item is None:
        return _refused(request, session, colony, "sale", errors)
    try:
        service.sell(
            session,
            colony,
            item,
            count,
            day=day,
            price_total=price,
            buyer=str(data.get("buyer") or "").strip()[:128] or None,
            note=str(data.get("note") or "").strip()[:500] or None,
            user=_user(request),
        )
    except service.SaleError as error:
        session.rollback()
        return _refused(
            request,
            session,
            colony,
            "sale",
            {"count": gettext(ERROR_SALE_STOCK) % {"count": error.available}},
        )
    session.commit()
    return _done(request, colony, "sold")


@router.post("/{colony_id}/harvest", name="feeders_harvest")
async def harvest(request: Request, session: SessionDep, colony_id: int) -> Response:
    """Write down animals taken out of the bin and into the stock."""
    colony = _colony_or_404(session, colony_id)
    data = await request.form()
    form = forms.parse_harvest_form(data, local_today())
    item = _size_of(session, colony, form.item_id) if form.item_id else None
    if item is None:
        form.errors.setdefault("item_id", gettext(forms.ERROR_UNKNOWN_SIZE))
    else:
        form.resolve_litres(item.per_litre)
    if not form.valid or item is None:
        return _refused(request, session, colony, "harvest", form.errors)

    service.record(
        session,
        colony,
        item,
        form.count,
        StockReason.HARVEST,
        ts=service.at_midday(form.day or local_today()),
        volume_ml=form.volume_ml,
        user=_user(request),
        note=form.note,
    )
    session.commit()
    _LOGGER.info("Recorded a harvest of %s in colony %s", form.count, colony.id)
    return _done(request, colony, "harvest")


@router.post("/{colony_id}/purchase", name="feeders_purchase")
async def purchase(request: Request, session: SessionDep, colony_id: int) -> Response:
    """Write down a batch that was bought."""
    colony = _colony_or_404(session, colony_id)
    data = await request.form()
    form = forms.parse_purchase_form(data, local_today())
    item = _size_of(session, colony, form.item_id) if form.item_id else None
    if item is None:
        form.errors.setdefault("item_id", gettext(forms.ERROR_UNKNOWN_SIZE))
    else:
        form.resolve_litres(item.per_litre)
    if not form.valid or item is None:
        return _refused(request, session, colony, "purchase", form.errors)

    service.record(
        session,
        colony,
        item,
        form.count,
        StockReason.PURCHASE,
        ts=service.at_midday(form.day or local_today()),
        unit_price=form.unit_price,
        price_total=form.price_total,
        volume_ml=form.volume_ml,
        supplier=form.supplier,
        user=_user(request),
        note=form.note,
    )
    session.commit()
    _LOGGER.info("Recorded a purchase of %s in colony %s", form.count, colony.id)
    return _done(request, colony, "purchase")


@router.post("/{colony_id}/sort", name="feeders_sort")
async def sort_mix(request: Request, session: SessionDep, colony_id: int) -> Response:
    """Move animals sorted out of the mixed box into the size they were sorted into."""
    colony = _colony_or_404(session, colony_id)
    feeder = session.get(FeederSpecies, colony.species_id)
    if feeder is None or feeder.kind is FeederKind.RODENT:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    data = await request.form()
    form = forms.parse_sort_form(data, local_today())
    items = service.items_of(session, feeder.id)
    mix = next((item for item in items if service.is_mix(item)), None)
    target = _size_of(session, colony, form.item_id) if form.item_id else None
    if mix is None:
        form.errors["item_id"] = gettext(forms.ERROR_NO_MIX)
    elif target is None:
        form.errors.setdefault("item_id", gettext(forms.ERROR_UNKNOWN_SIZE))
    elif service.is_mix(target):
        form.errors["item_id"] = gettext(forms.ERROR_SORT_INTO_MIX)
    else:
        # The volume is of what was sorted out, so it is the target's litre
        # that turns it into a count; the same count leaves the mix.
        form.resolve_litres(target.per_litre)
    if form.valid and mix is not None:
        stock = service.stock_of(session, feeder, items)
        held = next((size.quantity for size in stock.sizes if size.item.id == mix.id), 0)
        if form.count > held:
            form.errors["count"] = gettext(forms.ERROR_MIX_TOO_SMALL).format(count=max(held, 0))
    if not form.valid or mix is None or target is None:
        return _refused(request, session, colony, "sort", form.errors)

    service.sort_mix(
        session,
        colony,
        mix,
        target,
        form.count,
        ts=service.at_midday(form.day or local_today()),
        volume_ml=form.volume_ml,
        user=_user(request),
        note=form.note,
    )
    session.commit()
    _LOGGER.info(
        "Sorted %s out of the mix into item %s in colony %s", form.count, target.id, colony.id
    )
    return _done(request, colony, "sorted")


@router.post("/{colony_id}/loss", name="feeders_loss")
async def loss(request: Request, session: SessionDep, colony_id: int) -> Response:
    """Write down animals that died or were culled."""
    colony = _colony_or_404(session, colony_id)
    data = await request.form()
    form = forms.parse_loss_form(data, local_today())
    item = _size_of(session, colony, form.item_id) if form.item_id else None
    if item is None:
        form.errors.setdefault("item_id", gettext(forms.ERROR_UNKNOWN_SIZE))
    else:
        form.resolve_litres(item.per_litre)
    litter = _litter_of(session, colony, form.litter_id) if form.litter_id is not None else None
    if form.litter_id is not None and litter is None:
        form.errors["litter_id"] = gettext(forms.ERROR_UNKNOWN_LITTER)
    if not form.valid or item is None:
        return _refused(request, session, colony, "loss", form.errors)

    service.record(
        session,
        colony,
        item,
        -form.count,
        form.reason,
        litter=litter,
        ts=service.at_midday(form.day or local_today()),
        volume_ml=form.volume_ml,
        user=_user(request),
        note=form.note,
    )
    session.commit()
    _LOGGER.info("Recorded a loss of %s in colony %s", form.count, colony.id)
    return _done(request, colony, "loss")


@router.post("/{colony_id}/count", name="feeders_count")
async def count(request: Request, session: SessionDep, colony_id: int) -> Response:
    """Write the difference between a count and what the records say."""
    colony = _colony_or_404(session, colony_id)
    data = await request.form()
    today = local_today()
    form = forms.parse_count_form(data, today)
    item = _size_of(session, colony, form.item_id) if form.item_id else None
    if item is None:
        form.errors.setdefault("item_id", gettext(forms.ERROR_UNKNOWN_SIZE))
    else:
        form.resolve_litres(item.per_litre, allow_zero=True)
    litter = _litter_of(session, colony, form.litter_id) if form.litter_id is not None else None
    if form.litter_id is not None and litter is None:
        form.errors["litter_id"] = gettext(forms.ERROR_UNKNOWN_LITTER)
    if not form.valid or item is None:
        return _refused(request, session, colony, "count", form.errors)

    day = form.day or today
    user = _user(request)
    if litter is not None:
        movement = service.count_litter(
            session, colony, litter, item, form.count, today=day, user=user, note=form.note
        )
    else:
        movement = service.count_size(
            session, colony, item, form.count, today=day, user=user, note=form.note
        )
    session.commit()
    if movement is None:
        _LOGGER.info("A count of colony %s agreed with the records", colony.id)
        return _done(request, colony, "agreed")
    _LOGGER.info("A count of colony %s wrote a difference of %s", colony.id, movement.delta)
    return _done(request, colony, "count")


# --- Keeping the colony: chores and when they were done -----------------------


def _chore_of(session: Session, colony: Colony, chore_id: int) -> ColonyChore:
    chore = session.get(ColonyChore, chore_id)
    if chore is None or chore.colony_id != colony.id:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return chore


def _to_care(request: Request, colony: Colony, what: str) -> Response:
    return _corrected(request, colony, what, "care")


def _chore_refused(
    request: Request, session: Session, colony: Colony, error: care.ChoreError
) -> Response:
    session.rollback()
    return _refused(request, session, colony, "chore", {error.field: error.message})


@router.post("/{colony_id}/chores", name="feeders_chore_add")
async def chore_add(request: Request, session: SessionDep, colony_id: int) -> Response:
    """Give a colony a chore: what is done and how often."""
    colony = _colony_or_404(session, colony_id)
    form = await request.form()
    try:
        kind = care.kind_of(form.get("kind"))
        label = care.label_of(form.get("label"), kind)
        every = care.every_of(form.get("every_days"))
    except care.ChoreError as error:
        return _chore_refused(request, session, colony, error)
    care.add(session, colony, kind, label, every)
    session.commit()
    return _to_care(request, colony, "chore_saved")


@router.post("/{colony_id}/chores/usual", name="feeders_chore_usual")
async def chore_usual(request: Request, session: SessionDep, colony_id: int) -> Response:
    """Give a colony the chores its kind usually has."""
    colony = _colony_or_404(session, colony_id)
    care.add_usual(session, colony)
    session.commit()
    return _to_care(request, colony, "chore_saved")


@router.post("/{colony_id}/chores/{chore_id}/edit", name="feeders_chore_edit")
async def chore_edit(
    request: Request, session: SessionDep, colony_id: int, chore_id: int
) -> Response:
    """Change a chore's name or how often it is done."""
    colony = _colony_or_404(session, colony_id)
    chore = _chore_of(session, colony, chore_id)
    form = await request.form()
    try:
        label = care.label_of(form.get("label"), chore.kind)
        every = care.every_of(form.get("every_days"))
    except care.ChoreError as error:
        return _chore_refused(request, session, colony, error)
    care.update(chore, label, every)
    session.commit()
    return _to_care(request, colony, "chore_saved")


@router.post("/{colony_id}/chores/{chore_id}/delete", name="feeders_chore_delete")
async def chore_delete(
    request: Request, session: SessionDep, colony_id: int, chore_id: int
) -> Response:
    """Take a chore away with its log."""
    colony = _colony_or_404(session, colony_id)
    care.remove(session, _chore_of(session, colony, chore_id))
    session.commit()
    return _to_care(request, colony, "chore_removed")


@router.post("/{colony_id}/chores/{chore_id}/done", name="feeders_chore_done")
async def chore_done(
    request: Request, session: SessionDep, colony_id: int, chore_id: int
) -> Response:
    """Write down that a chore was done, now or when the form says."""
    colony = _colony_or_404(session, colony_id)
    chore = _chore_of(session, colony, chore_id)
    form = await request.form()
    try:
        when = event_service.moment_of(str(form.get("when") or ""))
    except event_service.EventError:
        session.rollback()
        return _refused(request, session, colony, "chore", {"when": gettext(ERROR_CHORE_WHEN)})
    care.done(session, chore, at=when, note=care.note_of(form.get("note")), user=_user(request))
    session.commit()
    if form.get("back") == "stock":
        target = request.url_for("feeders_stock").path
        return RedirectResponse(f"{target}?chore_done=1#care", status_code=HTTPStatus.SEE_OTHER)
    return _to_care(request, colony, "chore_done")


@router.post("/{colony_id}/chores/log/{line_id}/delete", name="feeders_chore_log_delete")
async def chore_log_delete(
    request: Request, session: SessionDep, colony_id: int, line_id: int
) -> Response:
    """Take back one time a chore was written down."""
    colony = _colony_or_404(session, colony_id)
    line = session.get(ColonyChoreLog, line_id)
    if line is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    _chore_of(session, colony, line.chore_id)
    care.remove_log(session, line)
    session.commit()
    return _to_care(request, colony, "chore_removed")
