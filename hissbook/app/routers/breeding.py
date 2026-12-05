"""Screens for the season: pairings, what was seen, eggs, and the hatch."""

from __future__ import annotations

from datetime import UTC, date, datetime
from http import HTTPStatus
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.datastructures import FormData
from starlette.exceptions import HTTPException

from app import animals as animal_service
from app import breeding as service
from app import media, wishlist
from app.db import get_db_session
from app.digits import is_whole
from app.enums import PairingEventType, PairingStatus, Sex
from app.genotype_issues import Issue, load_issues, parent_issues
from app.i18n import local_today
from app.lines import LineRules, LineWarning, load_rules, pairing_warnings
from app.models import Animal, Clutch, Enclosure, Pairing, PairingEvent, Species

router = APIRouter(prefix="/breeding", tags=["breeding"])

SessionDep = Annotated[Session, Depends(get_db_session)]


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _integer(form: FormData, key: str) -> int | None:
    raw = str(form.get(key) or "").strip()
    return int(raw) if is_whole(raw) else None


def _day(form: FormData, key: str) -> date | None:
    raw = str(form.get(key) or "").strip()
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def _decimal(form: FormData, key: str) -> float | None:
    raw = str(form.get(key) or "").strip().replace(",", ".")
    try:
        return float(raw)
    except ValueError:
        return None


def _animal(session: Session, animal_id: int | None) -> Animal | None:
    if animal_id is None:
        return None
    animal = session.get(Animal, animal_id)
    return animal if animal is not None and animal.deleted_at is None else None


def _living(session: Session, sex: Sex) -> list[Animal]:
    return list(
        session.scalars(
            select(Animal)
            .where(Animal.deleted_at.is_(None), Animal.sex == sex)
            .order_by(Animal.uid)
        )
    )


def _line_notes(session: Session, pairings: list[Pairing]) -> dict[int, list[LineWarning]]:
    """Return what the lines of each pairing's two animals give cause to say."""
    if not pairings:
        return {}
    ids = sorted({one for pairing in pairings for one in (pairing.male_id, pairing.female_id)})
    carried = animal_service.carried_genes(session, ids)
    rules: LineRules = load_rules(session)
    return {
        pairing.id: pairing_warnings(
            carried.get(pairing.female_id, []), carried.get(pairing.male_id, []), rules
        )
        for pairing in pairings
    }


def _parent_notes(session: Session, pairings: list[Pairing]) -> dict[int, list[tuple[Sex, Issue]]]:
    """Return what is reported about each pairing's parents, such as a female Desert."""
    if not pairings:
        return {}
    ids = sorted({one for pairing in pairings for one in (pairing.male_id, pairing.female_id)})
    carried = animal_service.carried_genes(session, ids)
    issues = load_issues(session)
    return {
        pairing.id: parent_issues(
            carried.get(pairing.female_id, []), carried.get(pairing.male_id, []), issues
        )
        for pairing in pairings
    }


def _back(request: Request, **params: object) -> RedirectResponse:
    target = request.url_for("breeding_season").path
    query = "&".join(f"{key}={value}" for key, value in params.items() if value not in (None, ""))
    return RedirectResponse(
        f"{target}?{query}" if query else target, status_code=HTTPStatus.SEE_OTHER
    )


@router.get("", response_class=HTMLResponse, name="breeding_season")
async def season(request: Request, session: SessionDep) -> Response:
    """Show this season: who is paired, what was seen, and what is incubating."""
    chosen = request.query_params.get("season") or service.season_of()
    pairings = list(
        session.scalars(select(Pairing).where(Pairing.season == chosen).order_by(Pairing.id))
    )
    seasons = sorted(
        set(session.scalars(select(Pairing.season))) | {service.season_of()},
        reverse=True,
    )
    animals = {
        animal.id: animal
        for animal in session.scalars(select(Animal).where(Animal.deleted_at.is_(None)))
    }
    clutches = list(session.scalars(select(Clutch).order_by(Clutch.laid_date.desc())))
    today = local_today()

    context = {
        "season": chosen,
        "seasons": seasons,
        "pairings": pairings,
        "line_notes": _line_notes(session, pairings),
        "parent_notes": _parent_notes(session, pairings),
        "animals": animals,
        "clutches": clutches,
        "countdowns": {clutch.id: service.countdown(clutch, today) for clutch in clutches},
        "incubating": service.incubating(session),
        "sires": _living(session, Sex.MALE),
        "dams": _living(session, Sex.FEMALE),
        "statuses": list(PairingStatus),
        "failed": request.query_params.get("failed"),
        "today": today,
    }
    return _templates(request).TemplateResponse(
        request=request, name="breeding/season.html", context=context
    )


