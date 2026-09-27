"""Error handlers that return a translated page and keep tracebacks in the log."""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Final

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse, Response

from app.i18n import N_, gettext

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

ERROR_TEMPLATE: Final[str] = "error.html"
ERROR_FRAGMENT: Final[str] = "partials/error.html"

_MESSAGES: Final[dict[int, str]] = {
    HTTPStatus.BAD_REQUEST: N_("The request could not be processed."),
    HTTPStatus.FORBIDDEN: N_("You are not allowed to do this."),
    HTTPStatus.NOT_FOUND: N_("This page does not exist."),
    HTTPStatus.CONFLICT: N_("Someone else changed this record while you were editing it."),
    HTTPStatus.REQUEST_ENTITY_TOO_LARGE: N_("The file is too large."),
    HTTPStatus.UNSUPPORTED_MEDIA_TYPE: N_("This file type is not supported."),
    HTTPStatus.SERVICE_UNAVAILABLE: N_("The storage share is not available right now."),
    HTTPStatus.INTERNAL_SERVER_ERROR: N_("Something went wrong on our side."),
}

_FALLBACK_MESSAGE: Final[str] = N_("The request could not be processed.")


def _wants_json(request: Request) -> bool:
    accept = request.headers.get("accept", "")
    return "application/json" in accept and "text/html" not in accept


def _render(request: Request, templates: Jinja2Templates, status: int) -> Response:
    message = gettext(_MESSAGES.get(status, _FALLBACK_MESSAGE))
    if _wants_json(request):
        return JSONResponse({"status": status, "detail": message}, status_code=status)
    template = ERROR_FRAGMENT if request.headers.get("hx-request") else ERROR_TEMPLATE
    return templates.TemplateResponse(
        request=request,
        name=template,
        context={"status": status, "message": message},
        status_code=status,
    )


def register_error_handlers(app: FastAPI, templates: Jinja2Templates) -> None:
    """Attach the handlers that turn exceptions into translated responses."""

    @app.exception_handler(HTTPException)
    async def handle_http_exception(request: Request, exc: HTTPException) -> Response:
        if exc.status_code >= HTTPStatus.INTERNAL_SERVER_ERROR:
            _LOGGER.error("HTTP %s: %s", exc.status_code, exc.detail)
        else:
            _LOGGER.info("HTTP %s: %s", exc.status_code, exc.detail)
        return _render(request, templates, exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> Response:
        _LOGGER.info("Rejected request: %s", exc.errors())
        return _render(request, templates, HTTPStatus.BAD_REQUEST)

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> Response:
        _LOGGER.exception("Unhandled error", exc_info=exc)
        return _render(request, templates, HTTPStatus.INTERNAL_SERVER_ERROR)
