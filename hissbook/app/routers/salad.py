"""The salad round: one bowl for several animals in different places."""

from __future__ import annotations

from http import HTTPStatus
from typing import Annotated, Any, Final
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.orm import Session

from app import events as event_log
from app import group_feed, plants, salad_round
from app.db import get_db_session

router = APIRouter(prefix="/feeding", tags=["feeding"])

SessionDep = Annotated[Session, Depends(get_db_session)]

# What the round tells the keeper once it is written, at most this many names.
MAX_NAMED: Final[int] = 20


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


@router.get("/salad", response_class=HTMLResponse, name="salad_round")
async def salad_page(request: Request, session: SessionDep) -> Response:
    """Show who eats plants, the plants they may have, and the last bowl."""
    groups = salad_round.eaters(session)
    bowl = salad_round.last_bowl(session, groups)
    query = request.query_params
    context = {
        "groups": groups,
        "plants": plants.recent_first(salad_round.plants_for(session, groups), bowl.recent_ids),
        "bowl": bowl,
        "fed": query.get("fed"),
        "skipped": [name for name in (query.get("skipped") or "").split("|") if name],
        "failure": query.get("reason"),
        "nothing": bool(query.get("nothing")),
    }
    return _templates(request).TemplateResponse(
        request=request, name="feeding/salad.html", context=context
    )


@router.post("/salad", name="salad_round_feed")
async def salad_feed(request: Request, session: SessionDep) -> Response:
    """Write the bowl as one feed for each ticked animal that may have it."""
    form = await request.form()
    target = request.url_for("salad_round").path
    animals = salad_round.chosen_animals(session, [str(v) for v in form.getlist("animal_ids")])
    plant_ids = [str(value) for value in form.getlist("plant_ids") if value]
    if not animals or not plant_ids:
        return RedirectResponse(f"{target}?nothing=1", status_code=HTTPStatus.SEE_OTHER)
    try:
        when = event_log.moment_of(str(form.get("when") or ""))
    except event_log.EventError as error:
        return RedirectResponse(f"{target}?reason={error.reason}", status_code=HTTPStatus.SEE_OTHER)
    payload: dict[str, Any] = {
        "accepted": "false" if form.get("outcome") == "refused" else "true",
        "plant_ids": plant_ids,
    }
    dusted = [str(value) for value in form.getlist("dusted") if value]
    if dusted:
        payload["dusted"] = dusted
    extra = str(form.get("prey") or "").strip()
    if extra:
        payload["prey"] = extra
    result = group_feed.feed_all(
        session,
        animals,
        payload,
        note=str(form.get("note") or "").strip()[:500] or None,
        user=request.scope.get("state", {}).get("user") or None,
        now=when,
    )
    session.commit()
    query = urlencode(
        {
            "fed": str(len(result.fed)),
            "skipped": "|".join(
                salad_round.name_of(animal) for animal, _ in result.skipped[:MAX_NAMED]
            ),
        }
    )
    return RedirectResponse(f"{target}?{query}", status_code=HTTPStatus.SEE_OTHER)