@router.post("/pairings", name="breeding_pair")
async def pair(request: Request, session: SessionDep) -> Response:
    """Put a male and a female together for the season."""
    form = await request.form()
    male = _animal(session, _integer(form, "male_id"))
    female = _animal(session, _integer(form, "female_id"))
    chosen = str(form.get("season") or "").strip() or service.season_of()
    if male is None or female is None:
        return _back(request, season=chosen, failed="missing")
    try:
        created = service.create_pairing(
            session, male, female, season=chosen, note=str(form.get("note") or "")
        )
    except service.BreedingError as error:
        return _back(request, season=chosen, failed=error.reason)
    session.commit()
    in_doubt = any(item.is_warning for item in _line_notes(session, [created])[created.id])
    if in_doubt or _parent_notes(session, [created])[created.id]:
        # A pairing the lines or a parent put in doubt opens on what is in
        # doubt, because the season screen would bury it in a row of a table.
        return _to_pairing(request, created.id)
    return _back(request, season=chosen)


@router.get("/pairings/{pairing_id}", response_class=HTMLResponse, name="breeding_pairing")
async def pairing_detail(request: Request, session: SessionDep, pairing_id: int) -> Response:
    """Show one pairing with everything seen and everything laid."""
    pairing = session.get(Pairing, pairing_id)
    if pairing is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    clutches = list(
        session.scalars(
            select(Clutch).where(Clutch.pairing_id == pairing.id).order_by(Clutch.laid_date)
        )
    )
    today = local_today()
    context = {
        "pairing": pairing,
        "male": session.get(Animal, pairing.male_id),
        "female": session.get(Animal, pairing.female_id),
        "events": list(
            session.scalars(
                select(PairingEvent)
                .where(PairingEvent.pairing_id == pairing.id)
                .order_by(PairingEvent.ts.desc())
            )
        ),
        "clutches": clutches,
        "countdowns": {clutch.id: service.countdown(clutch, today) for clutch in clutches},
        "kinds": list(PairingEventType),
        "statuses": list(PairingStatus),
        "incubators": list(session.scalars(select(Enclosure).order_by(Enclosure.name))),
        "line_notes": _line_notes(session, [pairing])[pairing.id],
        "parent_notes": _parent_notes(session, [pairing])[pairing.id],
        "holdbacks": wishlist.holdbacks_for(session, pairing.id),
        "failed": request.query_params.get("failed"),
        "today": today,
    }
    return _templates(request).TemplateResponse(
        request=request, name="breeding/pairing.html", context=context
    )


def _to_pairing(request: Request, pairing_id: int, **params: object) -> RedirectResponse:
    target = request.url_for("breeding_pairing", pairing_id=pairing_id).path
    query = "&".join(f"{key}={value}" for key, value in params.items() if value not in (None, ""))
    return RedirectResponse(
        f"{target}?{query}" if query else target, status_code=HTTPStatus.SEE_OTHER
    )


@router.post("/pairings/{pairing_id}/events", name="breeding_milestone")
async def milestone(request: Request, session: SessionDep, pairing_id: int) -> Response:
    """Note something seen: an introduction, a lock, ovulation, a pre-lay shed."""
    pairing = session.get(Pairing, pairing_id)
    if pairing is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    form = await request.form()
    try:
        kind = PairingEventType(str(form.get("type") or ""))
    except ValueError:
        return _to_pairing(request, pairing_id, failed="kind")
    when = _day(form, "on")
    service.record_pairing_event(
        session,
        pairing,
        kind,
        when=datetime.combine(when, datetime.min.time(), tzinfo=UTC) if when else None,
        note=str(form.get("note") or ""),
    )
    session.commit()
    return _to_pairing(request, pairing_id)


@router.post("/pairings/{pairing_id}/status", name="breeding_status")
async def set_status(request: Request, session: SessionDep, pairing_id: int) -> Response:
    """Mark the pairing as done or failed."""
    pairing = session.get(Pairing, pairing_id)
    if pairing is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    form = await request.form()
    try:
        pairing.status = PairingStatus(str(form.get("status") or ""))
    except ValueError:
        return _to_pairing(request, pairing_id, failed="status")
    session.commit()
    return _to_pairing(request, pairing_id)


