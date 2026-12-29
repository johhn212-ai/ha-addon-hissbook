"""The quick log and the timeline: what happened, written in one tap.

Everything here is a form post from a phone held in one hand. The buttons are
the five things a keeper does standing in front of a rack — fed, refused, shed,
weighed, a note — and every one of them lands back on the animal's page with
the record it just made and a way to take it back.
"""

from __future__ import annotations

from http import HTTPStatus
from typing import Annotated, Any, Final
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.orm import Session
from starlette.datastructures import FormData
from starlette.exceptions import HTTPException

from app import diet, feeding, home_care, tags
from app import events as service
from app.db import get_db_session
from app.digits import is_whole
from app.enums import EventType
from app.models import Animal, Enclosure, Event, Species

router = APIRouter(tags=["events"])

SessionDep = Annotated[Session, Depends(get_db_session)]

TIMELINE_PAGE: int = 60


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _animal(session: Session, animal_id: int) -> Animal:
    animal = session.get(Animal, animal_id)
    if animal is None or animal.deleted_at is not None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return animal


def _payload_from(kind: EventType, form: FormData) -> dict[str, Any]:
    """Pick out of the form only what this kind of event carries."""
    payload: dict[str, Any] = {}
    for name in service.PAYLOADS[kind].model_fields:
        if name in service.LISTS:
            values = [value for value in form.getlist(name) if value]
            if values:
                payload[name] = values
        elif form.get(name) is not None:
            payload[name] = form.get(name)
    return payload


def _query(params: dict[str, str | int]) -> str:
    return "&".join(
        f"{key}={quote(str(value), safe='')}" for key, value in params.items() if value != ""
    )


def _back_to(
    request: Request, form: FormData, animal_id: int, **params: str | int
) -> RedirectResponse:
    """Go back to where the tap was made: the page of a scanned label, or the card."""
    tag_id = tags.parse(str(form.get("tag") or ""))
    if tag_id is not None:
        target = request.url_for("tag_actions", tag_id=tag_id).path
    else:
        target = request.url_for("animals_detail", animal_id=animal_id).path
    query = _query(params)
    return RedirectResponse(
        f"{target}?{query}" if query else target, status_code=HTTPStatus.SEE_OTHER
    )


def _back_from_place(
    request: Request, form: FormData, enclosure_id: int | None, **params: str | int
) -> RedirectResponse:
    """Go back from something done to a place: to the label, to the animal, or to the place."""
    raw = str(form.get("animal") or "")
    if tags.parse(str(form.get("tag") or "")) is not None or is_whole(raw):
        return _back_to(request, form, int(raw) if is_whole(raw) else 0, **params)
    if enclosure_id is None:
        return RedirectResponse(
            request.url_for("housing_list").path, status_code=HTTPStatus.SEE_OTHER
        )
    target = request.url_for("housing_enclosure", enclosure_id=enclosure_id).path
    query = _query(params)
    return RedirectResponse(
        f"{target}?{query}#home" if query else f"{target}#home", status_code=HTTPStatus.SEE_OTHER
    )


BACK_OVERVIEW: Final[str] = "overview"


def _to_overview(request: Request, **params: str | int) -> RedirectResponse:
    """Go back to the overview's feeding list, for a keeper feeding a round."""
    target = request.url_for("index").path
    query = "&".join(f"{key}={value}" for key, value in params.items() if value != "")
    return RedirectResponse(
        f"{target}?{query}#feed" if query else f"{target}#feed",
        status_code=HTTPStatus.SEE_OTHER,
    )


def _doubt_about(session: Session, animal_id: int, grams: Any) -> service.Doubt | None:  # noqa: ANN401
    """Return the doubt about a weight typed into the quick log, if there is one."""
    try:
        weight = int(str(grams))
    except (TypeError, ValueError):
        # Not a number at all; the payload check is what answers that.
        return None
    return service.doubtful_weight(session, animal_id, weight)


