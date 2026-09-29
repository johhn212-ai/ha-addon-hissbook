"""Supplement cards: one page per kind of supplement a keeper buys.

The cards are listed on the food and supplements page of the catalogue; this
router carries each card, and the form that writes one down or changes it.
It is included before the catalogue router, whose `/{species_id}` would
otherwise be asked about `/catalogue/supplements/...` first.
"""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import supplement_cards as cards
from app.db import get_db_session
from app.enums import RecordSource, SpeciesGroup
from app.i18n import get_language
from app.models import SupplementProduct

router = APIRouter(prefix="/catalogue", tags=["catalogue"])

SessionDep = Annotated[Session, Depends(get_db_session)]

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _product_or_404(session: Session, product_id: int) -> SupplementProduct:
    found = session.get(SupplementProduct, product_id)
    if found is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return found


def _form_page(
    request: Request,
    form: cards.ProductForm,
    product: SupplementProduct | None,
    status: HTTPStatus = HTTPStatus.OK,
) -> Response:
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/product_form.html",
        context={
            "form": form,
            "product": product,
            "topics": cards.TOPICS,
            "groups": list(SpeciesGroup),
        },
        status_code=status,
    )


def _to_card(request: Request, product: SupplementProduct, flag: str) -> RedirectResponse:
    target = request.url_for("catalogue_product", product_id=product.id).path
    return RedirectResponse(f"{target}?{flag}=1", status_code=HTTPStatus.SEE_OTHER)


@router.get("/supplements/new", response_class=HTMLResponse, name="catalogue_product_new")
async def new_product(request: Request) -> Response:
    """Show the empty card form."""
    return _form_page(request, cards.ProductForm(), None)


@router.post("/supplements/new", name="catalogue_product_create")
async def create_product(request: Request, session: SessionDep) -> Response:
    """Write down a supplement card of the keeper's own."""
    form = cards.parse_form(await request.form())
    cards.code_taken(session, form, None)
    if not form.valid:
        return _form_page(request, form, None, HTTPStatus.BAD_REQUEST)
    product = SupplementProduct(code=form.code, name_i18n=form.name_i18n, source=RecordSource.OWN)
    cards.write(product, form, get_language())
    product.customised = False
    session.add(product)
    session.commit()
    _LOGGER.info("Wrote down the supplement card %s", product.code)
    return _to_card(request, product, "created")


@router.get("/supplements/{product_id}", response_class=HTMLResponse, name="catalogue_product")
async def product_card(request: Request, session: SessionDep, product_id: int) -> Response:
    """Show one supplement card and the species told to have it."""
    product = _product_or_404(session, product_id)
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/product.html",
        context={
            "card": cards.card_of(session, product),
            "language": get_language(),
            "created": request.query_params.get("created") == "1",
            "saved": request.query_params.get("saved") == "1",
        },
    )


@router.get(
    "/supplements/{product_id}/edit", response_class=HTMLResponse, name="catalogue_product_edit"
)
async def edit_product(request: Request, session: SessionDep, product_id: int) -> Response:
    """Show the card form filled in."""
    product = _product_or_404(session, product_id)
    return _form_page(request, cards.form_of(product, get_language()), product)


@router.post("/supplements/{product_id}/edit", name="catalogue_product_save")
async def save_product(request: Request, session: SessionDep, product_id: int) -> Response:
    """Save a change to a card. A shipped one keeps its code, as a species does."""
    product = _product_or_404(session, product_id)
    form = cards.parse_form(await request.form())
    if product.source is RecordSource.BUILTIN:
        form.code = product.code
        form.errors.pop("code", None)
    cards.code_taken(session, form, product)
    if not form.valid:
        return _form_page(request, form, product, HTTPStatus.BAD_REQUEST)
    cards.write(product, form, get_language())
    session.commit()
    _LOGGER.info("Saved the supplement card %s", product.code)
    return _to_card(request, product, "saved")


@router.post("/supplements/{product_id}/delete", name="catalogue_product_delete")
async def delete_product(request: Request, session: SessionDep, product_id: int) -> Response:
    """Take a supplement card away."""
    product = _product_or_404(session, product_id)
    cards.delete(session, product)
    session.commit()
    _LOGGER.info("Removed the supplement card %s", product_id)
    target = request.url_for("catalogue_food").path
    return RedirectResponse(
        f"{target}?removed_product=1#products", status_code=HTTPStatus.SEE_OTHER
    )
