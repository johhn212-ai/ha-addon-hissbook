"""The upkeep screen: what is due, and writing down that it was done."""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime
from http import HTTPStatus
from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import substrates
from app import upkeep as service
from app.db import get_db_session
from app.digits import is_whole
from app.enums import MaintenanceAction
from app.models import MaintenanceItem

router = APIRouter(prefix="/upkeep", tags=["upkeep"])

SessionDep = Annotated[Session, Depends(get_db_session)]

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

MAX_NOTE: Final[int] = 200
# A date typed in by hand is bounded, so a slipped year cannot put a tube's
# next change beyond a keeper's lifetime.
EARLIEST: Final[date] = date(2000, 1, 1)

REASON_DATE: Final[str] = "date"
REASON_ACTION: Final[str] = "action"


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _context(session: Session, **extra: Any) -> dict[str, Any]:  # noqa: ANN401
    today = datetime.now(UTC).date()
    entries = service.everything(session, today)
    return {
        "entries": entries,
        "overdue": [entry for entry in entries if entry.overdue],
        "soon": [entry for entry in entries if entry.soon],
        "actions": list(MaintenanceAction),
        "today": today,
        "soon_days": service.SOON_DAYS,
        "substrate_by_id": substrates.by_id(session),
        **extra,
    }


@router.get("", response_class=HTMLResponse, name="upkeep_list")
async def listing(request: Request, session: SessionDep) -> Response:
    """Show every part, soonest due first."""
    return _templates(request).TemplateResponse(
        request=request, name="upkeep/list.html", context=_context(session, failure=None)
    )


def _parsed_date(raw: Any, today: date) -> date | None:  # noqa: ANN401
    if not isinstance(raw, str) or not raw:
        return today
    try:
        chosen = date.fromisoformat(raw)
    except ValueError:
        return None
    if chosen < EARLIEST or chosen > today:
        return None
    return chosen


@router.post("/{item_id}", name="upkeep_record")
async def record(request: Request, session: SessionDep, item_id: int) -> Response:
    """Write down that something was done to a part."""
    item = session.get(MaintenanceItem, item_id)
    if item is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)

    data = await request.form()
    today = datetime.now(UTC).date()
    try:
        action = MaintenanceAction(data.get("action"))
    except ValueError:
        return _templates(request).TemplateResponse(
            request=request,
            name="upkeep/list.html",
            context=_context(session, failure=REASON_ACTION),
            status_code=HTTPStatus.BAD_REQUEST,
        )

    done_on = _parsed_date(data.get("done_on"), today)
    if done_on is None:
        return _templates(request).TemplateResponse(
            request=request,
            name="upkeep/list.html",
            context=_context(session, failure=REASON_DATE),
            status_code=HTTPStatus.BAD_REQUEST,
        )

    note = data.get("note")
    service.record(
        session,
        item,
        action,
        done_on,
        note[:MAX_NOTE] if isinstance(note, str) else None,
    )
    session.commit()
    _LOGGER.info("Recorded %s on maintenance item %s", action.value, item.id)

    back = data.get("back")
    if isinstance(back, str) and is_whole(back):
        target = request.url_for("housing_enclosure", enclosure_id=int(back)).path
    else:
        target = request.url_for("upkeep_list").path
    return RedirectResponse(f"{target}?upkeep=1", status_code=HTTPStatus.SEE_OTHER)
