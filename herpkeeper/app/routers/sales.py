"""Selling one animal from its card, and printing its certificate."""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Annotated, Final
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse, Response
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import animals as service
from app import branding, certificate, pedigree, sales
from app.db import get_db_session
from app.i18n import gettext
from app.models import Animal, Species
from app.morphs import compose_morph_name, load_naming
from app.settings import get_settings

router = APIRouter(prefix="/animals/{animal_id}/sale", tags=["sales"])

SessionDep = Annotated[Session, Depends(get_db_session)]

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)


def _animal(session: Session, animal_id: int) -> Animal:
    animal = service.get_animal(session, animal_id)
    if animal is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return animal


def _back(request: Request, animal_id: int, **params: str) -> RedirectResponse:
    target = request.url_for("animals_detail", animal_id=animal_id).path
    query = "&".join(f"{key}={quote(value)}" for key, value in params.items())
    return RedirectResponse(
        f"{target}?{query}#sale" if query else f"{target}#sale", status_code=HTTPStatus.SEE_OTHER
    )


async def _step(request: Request, session: Session, animal_id: int, name: str) -> Response:
    animal = _animal(session, animal_id)
    form = await request.form()
    try:
        if name == "offer":
            sales.offer(session, animal, form)
        elif name == "withdraw":
            sales.withdraw(session, animal)
        elif name == "reserve":
            sales.reserve(session, animal, form)
        elif name == "release":
            sales.release(session, animal)
        elif name == "sell":
            sales.sell(session, animal, form)
        else:
            sales.anonymise(session, animal)
    except sales.SaleError as error:
        session.rollback()
        return _back(request, animal_id, sale_error=error.reason)
    session.commit()
    _LOGGER.info("Sale step %s for %s", name, animal.uid)
    return _back(request, animal_id, sale_done=name)


@router.post("/offer", name="sale_offer")
async def offer(request: Request, session: SessionDep, animal_id: int) -> Response:
    """Put the animal up for sale, or change the offer."""
    return await _step(request, session, animal_id, "offer")


@router.post("/withdraw", name="sale_withdraw")
async def withdraw(request: Request, session: SessionDep, animal_id: int) -> Response:
    """Take the animal off sale."""
    return await _step(request, session, animal_id, "withdraw")


@router.post("/reserve", name="sale_reserve")
async def reserve(request: Request, session: SessionDep, animal_id: int) -> Response:
    """Hold the animal for a buyer."""
    return await _step(request, session, animal_id, "reserve")


@router.post("/release", name="sale_release")
async def release(request: Request, session: SessionDep, animal_id: int) -> Response:
    """Let a reservation go."""
    return await _step(request, session, animal_id, "release")


@router.post("/sell", name="sale_sell")
async def sell(request: Request, session: SessionDep, animal_id: int) -> Response:
    """Close the sale."""
    return await _step(request, session, animal_id, "sell")


@router.post("/anonymise", name="sale_anonymise")
async def anonymise(request: Request, session: SessionDep, animal_id: int) -> Response:
    """Forget the buyer of a sold animal."""
    return await _step(request, session, animal_id, "anonymise")


@router.get("/certificate.pdf", name="sale_certificate")
async def certificate_pdf(request: Request, session: SessionDep, animal_id: int) -> Response:
    """Print the certificate of origin and genetics."""
    animal = _animal(session, animal_id)
    species = session.get(Species, animal.species_id)
    if species is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    carried = service.carried_genes(session, [animal.id])[animal.id]
    naming = load_naming(session)
    data = certificate.CertificateData(
        animal=animal,
        species=species,
        morph=compose_morph_name(carried, naming),
        carried=carried,
        lineage=pedigree.of(session, animal),
        breeder=branding.brand_of(session).name.strip() or get_settings().breeder_name.strip(),
        issued=sales.local_today(),
        brand=branding.brand_of(session),
    )
    try:
        document = certificate.render(data)
    except certificate.CertificateError:
        _LOGGER.exception("Could not set the certificate of %s", animal.uid)
        return request.app.state.templates.TemplateResponse(
            request=request,
            name="error.html",
            context={
                "status": HTTPStatus.SERVICE_UNAVAILABLE.value,
                "message": gettext(
                    "The certificate cannot be printed: its typeface is missing from the add-on."
                ),
            },
            status_code=HTTPStatus.SERVICE_UNAVAILABLE,
        )
    name = f"{animal.uid}-certificate.pdf"
    return Response(
        content=document,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{name}"'},
    )
