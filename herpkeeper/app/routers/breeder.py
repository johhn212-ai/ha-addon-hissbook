"""My breeding: the name, contacts and logo the documents and the panel carry."""

from __future__ import annotations

import asyncio
from http import HTTPStatus
from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException

from app import branding
from app.db import get_db_session
from app.i18n import gettext

router = APIRouter(prefix="/breeder", tags=["breeder"])

SessionDep = Annotated[Session, Depends(get_db_session)]

READ_CHUNK: Final[int] = 256 * 1024
NOTICES: Final[tuple[str, ...]] = ("saved", "logo_saved", "logo_removed")


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _back(request: Request, notice: str) -> Response:
    target = request.url_for("breeder_page").path
    return RedirectResponse(f"{target}?{notice}=1", status_code=HTTPStatus.SEE_OTHER)


def _page(
    request: Request, session: Session, error: str | None = None, status: int = HTTPStatus.OK
) -> Response:
    return _templates(request).TemplateResponse(
        request=request,
        name="breeder/page.html",
        context={
            "profile": branding.profile(session),
            "brand": branding.brand_of(session),
            "error": error,
            "notice": next((key for key in NOTICES if request.query_params.get(key)), None),
        },
        status_code=status,
    )


async def _read_capped(upload: UploadFile, limit: int) -> bytes:
    chunks: list[bytes] = []
    read = 0
    while read <= limit:
        chunk = await upload.read(READ_CHUNK)
        if not chunk:
            break
        chunks.append(chunk)
        read += len(chunk)
    return b"".join(chunks)


@router.get("", response_class=HTMLResponse, name="breeder_page")
async def page(request: Request, session: SessionDep) -> Response:
    """Show the breeder's name, contacts and logo, ready to change."""
    response = _page(request, session)
    session.commit()
    return response


@router.post("", name="breeder_save")
async def save(request: Request, session: SessionDep) -> Response:
    """Save the name and the contacts."""
    form = await request.form()
    branding.save_fields(session, dict(form))
    session.commit()
    branding.forget()
    return _back(request, "saved")


@router.post("/logo", name="breeder_logo")
async def upload_logo(request: Request, session: SessionDep) -> Response:
    """Take a new logo: read, the white round it cleared if asked, cropped, stored."""
    form = await request.form()
    upload = form.get("file")
    if not isinstance(upload, UploadFile):
        return _page(
            request, session, gettext(branding.ERROR_IMAGE), HTTPStatus.UNPROCESSABLE_ENTITY
        )
    data = await _read_capped(upload, branding.MAX_UPLOAD)
    try:
        prepared = await asyncio.to_thread(
            branding.prepare_logo, data, clear_white=form.get("clear_white") == "1"
        )
    except branding.BrandingError as error:
        session.rollback()
        return _page(request, session, str(error), HTTPStatus.UNPROCESSABLE_ENTITY)
    branding.profile(session).logo_png = prepared
    session.commit()
    branding.forget()
    return _back(request, "logo_saved")


@router.post("/logo/delete", name="breeder_logo_delete")
async def delete_logo(request: Request, session: SessionDep) -> Response:
    """Forget the logo."""
    branding.remove_logo(session)
    session.commit()
    branding.forget()
    return _back(request, "logo_removed")


@router.get("/logo.png", name="breeder_logo_png")
async def logo_png(request: Request) -> Response:
    """Serve the logo at the size asked for; the address changes with the logo."""
    brand = branding.current()
    raw = request.query_params.get("size") or "320"
    side = int(raw) if raw.isdigit() else 320
    data = await asyncio.to_thread(branding.sized, brand, side)
    if data is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return Response(
        content=data,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )
