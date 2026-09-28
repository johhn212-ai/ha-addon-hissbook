"""The reminders screen: what is due, what the keeper wrote, and a test message."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import notify
from app import reminders as service
from app.db import get_db_session
from app.i18n import get_timezone, gettext
from app.models import Animal, Reminder
from app.overview import NOT_FED

router = APIRouter(prefix="/reminders", tags=["reminders"])

SessionDep = Annotated[Session, Depends(get_db_session)]

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

# What a test notification came to, carried to the screen in the address.
TEST_RESULTS: Final[frozenset[str]] = frozenset(
    {
        "ok",
        notify.REASON_OFF,
        notify.REASON_BAD_NAME,
        notify.REASON_NO_TOKEN,
        notify.REASON_FAILED,
    }
)


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _animals(session: Session) -> list[Animal]:
    return [
        animal
        for animal in session.scalars(
            select(Animal).where(Animal.deleted_at.is_(None)).order_by(Animal.uid)
        )
        if animal.status not in NOT_FED
    ]


def _context(
    session: Session,
    form: service.ReminderForm | None = None,
    **extra: Any,  # noqa: ANN401 - whatever the page is told on top
) -> dict[str, Any]:
    now = datetime.now(UTC)
    upcoming = service.upcoming(session, now)
    later = service.later(session, now)
    animal_ids = {reminder.animal_id for reminder in [*upcoming, *later] if reminder.animal_id}
    return {
        "groups": service.grouped(service.gather(session, now)),
        "upcoming": upcoming,
        "later": later,
        "now": now,
        "animals": _animals(session),
        "animal_by_id": {
            animal.id: animal
            for animal in session.scalars(select(Animal).where(Animal.id.in_(animal_ids)))
        },
        "form": form or service.form_of(),
        "today": now.astimezone(get_timezone()).date(),
        "service": notify.service_name(),
        "service_ok": notify.configured(),
        **extra,
    }


def _page(
    request: Request,
    session: Session,
    status: int = HTTPStatus.OK,
    **extra: Any,  # noqa: ANN401 - passed on to the context as it is
) -> Response:
    return _templates(request).TemplateResponse(
        request=request,
        name="reminders/list.html",
        context=_context(session, **extra),
        status_code=status,
    )


@router.get("", response_class=HTMLResponse, name="reminders_list")
async def listing(request: Request, session: SessionDep) -> Response:
    """Show what is due, what the keeper wrote, and the form for another."""
    test = request.query_params.get("test")
    return _page(
        request,
        session,
        test=test if test in TEST_RESULTS else None,
        saved=bool(request.query_params.get("saved")),
    )


@router.post("", name="reminders_create")
async def create(request: Request, session: SessionDep) -> Response:
    """Store a reminder the keeper wrote."""
    data = await request.form()
    raw = {key: value for key, value in data.items() if isinstance(value, str)}
    today = datetime.now(UTC).astimezone(get_timezone()).date()
    form, reminder = service.parse_form(session, raw, today)
    if reminder is None:
        return _page(request, session, HTTPStatus.UNPROCESSABLE_ENTITY, form=form, test=None)
    session.add(reminder)
    session.commit()
    _LOGGER.info("Added reminder %s", reminder.id)
    target = request.url_for("reminders_list").path
    return RedirectResponse(f"{target}?saved=1", status_code=HTTPStatus.SEE_OTHER)


def _reminder(session: Session, reminder_id: int) -> Reminder:
    reminder = session.get(Reminder, reminder_id)
    if reminder is None or reminder.done_at is not None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return reminder


@router.post("/{reminder_id}/done", name="reminders_done")
async def done(request: Request, session: SessionDep, reminder_id: int) -> Response:
    """Tick a reminder off; a repeating one moves on to its next turn."""
    service.complete(_reminder(session, reminder_id))
    session.commit()
    data = await request.form()
    back = "index" if data.get("back") == "overview" else "reminders_list"
    return RedirectResponse(request.url_for(back).path, status_code=HTTPStatus.SEE_OTHER)


@router.post("/{reminder_id}/delete", name="reminders_delete")
async def remove(request: Request, session: SessionDep, reminder_id: int) -> Response:
    """Take a reminder away altogether."""
    session.delete(_reminder(session, reminder_id))
    session.commit()
    return RedirectResponse(
        request.url_for("reminders_list").path, status_code=HTTPStatus.SEE_OTHER
    )


@router.post("/test", name="reminders_test")
async def test(request: Request) -> Response:
    """Send one notification now, so the keeper can see the service works."""
    # Sent from a thread: Home Assistant may take its five seconds, and no
    # other screen should wait for them.
    result = await asyncio.to_thread(
        notify.send,
        gettext("HerpKeeper reminders"),
        gettext("A test notification. If you can read this, reminders will reach you."),
    )
    outcome = "ok" if result.ok else (result.reason or notify.REASON_FAILED)
    target = request.url_for("reminders_list").path
    return RedirectResponse(f"{target}?test={outcome}", status_code=HTTPStatus.SEE_OTHER)