@router.post("/animals/{animal_id}/events", name="events_log")
async def log_event(request: Request, session: SessionDep, animal_id: int) -> Response:
    """Write one event about one animal and go back to its page."""
    animal = _animal(session, animal_id)
    form = await request.form()
    raw_type = str(form.get("type") or "")
    try:
        kind = EventType(raw_type)
    except ValueError as error:
        raise HTTPException(status_code=HTTPStatus.BAD_REQUEST) from error

    payload = _payload_from(kind, form)
    # Written afterwards: the feed of Saturday typed in on Monday. Empty is now.
    raw_when = str(form.get("when") or "")
    try:
        when = service.moment_of(raw_when)
    except service.EventError as error:
        return _back_to(request, form, animal_id, failed=kind.value, reason=error.reason)
    if kind is EventType.WEIGHT and form.get("confirm") != "1":
        # A weight far from the last one is a typed digit until the keeper
        # standing at the scale says otherwise. Asked once, and only once.
        doubt = _doubt_about(session, animal.id, payload.get("grams"))
        if doubt is not None:
            return _back_to(
                request,
                form,
                animal_id,
                check=doubt.grams,
                was=doubt.last_grams,
                ago=doubt.days,
                when=raw_when if when is not None else "",
            )

    # A round of feeding is done from the overview's list, one tap per animal;
    # sending the keeper to each animal's page would end the round at the first.
    round_trip = kind is EventType.FEED and form.get("back") == BACK_OVERVIEW
    note = str(form.get("note") or "") or None
    user = request.scope.get("state", {}).get("user") or None
    species = session.get(Species, animal.species_id)
    try:
        if kind is EventType.FEED and species is not None:
            event = feeding.feed(
                session,
                animal,
                species,
                payload,
                source=str(form.get("feeder") or "") or None,
                note=note,
                user=user,
                now=when,
            )
        else:
            event = service.record(
                session, kind, animal=animal, payload=payload, note=note, user=user, ts=when
            )
    except service.EventError as error:
        session.rollback()
        if round_trip:
            return _to_overview(request, failed=animal_id, reason=error.reason)
        return _back_to(request, form, animal_id, failed=kind.value, reason=error.reason)

    session.commit()
    if round_trip:
        return _to_overview(request, logged=event.id)
    return _back_to(request, form, animal_id, logged=event.id, dated=1 if when is not None else "")


@router.post("/events/{event_id}/undo", name="events_undo")
async def undo_event(request: Request, session: SessionDep, event_id: int) -> Response:
    """Take back a record made moments ago."""
    event = session.get(Event, event_id)
    if event is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    animal_id = event.animal_id
    enclosure_id = event.enclosure_id
    form = await request.form()
    round_trip = form.get("back") == BACK_OVERVIEW and animal_id is not None
    try:
        service.undo(session, event)
    except service.EventError as error:
        session.rollback()
        if animal_id is None:
            return _back_from_place(request, form, enclosure_id, reason=error.reason)
        if round_trip:
            return _to_overview(request, failed=animal_id, reason=error.reason)
        return _back_to(request, form, animal_id, reason=error.reason)
    session.commit()
    if round_trip:
        return _to_overview(request, undone=1)
    if animal_id is None:
        return _back_from_place(request, form, enclosure_id, undone=1)
    return _back_to(request, form, animal_id, undone=1)


@router.post("/events/{event_id}/delete", name="events_delete")
async def delete_event(request: Request, session: SessionDep, event_id: int) -> Response:
    """Remove a record from the timeline, whenever it was made.

    A keeper who finds a weighing typed a digit wrong a week ago must be able
    to take it out; a history nobody can correct stops being used.
    """
    event = session.get(Event, event_id)
    if event is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    animal_id = event.animal_id
    enclosure_id = event.enclosure_id
    form = await request.form()
    service.remove(session, event)
    session.commit()
    if animal_id is None:
        return _back_from_place(request, form, enclosure_id, undone=1)
    if tags.parse(str(form.get("tag") or "")) is not None:
        return _back_to(request, form, animal_id, undone=1)
    return RedirectResponse(
        request.url_for("events_timeline", animal_id=animal_id).path,
        status_code=HTTPStatus.SEE_OTHER,
    )


