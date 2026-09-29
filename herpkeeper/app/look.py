"""How the panel looks for the keeper in front of it: palette, theme and density.

The add-on options set the look for everyone. Each keeper can pick their own
on the Look page, and that choice is kept in a cookie in their own browser:
the panel is shared by everybody in the household, and the phone in the
kitchen may want the dark theme while the computer in the reptile room does
not. Nothing of it is stored in the database, so a backup restores the
collection and not somebody's taste.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Final, get_args

from starlette.requests import Request
from starlette.responses import Response

from app.settings import Density, Palette, Theme, get_settings

LOOK_COOKIE: Final[str] = "herpkeeper_look"
# A year; a browser caps a cookie's life at about that anyway.
MAX_AGE: Final[int] = 365 * 24 * 60 * 60

PALETTES: Final[tuple[Palette, ...]] = get_args(Palette)
THEMES: Final[tuple[Theme, ...]] = get_args(Theme)
DENSITIES: Final[tuple[Density, ...]] = get_args(Density)

_SEPARATOR: Final[str] = "."


@dataclass(frozen=True, slots=True)
class Look:
    """One combination of the three switches."""

    palette: Palette
    theme: Theme
    density: Density

    def encode(self) -> str:
        """Return the value kept in the cookie."""
        return _SEPARATOR.join((self.palette, self.theme, self.density))


def defaults() -> Look:
    """Return the look the add-on options set for everyone."""
    settings = get_settings()
    return Look(palette=settings.palette, theme=settings.theme, density=settings.density)


def _pick[T: str](value: str | None, allowed: tuple[T, ...]) -> T | None:
    """Return the value if it is one of those allowed, else None."""
    for choice in allowed:
        if value == choice:
            return choice
    return None


def decode(value: str | None) -> Look | None:
    """Return the look a cookie holds, or None when it holds no valid one.

    A cookie is whatever the browser sends back, so anything that is not
    exactly three known words is ignored rather than trusted in part.
    """
    if not value:
        return None
    parts = value.split(_SEPARATOR)
    if len(parts) != 3:
        return None
    palette = _pick(parts[0], PALETTES)
    theme = _pick(parts[1], THEMES)
    density = _pick(parts[2], DENSITIES)
    if palette is None or theme is None or density is None:
        return None
    return Look(palette=palette, theme=theme, density=density)


def from_form(palette: str | None, theme: str | None, density: str | None, fallback: Look) -> Look:
    """Return the look a submitted form asks for; a field it lacks keeps the fallback."""
    return replace(
        fallback,
        palette=_pick(palette, PALETTES) or fallback.palette,
        theme=_pick(theme, THEMES) or fallback.theme,
        density=_pick(density, DENSITIES) or fallback.density,
    )


def own(request: Request) -> Look | None:
    """Return the look this browser chose for itself, or None."""
    return decode(request.cookies.get(LOOK_COOKIE))


def for_request(request: Request) -> Look:
    """Return the look to draw this request's page in."""
    return own(request) or defaults()


def remember(response: Response, look: Look) -> None:
    """Keep a look in this browser."""
    response.set_cookie(
        LOOK_COOKIE,
        look.encode(),
        max_age=MAX_AGE,
        path="/",
        httponly=True,
        samesite="strict",
    )


def forget(response: Response) -> None:
    """Go back to the look the add-on options set."""
    response.delete_cookie(LOOK_COOKIE, path="/", httponly=True, samesite="strict")


__all__ = [
    "DENSITIES",
    "LOOK_COOKIE",
    "MAX_AGE",
    "PALETTES",
    "THEMES",
    "Look",
    "decode",
    "defaults",
    "for_request",
    "forget",
    "from_form",
    "own",
    "remember",
]
