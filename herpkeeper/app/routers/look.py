"""The Look page: palette, theme and density for this browser.

The add-on options set the look for everyone; this page lets each keeper
pick their own, kept in a cookie in their browser, and go back to the
options' look with one button.
"""

from __future__ import annotations

from http import HTTPStatus
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app import look

router = APIRouter(tags=["look"])


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _back(request: Request, flag: str) -> Response:
    target = f"{request.url_for('look_page').path}?{flag}=1"
    return RedirectResponse(target, status_code=HTTPStatus.SEE_OTHER)


@router.get("/look", response_class=HTMLResponse, name="look_page")
async def look_page(request: Request) -> Response:
    """Show the three switches, set to the look this browser has now."""
    return _templates(request).TemplateResponse(
        request=request,
        name="shell/look.html",
        context={
            "current": look.for_request(request),
            "own": look.own(request) is not None,
            "saved": request.query_params.get("saved") == "1",
            "reset": request.query_params.get("reset") == "1",
        },
    )


@router.post("/look", name="look_save")
async def look_save(request: Request) -> Response:
    """Keep the chosen look in this browser.

    A field the form lacks, or one with a value that is not offered, keeps
    what the browser has now instead of failing the whole choice.
    """
    data = await request.form()

    def field(name: str) -> str | None:
        value = data.get(name)
        return value if isinstance(value, str) else None

    chosen = look.from_form(
        field("palette"), field("theme"), field("density"), look.for_request(request)
    )
    response = _back(request, "saved")
    look.remember(response, chosen)
    return response


@router.post("/look/reset", name="look_reset")
async def look_reset(request: Request) -> Response:
    """Forget this browser's own look and follow the add-on options again."""
    response = _back(request, "reset")
    look.forget(response)
    return response
