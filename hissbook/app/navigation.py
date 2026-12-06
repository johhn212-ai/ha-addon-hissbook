"""Which part of the panel a page belongs to, for the menus to mark it.

The menus are drawn by the templates, with their words translated there; all
this module knows is the route a page was served from. It works from the
route's own path template rather than the address in the browser, so the
ingress prefix Home Assistant puts in front of every address never has to be
taken off first, and a page with an identifier in its address belongs where
its route does.
"""

from __future__ import annotations

from typing import Final

OVERVIEW: Final[str] = "overview"
ANIMALS: Final[str] = "animals"
SALAD: Final[str] = "salad"
FEEDERS: Final[str] = "feeders"
REMINDERS: Final[str] = "reminders"
UPKEEP: Final[str] = "upkeep"
HOUSING: Final[str] = "housing"
BREEDING: Final[str] = "breeding"
PLANS: Final[str] = "plans"
GENETICS: Final[str] = "genetics"
CATALOGUE: Final[str] = "catalogue"
MONEY: Final[str] = "money"
SHOP: Final[str] = "shop"
BREEDER: Final[str] = "breeder"
PAPERS: Final[str] = "papers"
DATA: Final[str] = "data"
LOOK: Final[str] = "look"
NEW: Final[str] = "new"
MORE: Final[str] = "more"

# The first part of a route's path, and the section every route under it is in.
_BY_FIRST_PART: Final[dict[str, str]] = {
    "animals": ANIMALS,
    "labels": ANIMALS,
    "scan": ANIMALS,
    "feeding": SALAD,
    "feeders": FEEDERS,
    "reminders": REMINDERS,
    "upkeep": UPKEEP,
    "housing": HOUSING,
    "breeding": BREEDING,
    "wishlist": PLANS,
    "genetics": GENETICS,
    "catalogue": CATALOGUE,
    "costs": MONEY,
    "shop": SHOP,
    "breeder": BREEDER,
    "papers": PAPERS,
    "data": DATA,
    "look": LOOK,
    "new": NEW,
    "menu": MORE,
}

# Routes that sit under one first part but belong to another section.
_EXCEPTIONS: Final[dict[str, str]] = {
    "/labels/places": HOUSING,
}

# What the bar at the bottom of a phone's screen shows by name; everything
# else lives behind its last button, More.
TAB_BAR: Final[frozenset[str]] = frozenset({OVERVIEW, ANIMALS, NEW, FEEDERS})


def section_for(route_path: str | None) -> str | None:
    """Return the section a route's path template belongs to, or None.

    None is the answer for a page no route served, such as a missing one:
    no menu entry is marked then.
    """
    if route_path is None:
        return None
    if route_path in _EXCEPTIONS:
        return _EXCEPTIONS[route_path]
    if route_path == "/":
        return OVERVIEW
    first = route_path.strip("/").split("/", 1)[0]
    return _BY_FIRST_PART.get(first)


def tab_for(section: str | None) -> str | None:
    """Return the button of the bottom bar to mark for a section.

    A section without a button of its own is reached through More, so More
    is what is marked while it is open.
    """
    if section is None:
        return None
    return section if section in TAB_BAR else MORE


__all__ = [
    "ANIMALS",
    "BREEDER",
    "BREEDING",
    "CATALOGUE",
    "DATA",
    "FEEDERS",
    "GENETICS",
    "HOUSING",
    "LOOK",
    "MONEY",
    "MORE",
    "NEW",
    "OVERVIEW",
    "PAPERS",
    "PLANS",
    "REMINDERS",
    "SHOP",
    "TAB_BAR",
    "UPKEEP",
    "section_for",
    "tab_for",
]