@router.post("/events/{event_id}/put-back", name="events_put_back")
async def put_back(request: Request, session: SessionDep, event_id: int) -> Response:
    """Write refused live prey back into the box it was taken out of."""
    event = session.get(Event, event_id)
    if event is None or event.animal_id is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    animal_id = event.animal_id
    form = await request.form()
    try:
        feeding.put_back(session, event, user=request.scope.get("state", {}).get("user") or None)
    except service.EventError as error:
        session.rollback()
        return _back_to(request, form, animal_id, reason=error.reason)
    session.commit()
    if form.get("back") == "timeline":
        return RedirectResponse(
            request.url_for("events_timeline", animal_id=animal_id).path,
            status_code=HTTPStatus.SEE_OTHER,
        )
    return _back_to(request, form, animal_id)


@router.post("/events/{event_id}/confirm", name="events_confirm")
async def confirm_feed(request: Request, session: SessionDep, event_id: int) -> Response:
    """Settle a feed that was offered: taken, refused or partly eaten."""
    event = session.get(Event, event_id)
    if event is None or event.animal_id is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    animal_id = event.animal_id
    form = await request.form()
    round_trip = form.get("back") == BACK_OVERVIEW
    try:
        feeding.confirm(
            session,
            event,
            str(form.get("outcome") or ""),
            eaten=str(form.get("eaten") or "") or None,
            give_back=form.get("give_back") == "1",
            user=request.scope.get("state", {}).get("user") or None,
        )
    except service.EventError as error:
        session.rollback()
        if round_trip:
            return _to_overview(request, failed=animal_id, reason=error.reason)
        return _back_to(request, form, animal_id, failed="feed", reason=error.reason)
    session.commit()
    if round_trip:
        return _to_overview(request, confirmed=event.id)
    return _back_to(request, form, animal_id, confirmed=event.id)


@router.get("/animals/{animal_id}/events", response_class=HTMLResponse, name="events_timeline")
async def timeline(request: Request, session: SessionDep, animal_id: int) -> Response:
    """Show everything recorded about one animal, newest first."""
    animal = _animal(session, animal_id)
    species = session.get(Species, animal.species_id)
    kinds: set[EventType] = set()
    raw = request.query_params.getlist("type")
    for value in raw:
        try:
            kinds.add(EventType(value))
        except ValueError:
            continue

    entries = list(session.scalars(service.timeline(animal.id, kinds).limit(TIMELINE_PAGE)))
    # A tortoise is not offered a filter for sheds it cannot have.
    offered = [
        kind
        for kind in EventType
        if kind not in service.HOME_EVENTS
        and (kind is not EventType.SHED or species is None or species.sheds)
    ]
    context = {
        "animal": animal,
        "species": species,
        "entries": entries,
        "feeders_named": diet.feeders_named(session, entries),
        "returnable": feeding.returnable(session, entries),
        "put_back": feeding.put_back_ids(session, entries),
        "kinds": offered,
        "selected": {kind.value for kind in kinds},
        "shown": len(entries),
        "page_size": TIMELINE_PAGE,
    }
    return _templates(request).TemplateResponse(
        request=request, name="events/timeline.html", context=context
    )


@router.post("/enclosures/{enclosure_id}/events", name="events_log_place")
async def log_place_event(request: Request, session: SessionDep, enclosure_id: int) -> Response:
    """Write one event about a place: a UVB tube changed, a note."""
    enclosure = session.get(Enclosure, enclosure_id)
    if enclosure is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    form = await request.form()
    try:
        kind = EventType(str(form.get("type") or ""))
    except ValueError as error:
        raise HTTPException(status_code=HTTPStatus.BAD_REQUEST) from error
    if kind not in service.PLACE_EVENTS:
        raise HTTPException(status_code=HTTPStatus.BAD_REQUEST)

    user = request.scope.get("state", {}).get("user") or None
    note = str(form.get("note") or "") or None
    payload = _payload_from(kind, form)
    try:
        when = service.moment_of(str(form.get("when") or ""))
        if kind in service.HOME_EVENTS:
            event = home_care.record(
                session, enclosure, kind, payload, note=note, user=user, ts=when
            )
        else:
            event = service.record(
                session, kind, enclosure=enclosure, payload=payload, note=note, user=user, ts=when
            )
    except service.EventError as error:
        session.rollback()
        return _back_from_place(request, form, enclosure_id, failed=kind.value, reason=error.reason)
    session.commit()
    return _back_from_place(
        request, form, enclosure_id, logged=event.id, dated=1 if when is not None else ""
    )
