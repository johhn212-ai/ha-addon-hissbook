"""Health cases on an animal's page: open, write down, medicate, close."""

from __future__ import annotations

from collections.abc import Callable
from http import HTTPStatus
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse, Response
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import health
from app.animals import get_animal
from app.db import get_db_session
from app.i18n import local_today
from app.models import Animal, HealthCase, Medication

router = APIRouter(prefix="/animals/{animal_id}/health", tags=["health"])

SessionDep = Annotated[Session, Depends(get_db_session)]


def _animal(session: Session, animal_id: int) -> Animal:
    animal = get_animal(session, animal_id)
    if animal is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return animal


def _case(session: Session, animal_id: int, case_id: int) -> HealthCase:
    case = session.get(HealthCase, case_id)
    if case is None or case.animal_id != animal_id:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return case


def _back(request: Request, animal_id: int, reason: str | None = None) -> Response:
    target = request.url_for("animals_detail", animal_id=animal_id).path
    query = f"?health={reason}" if reason else "?tab=health"
    return RedirectResponse(f"{target}{query}#cases", status_code=HTTPStatus.SEE_OTHER)


def _user(request: Request) -> str | None:
    return request.scope.get("state", {}).get("user") or None


async def _attempt(
    request: Request, session: Session, animal_id: int, write: Callable[[Any], object]
) -> Response:
    form = await request.form()
    try:
        write(form)
    except health.HealthError as error:
        session.rollback()
        return _back(request, animal_id, error.reason)
    session.commit()
    return _back(request, animal_id)


def _text(form: Any, name: str) -> str | None:  # noqa: ANN401
    return str(form.get(name) or "") or None


@router.post("", name="health_case_open")
async def open_case(request: Request, session: SessionDep, animal_id: int) -> Response:
    """Open a case for an animal."""
    animal = _animal(session, animal_id)
    return await _attempt(
        request,
        session,
        animal_id,
        lambda form: health.open_case(
            session,
            animal,
            title=_text(form, "title"),
            opened_on=_text(form, "opened_on"),
            note=_text(form, "note"),
            today=local_today(),
        ),
    )


@router.post("/{case_id}/entries", name="health_entry_add")
async def add_entry(
    request: Request, session: SessionDep, animal_id: int, case_id: int
) -> Response:
    """Write one step of a case."""
    case = _case(session, animal_id, case_id)
    return await _attempt(
        request,
        session,
        animal_id,
        lambda form: health.add_entry(
            session,
            case,
            kind=_text(form, "kind"),
            day=_text(form, "day"),
            text=_text(form, "text"),
            today=local_today(),
            user=_user(request),
        ),
    )


@router.post("/{case_id}/medication", name="health_medication_add")
async def add_medication(
    request: Request, session: SessionDep, animal_id: int, case_id: int
) -> Response:
    """Start a medication course in a case."""
    case = _case(session, animal_id, case_id)
    return await _attempt(
        request,
        session,
        animal_id,
        lambda form: health.add_medication(
            session,
            case,
            name=_text(form, "name"),
            dose=_text(form, "dose"),
            every_days=_text(form, "every_days"),
            first_on=_text(form, "first_on"),
            course_days=_text(form, "course_days"),
            today=local_today(),
        ),
    )


def _medication(session: Session, animal_id: int, case_id: int, medication_id: int) -> Medication:
    _case(session, animal_id, case_id)
    medication = session.get(Medication, medication_id)
    if medication is None or medication.case_id != case_id:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return medication


@router.post("/{case_id}/medication/{medication_id}/given", name="health_dose_given")
async def dose_given(
    request: Request, session: SessionDep, animal_id: int, case_id: int, medication_id: int
) -> Response:
    """Write down a dose given."""
    medication = _medication(session, animal_id, case_id, medication_id)
    return await _attempt(
        request,
        session,
        animal_id,
        lambda form: health.give(
            session, medication, day=_text(form, "day"), today=local_today(), user=_user(request)
        ),
    )


@router.post("/{case_id}/medication/{medication_id}/stop", name="health_medication_stop")
async def stop_medication(
    request: Request, session: SessionDep, animal_id: int, case_id: int, medication_id: int
) -> Response:
    """End a course early."""
    medication = _medication(session, animal_id, case_id, medication_id)
    return await _attempt(
        request,
        session,
        animal_id,
        lambda _form: health.stop(session, medication, today=local_today()),
    )


@router.post("/{case_id}/close", name="health_case_close")
async def close_case(
    request: Request, session: SessionDep, animal_id: int, case_id: int
) -> Response:
    """Close a case with its outcome."""
    case = _case(session, animal_id, case_id)
    return await _attempt(
        request,
        session,
        animal_id,
        lambda form: health.close_case(
            session,
            case,
            closed_on=_text(form, "closed_on"),
            outcome=_text(form, "outcome"),
            today=local_today(),
        ),
    )
