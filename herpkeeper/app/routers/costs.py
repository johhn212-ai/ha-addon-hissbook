"""The money screen: a season's expenses, feeder purchases and sales."""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Annotated, Any, Final
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import costs
from app.db import get_db_session
from app.enums import ExpenseCategory
from app.models import Expense
from app.sales import local_today

router = APIRouter(prefix="/costs", tags=["costs"])

SessionDep = Annotated[Session, Depends(get_db_session)]

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _back(request: Request, season: str, **params: str) -> RedirectResponse:
    target = request.url_for("costs_page").path
    query = "&".join(
        f"{key}={quote(value, safe='')}" for key, value in {"season": season, **params}.items()
    )
    return RedirectResponse(f"{target}?{query}", status_code=HTTPStatus.SEE_OTHER)


@router.get("", response_class=HTMLResponse, name="costs_page")
async def page(request: Request, session: SessionDep) -> Response:
    """Show one season's money, the current one unless another is asked for."""
    failure = request.query_params.get("failure")
    try:
        season = costs.parse_season(request.query_params.get("season"))
    except costs.CostError:
        season = costs.season_of(local_today())
        failure = costs.REASON_SEASON
    book = costs.ledger(session, season)
    context = {
        "book": book,
        "season": season,
        "seasons": costs.seasons_on_record(session),
        "earlier": costs.previous(season),
        "later": costs.following(season),
        "categories": list(ExpenseCategory),
        "today": local_today(),
        "failure": failure,
        "added": bool(request.query_params.get("added")),
    }
    return _templates(request).TemplateResponse(
        request=request, name="costs/page.html", context=context
    )


@router.post("/expenses", name="costs_add")
async def add(request: Request, session: SessionDep) -> Response:
    """Write an expense down and show the season it falls in."""
    form = await request.form()
    season = str(form.get("season") or "")
    try:
        expense = costs.add_expense(session, form)
    except costs.CostError as error:
        session.rollback()
        return _back(request, season, failure=error.reason)
    session.commit()
    _LOGGER.info("Expense of %s in %s written down", expense.amount, expense.category.value)
    return _back(request, costs.season_of(expense.date).label, added="1")


@router.post("/expenses/{expense_id}/delete", name="costs_delete")
async def delete(request: Request, session: SessionDep, expense_id: int) -> Response:
    """Take an expense back out."""
    expense = session.get(Expense, expense_id)
    if expense is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    season = costs.season_of(expense.date).label
    costs.remove_expense(session, expense)
    session.commit()
    return _back(request, season)