@router.post("/pairings/{pairing_id}/clutches", name="breeding_clutch")
async def add_clutch(request: Request, session: SessionDep, pairing_id: int) -> Response:
    """Record the eggs a female laid from this pairing."""
    pairing = session.get(Pairing, pairing_id)
    if pairing is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    female = session.get(Animal, pairing.female_id)
    if female is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    form = await request.form()
    laid = _day(form, "laid_date")
    if laid is None:
        return _to_pairing(request, pairing_id, failed="laid_date")
    try:
        service.create_clutch(
            session,
            female,
            laid_date=laid,
            eggs_total=_integer(form, "eggs_total") or 0,
            eggs_fertile=_integer(form, "eggs_fertile") or 0,
            eggs_slug=_integer(form, "eggs_slug") or 0,
            pairing=pairing,
            incubator_id=_integer(form, "incubator_id"),
            incubation_temp_c=_decimal(form, "incubation_temp_c"),
            note=str(form.get("note") or ""),
        )
    except service.BreedingError as error:
        return _to_pairing(request, pairing_id, failed=error.reason)
    session.commit()
    return _to_pairing(request, pairing_id)


@router.get("/clutches/{clutch_id}", response_class=HTMLResponse, name="breeding_clutch_detail")
async def clutch_detail(request: Request, session: SessionDep, clutch_id: int) -> Response:
    """Show one clutch, its countdown and what has already hatched from it."""
    clutch = session.get(Clutch, clutch_id)
    if clutch is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    female = session.get(Animal, clutch.female_id)
    pairing = session.get(Pairing, clutch.pairing_id) if clutch.pairing_id else None
    today = local_today()
    context = {
        "clutch": clutch,
        "female": female,
        "male": session.get(Animal, pairing.male_id) if pairing else None,
        "pairing": pairing,
        "species": session.get(Species, female.species_id) if female else None,
        "incubator": session.get(Enclosure, clutch.incubator_id) if clutch.incubator_id else None,
        "countdown": service.countdown(clutch, today),
        "hatchlings": list(
            session.scalars(
                select(Animal).where(Animal.clutch_id == clutch.id).order_by(Animal.uid)
            )
        ),
        "remaining": service.still_to_hatch(session, clutch),
        "removals": service.removals(session, clutch.id),
        "removal_reasons": service.REMOVAL_REASONS,
        "photos": media.clutch_photos(session, clutch.id) if media.share_ready() else [],
        "share_ready": media.share_ready(),
        "failed": request.query_params.get("failed"),
        "today": today,
    }
    return _templates(request).TemplateResponse(
        request=request, name="breeding/clutch.html", context=context
    )


@router.post("/clutches/{clutch_id}/removals", name="breeding_egg_removal")
async def remove_eggs(request: Request, session: SessionDep, clutch_id: int) -> Response:
    """Write down eggs taken out of a clutch."""
    clutch = session.get(Clutch, clutch_id)
    if clutch is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    form = await request.form()
    target = request.url_for("breeding_clutch_detail", clutch_id=clutch_id).path
    try:
        service.remove_eggs(
            session,
            clutch,
            count=_integer(form, "count") or 0,
            reason=str(form.get("reason") or ""),
            removed_on=_day(form, "removed_on") or local_today(),
            note=str(form.get("note") or "") or None,
        )
    except service.BreedingError as error:
        session.rollback()
        return RedirectResponse(f"{target}?failed={error.reason}", status_code=HTTPStatus.SEE_OTHER)
    session.commit()
    return RedirectResponse(target, status_code=HTTPStatus.SEE_OTHER)


@router.post("/clutches/{clutch_id}/hatch", name="breeding_hatch")
async def hatch_clutch(request: Request, session: SessionDep, clutch_id: int) -> Response:
    """Create the hatchlings, with their parents and their clutch."""
    clutch = session.get(Clutch, clutch_id)
    if clutch is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    form = await request.form()
    target = request.url_for("breeding_clutch_detail", clutch_id=clutch_id).path
    try:
        service.hatch(
            session,
            clutch,
            count=_integer(form, "count") or 0,
            hatched_on=_day(form, "hatched_on"),
        )
    except service.BreedingError as error:
        session.rollback()
        return RedirectResponse(f"{target}?failed={error.reason}", status_code=HTTPStatus.SEE_OTHER)
    session.commit()
    return RedirectResponse(f"{target}?hatched=1", status_code=HTTPStatus.SEE_OTHER)
