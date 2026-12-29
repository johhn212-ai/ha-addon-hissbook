"""What the quick log needs to know about an animal, wherever it is shown.

The log stands on the animal's card and on the page a scanned label opens.
Both offer the same food, start at the same last feed and answer the same way,
so what they are filled from is worked out here once.
"""

from __future__ import annotations

from collections.abc import Collection
from datetime import datetime
from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app import diet, feeding, home_care, plants
from app.digits import is_whole
from app.events import can_undo, pending_feeds
from app.i18n import get_timezone, local_today
from app.models import Animal, Enclosure, Event, Species


def just_logged(
    request: Request, session: Session, animal_ids: Collection[int], enclosure_id: int | None
) -> Event | None:
    """Return the record the quick log has just made, if it can still be undone."""
    raw = request.query_params.get("logged")
    if not raw or not is_whole(raw):
        return None
    event = session.get(Event, int(raw))
    if event is None:
        return None
    about_animal = event.animal_id is not None and event.animal_id in animal_ids
    about_place = event.enclosure_id is not None and event.enclosure_id == enclosure_id
    if not (about_animal or about_place):
        return None
    # A record written for an earlier day is past the undo window the moment
    # it is made; it is still confirmed, and offered for removal instead.
    if not can_undo(event) and request.query_params.get("dated") != "1":
        return None
    return event


def outcome(
    request: Request, session: Session, animal_ids: Collection[int], enclosure_id: int | None
) -> dict[str, Any]:
    """Return what the last tap came to, as the redirect after it says."""
    query = request.query_params
    logged = just_logged(request, session, animal_ids, enclosure_id)

    def number(name: str) -> int | None:
        raw = query.get(name)
        return int(raw) if raw and is_whole(raw) else None

    return {
        "logged": logged,
        "logged_late": logged is not None and not can_undo(logged),
        "check": number("check"),
        "was": number("was"),
        "ago": number("ago"),
        "check_when": query.get("when") or "",
        "failed": query.get("failed"),
        "failure": query.get("reason"),
        "undone": bool(query.get("undone")),
        "confirmed": bool(query.get("confirmed")),
    }


def context(
    session: Session, animal: Animal, species: Species | None, place: Enclosure | None
) -> dict[str, Any]:
    """Return what the forms of the quick log are filled from for one animal."""
    menu = diet.menu_for(session, species) if species is not None else None
    choices = feeding.offered(session, menu) if menu is not None else []
    salad = (
        feeding.salad_preset(session, animal.id) if menu is not None and menu.eats_plants else None
    )
    return {
        "menu": menu,
        "offered": choices,
        "preset": (feeding.preset(session, animal.id, menu, choices) if menu is not None else None),
        "salad": salad,
        "plants": (
            plants.recent_first(
                plants.for_feeding(session, species, menu.groups),
                salad.recent_ids if salad else [],
            )
            if species is not None and menu is not None
            else []
        ),
        "usual": (
            diet.usual_prey_state(session, animal.id) if menu is not None and menu.prey else None
        ),
        "pending": pending_feeds(session, animal.id),
        "home": home_care.of(session, place.id) if place is not None else None,
        "now_local": datetime.now(get_timezone()).strftime("%Y-%m-%dT%H:%M"),
        "feed_today": local_today(),
    }


def named_feeds(session: Session, quick: dict[str, Any], logged: Event | None) -> list[Event]:
    """Return the feeds the quick log puts into words, for naming their feeders."""
    preset = quick["preset"]
    found = [logged, preset.last if preset else None, *quick["pending"]]
    return [event for event in found if event is not None]


__all__ = ["context", "just_logged", "named_feeds", "outcome"]
