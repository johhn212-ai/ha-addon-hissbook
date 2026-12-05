"""Uploading, serving and forgetting an animal's photographs and paperwork.

The files are served by the add-on rather than by a web server, because the only
way into the add-on is the Supervisor's ingress and there is nothing else
listening. Each is sent with a long cache lifetime: the name is a UUID and the
content behind it never changes, so a phone that has seen a photograph once
never asks for it again.
"""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, RedirectResponse, Response
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException

from app import media
from app.db import get_db_session
from app.digits import is_whole
from app.enums import DocumentKind
from app.models import Animal, Clutch, Document

router = APIRouter(tags=["media"])

SessionDep = Annotated[Session, Depends(get_db_session)]

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

# A UUID name whose content cannot change; a year is as good as forever.
CACHE_SECONDS: Final[int] = 31_536_000
CACHE_CONTROL: Final[str] = f"private, max-age={CACHE_SECONDS}, immutable"
# How much is read from the stream before it is refused. One byte past the
# limit is enough to know, and stops a truthful Content-Length being needed.
READ_CHUNK: Final[int] = 64 * 1024


def _animal(session: Session, animal_id: int) -> Animal:
    animal = session.get(Animal, animal_id)
    if animal is None or animal.deleted_at is not None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return animal


def _document(session: Session, document_id: int) -> Document:
    document = session.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return document


async def _read_capped(upload: UploadFile, limit: int) -> bytes:
    """Read the upload, stopping one byte past what is allowed.

    Reading it whole and measuring afterwards would mean holding a file this
    application has already decided to refuse.
    """
    chunks: list[bytes] = []
    read = 0
    while read <= limit:
        chunk = await upload.read(READ_CHUNK)
        if not chunk:
            break
        chunks.append(chunk)
        read += len(chunk)
    return b"".join(chunks)


def _kind_from(raw: Any) -> DocumentKind:  # noqa: ANN401
    """Return what the keeper said the file is, defaulting to a photograph."""
    if isinstance(raw, str):
        try:
            return DocumentKind(raw)
        except ValueError:
            return DocumentKind.PHOTO
    return DocumentKind.PHOTO


@router.post("/animals/{animal_id}/media", name="media_upload")
async def upload(request: Request, session: SessionDep, animal_id: int) -> Response:
    """Keep a photograph or a document against one animal."""
    animal = _animal(session, animal_id)
    target = request.url_for("animals_detail", animal_id=animal.id).path

    form = await request.form()
    field = form.get("file")
    if not isinstance(field, UploadFile):
        raise HTTPException(status_code=HTTPStatus.BAD_REQUEST)

    # A photo of one of her clutches is kept with the mother and lands back on
    # the clutch.
    clutch_id: int | None = None
    raw_clutch = form.get("clutch_id")
    if is_whole(raw_clutch):
        clutch = session.get(Clutch, int(str(raw_clutch)))
        if clutch is None or clutch.female_id != animal.id:
            raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
        clutch_id = clutch.id
        target = request.url_for("breeding_clutch_detail", clutch_id=clutch.id).path

    raw = await _read_capped(field, media.MAX_BYTES)
    try:
        document = media.store(
            session,
            animal,
            raw,
            field.filename or "upload",
            DocumentKind.PHOTO if clutch_id else _kind_from(form.get("kind")),
            clutch_id=clutch_id,
        )
    except media.MediaError as error:
        session.rollback()
        _LOGGER.info("Refused an upload for %s: %s", animal.uid, error)
        raise HTTPException(status_code=error.status) from error

    session.commit()
    return RedirectResponse(f"{target}?uploaded={document.id}", status_code=HTTPStatus.SEE_OTHER)


def _send(document: Document, *, thumbnail: bool) -> Response:
    """Return the file, or a 404 when the share cannot produce it."""
    try:
        path = media.thumb_for(document) if thumbnail else media.file_for(document)
    except ValueError as error:
        _LOGGER.warning("Refused to serve %s: %s", document.path, error)
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND) from error
    if path is None or not path.is_file():
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return FileResponse(
        path,
        media_type=document.mime,
        headers={"Cache-Control": CACHE_CONTROL},
    )


@router.get("/media/{document_id}", name="media_file")
async def serve(session: SessionDep, document_id: int) -> Response:
    """Send the full-size file."""
    return _send(_document(session, document_id), thumbnail=False)


@router.get("/media/{document_id}/thumb", name="media_thumb")
async def serve_thumb(session: SessionDep, document_id: int) -> Response:
    """Send the thumbnail, or the file itself when there is no thumbnail."""
    document = _document(session, document_id)
    if document.mime != media.WEBP_MIME:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return _send(document, thumbnail=True)


@router.post("/media/{document_id}/delete", name="media_delete")
async def delete(request: Request, session: SessionDep, document_id: int) -> Response:
    """Forget a file, and remove it from the share if the share is there."""
    document = _document(session, document_id)
    animal_id = document.animal_id
    media.remove(session, document)
    session.commit()
    target = request.url_for("animals_detail", animal_id=animal_id).path
    return RedirectResponse(f"{target}?removed=1", status_code=HTTPStatus.SEE_OTHER)
