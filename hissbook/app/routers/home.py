"""The overview at the root of the panel, and the health check beside it.

Both are plain module functions rather than closures inside ``create_app``.
FastAPI keeps every endpoint it has classified in a process wide cache keyed
by the function itself, so an endpoint defined inside ``create_app`` is a new
key for every application built and keeps that application's templates, with
every page compiled into them, for as long as the process lives. In the add-on
that is one application; in the tests it was one per test.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import __version__, overview, reminders, substrates, tag_listener, tags
from app.db import session_scope
from app.i18n import local_today
from app.models import Animal

router = APIRouter()


class HealthResponse(BaseModel):
    """Body returned by the health endpoint."""

    status: str
    version: str


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


@router.get("/health", response_model=HealthResponse, tags=["system"])
async def health() -> HealthResponse:
    """Report that the process is up; used by Docker and Home Assistant."""
    return HealthResponse(status="ok", version=__version__)


def _scanned(session: Session) -> dict[str, str] | None:
    """Return the tag scanned in the last few minutes, to offer at the top."""
    scan = tag_listener.latest.get()
    if scan is None:
        return None
    found = tags.resolve(session, scan.tag_id)
    if found is None:
        return None
    return {"tag_id": scan.tag_id, "name": found.name}


@router.get("/", response_class=HTMLResponse, name="index", include_in_schema=False)
async def index(request: Request) -> HTMLResponse:
    """Serve the overview: what needs doing, what is wrong, what is safe."""
    with session_scope() as session:
        view = overview.build(session)
        context = {
            "view": view,
            "pending_animals": {
                animal.id: animal
                for animal in session.scalars(
                    select(Animal).where(Animal.id.in_({e.animal_id for e in view.pending}))
                )
            },
            "fed_confirmed": bool(request.query_params.get("confirmed")),
            "scanned": _scanned(session),
            "fed": overview.just_fed(session, request.query_params.get("logged")),
            "fed_undone": bool(request.query_params.get("undone")),
            "fed_failure": request.query_params.get("reason")
            if request.query_params.get("failed")
            else None,
            "today": local_today(),
            "substrate_by_id": substrates.by_id(session),
            "own_due": reminders.own_due(session),
        }
    return _templates(request).TemplateResponse(request=request, name="index.html", context=context)
