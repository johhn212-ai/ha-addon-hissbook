"""The calculator: pick a male and a female, see what the pairing can make."""

from __future__ import annotations

from http import HTTPStatus
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import animals as animal_service
from app.db import get_db_session
from app.digits import is_whole
from app.enums import GenotypeIssue, Sex
from app.genetics import Outcome, TooManyOutcomesError, cross_animals, line_bred
from app.genotype_issues import (
    Issue,
    IssueShare,
    by_kind,
    clutch_issues,
    issues_for,
    load_issues,
    parent_issues,
)
from app.lines import LineWarning, load_rules, pairing_warnings
from app.models import Animal, Species

router = APIRouter(prefix="/genetics", tags=["genetics"])

SessionDep = Annotated[Session, Depends(get_db_session)]


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _chosen(request: Request, key: str) -> int | None:
    raw = request.query_params.get(key)
    return int(raw) if raw and is_whole(raw) else None


def _living(session: Session, sex: Sex, species_id: int | None = None) -> list[Animal]:
    statement = select(Animal).where(Animal.deleted_at.is_(None), Animal.sex == sex)
    if species_id is not None:
        statement = statement.where(Animal.species_id == species_id)
    return list(session.scalars(statement.order_by(Animal.uid)))


@router.get("", response_class=HTMLResponse, name="genetics_calculator")
async def calculator(request: Request, session: SessionDep) -> Response:
    """Show the calculator, and the clutch when both parents are chosen."""
    sire_id = _chosen(request, "sire_id")
    dam_id = _chosen(request, "dam_id")
    sire = session.get(Animal, sire_id) if sire_id else None
    dam = session.get(Animal, dam_id) if dam_id else None

    outcomes: list[Outcome] = []
    rows: list[tuple[Outcome, list[tuple[GenotypeIssue, str]]]] = []
    shares: list[IssueShare] = []
    parents: list[tuple[Sex, Issue]] = []
    line_notes: list[LineWarning] = []
    bred: list[tuple[str, str]] = []
    too_many = False
    mismatch = False
    if sire is not None and dam is not None:
        if sire.species_id != dam.species_id:
            mismatch = True
        else:
            carried = animal_service.carried_genes(session, [sire.id, dam.id])
            rules = load_rules(session)
            line_notes = pairing_warnings(carried[dam.id], carried[sire.id], rules)
            bred = line_bred(carried[dam.id], carried[sire.id])
            issues = load_issues(session)
            parents = parent_issues(carried[dam.id], carried[sire.id], issues)
            try:
                outcomes = cross_animals(session, carried[dam.id], carried[sire.id], rules)
            except TooManyOutcomesError:
                too_many = True
            found = [(outcome, issues_for(outcome.carried, issues)) for outcome in outcomes]
            shares = clutch_issues((outcome.probability, marks) for outcome, marks in found)
            rows = [(outcome, by_kind(marks)) for outcome, marks in found]

    context = {
        "sires": _living(session, Sex.MALE),
        "dams": _living(session, Sex.FEMALE),
        "sire": sire,
        "dam": dam,
        "outcomes": outcomes,
        "rows": rows,
        "shares": shares,
        "parent_issues": parents,
        "line_notes": line_notes,
        "line_bred": bred,
        "too_many": too_many,
        "mismatch": mismatch,
        "species": {item.id: item for item in session.scalars(select(Species))},
    }
    return _templates(request).TemplateResponse(
        request=request, name="genetics/calculator.html", context=context
    )


@router.get("/{animal_id}", response_class=HTMLResponse, name="genetics_for_animal")
async def for_animal(request: Request, session: SessionDep, animal_id: int) -> Response:
    """Open the calculator with one animal already chosen."""
    animal = session.get(Animal, animal_id)
    if animal is None or animal.deleted_at is not None:
        from starlette.exceptions import HTTPException

        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    key = "sire_id" if animal.sex is Sex.MALE else "dam_id"
    target = request.url_for("genetics_calculator").path

    return RedirectResponse(f"{target}?{key}={animal.id}", status_code=HTTPStatus.SEE_OTHER)
