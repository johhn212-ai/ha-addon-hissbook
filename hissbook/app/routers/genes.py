"""The genes of the catalogue: a list per species, a card per gene and the picker's suggestions.

Mounted before the catalogue's router: `/catalogue/{species_id}` would
otherwise take `/catalogue/genes` for a species and refuse it for not being a
number.
"""

from __future__ import annotations

from http import HTTPStatus
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import gene_cards
from app.db import get_db_session
from app.models import Gene, Species

router = APIRouter(prefix="/catalogue", tags=["genes"])

SessionDep = Annotated[Session, Depends(get_db_session)]
QueryText = Annotated[str, Query(max_length=gene_cards.MAX_QUERY)]


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _species_or_404(session: Session, species_id: int) -> Species:
    found = session.get(Species, species_id)
    if found is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return found


@router.get("/genes", response_class=HTMLResponse, name="catalogue_genes")
async def genes_overview(request: Request, session: SessionDep) -> Response:
    """Show the species that have genes, each with how many and how many of yours carry one."""
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/genes.html",
        context={"entries": gene_cards.species_with_genes(session)},
    )


@router.get("/genes/{gene_id}", response_class=HTMLResponse, name="catalogue_gene")
async def gene_card(request: Request, session: SessionDep, gene_id: int) -> Response:
    """Show everything the add-on knows about one gene."""
    gene = session.get(Gene, gene_id)
    if gene is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/gene.html",
        context={"card": gene_cards.card_of(session, gene)},
    )


@router.get("/{species_id}/genes", response_class=HTMLResponse, name="catalogue_species_genes")
async def species_genes(
    request: Request, session: SessionDep, species_id: int, q: QueryText = ""
) -> Response:
    """List the genes of one species, found by name, abbreviation, line or alias."""
    species = _species_or_404(session, species_id)
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/species_genes.html",
        context={
            "species": species,
            "rows": gene_cards.gene_rows(session, species, q),
            "query": q.strip(),
        },
    )


@router.get(
    "/{species_id}/genes/suggest", response_class=HTMLResponse, name="catalogue_gene_suggest"
)
async def suggest_genes(
    request: Request, session: SessionDep, species_id: int, q: QueryText = ""
) -> Response:
    """Return the picker's suggestions for what was typed, as a fragment of the form."""
    species = _species_or_404(session, species_id)
    return _templates(request).TemplateResponse(
        request=request,
        name="partials/gene_suggestions.html",
        context={
            "suggestions": gene_cards.suggest(session, species.id, q),
            "query": q.strip(),
        },
    )
