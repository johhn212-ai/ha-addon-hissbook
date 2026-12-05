"""Papers: the documents of every animal, uploaded and issued, on one page."""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Annotated, Any, Final
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException

from app import animals as animal_service
from app import certificate, media, papers
from app.db import get_db_session
from app.digits import is_whole
from app.enums import DocumentKind
from app.i18n import local_today
from app.models import Document

router = APIRouter(prefix="/papers", tags=["papers"])

SessionDep = Annotated[Session, Depends(get_db_session)]

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)
READ_CHUNK: Final[int] = 256 * 1024
NOTICES: Final[tuple[str, ...]] = ("uploaded", "removed", "kept")
FAILURES: Final[tuple[str, ...]] = ("share", "file", "animal", "fonts")


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _back(request: Request, **params: str) -> Response:
    target = request.url_for("papers_page").path
    query = "&".join(f"{key}={quote(value)}" for key, value in params.items())
    return RedirectResponse(f"{target}?{query}" if query else target, HTTPStatus.SEE_OTHER)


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


def _kind(raw: object) -> DocumentKind | None:
    try:
        kind = DocumentKind(str(raw or ""))
    except ValueError:
        return None
    return None if kind is DocumentKind.PHOTO else kind


@router.get("", response_class=HTMLResponse, name="papers_page")
async def page(request: Request, session: SessionDep) -> Response:
    """List every paper, with the forms to upload one and to issue one."""
    kind = _kind(request.query_params.get("kind"))
    query = (request.query_params.get("q") or "")[:64]
    raw_animal = request.query_params.get("animal_id")
    context = {
        "papers": papers.listed(session, kind=kind, query=query),
        "animals": papers.living_first(papers.animals(session)),
        "kinds": [item for item in DocumentKind if item is not DocumentKind.PHOTO],
        "kind": kind,
        "query": query,
        "chosen": int(raw_animal) if raw_animal and is_whole(raw_animal) else None,
        "share_ready": media.share_ready(),
        "fonts": certificate.fonts_available(),
        "notice": next((key for key in NOTICES if request.query_params.get(key)), None),
        "failure": request.query_params.get("failure")
        if request.query_params.get("failure") in FAILURES
        else None,
    }
    return _templates(request).TemplateResponse(
        request=request, name="papers/page.html", context=context
    )


@router.post("/upload", name="papers_upload")
async def upload(request: Request, session: SessionDep) -> Response:
    """Keep an uploaded paper against the animal chosen."""
    form = await request.form()
    raw_animal = form.get("animal_id")
    animal = (
        animal_service.get_animal(session, int(str(raw_animal))) if is_whole(raw_animal) else None
    )
    if animal is None:
        return _back(request, failure="animal")
    field = form.get("file")
    kind = _kind(form.get("kind")) or DocumentKind.OTHER
    if not isinstance(field, UploadFile):
        return _back(request, failure="file")
    raw = await _read_capped(field, media.MAX_BYTES)
    try:
        media.store(session, animal, raw, field.filename or "upload", kind)
    except media.MediaError as error:
        session.rollback()
        _LOGGER.info("Refused a paper for %s: %s", animal.uid, error)
        failure = "share" if not media.share_ready() else "file"
        return _back(request, failure=failure)
    session.commit()
    return _back(request, uploaded="1")


@router.post("/issue", name="papers_issue")
async def issue(request: Request, session: SessionDep) -> Response:
    """Issue a document for an animal: shown at once, or kept among its papers too."""
    form = await request.form()
    raw_animal = form.get("animal_id")
    animal = (
        animal_service.get_animal(session, int(str(raw_animal))) if is_whole(raw_animal) else None
    )
    try:
        what = papers.Issued(str(form.get("what") or ""))
    except ValueError:
        what = None
    if animal is None or what is None:
        return _back(request, failure="animal")
    try:
        raw, name = papers.issue(session, animal, what, local_today())
    except certificate.CertificateError:
        _LOGGER.exception("Could not issue %s for %s", what, animal.uid)
        return _back(request, failure="fonts")
    if form.get("keep") == "1":
        try:
            papers.keep(session, animal, what, raw, name)
        except media.MediaError:
            session.rollback()
            return _back(request, failure="share", animal_id=str(animal.id))
        session.commit()
        return _back(request, kept="1")
    return Response(
        content=raw,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{name}"'},
    )


@router.post("/{document_id}/delete", name="papers_delete")
async def delete(request: Request, session: SessionDep, document_id: int) -> Response:
    """Forget a paper, and take its file off the share when the share is there."""
    document = session.get(Document, document_id)
    if document is None or document.kind is DocumentKind.PHOTO:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    media.remove(session, document)
    session.commit()
    return _back(request, removed="1")
