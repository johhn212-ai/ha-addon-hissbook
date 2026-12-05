"""All of the keeper's data in one file: taking it out, and bringing it back."""

from __future__ import annotations

import io
import logging
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.orm import Session

from app import backup, data_export
from app.db import get_db_session

router = APIRouter(prefix="/data", tags=["data"])

SessionDep = Annotated[Session, Depends(get_db_session)]

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _page(
    request: Request,
    session: Session,
    *,
    failure: data_export.ExportError | None = None,
    status_code: int = HTTPStatus.OK,
) -> Response:
    busy = data_export.occupied_tables(session)
    session.rollback()
    return _templates(request).TemplateResponse(
        request=request,
        name="data/page.html",
        context={
            "busy": busy,
            "imported": request.query_params.get("imported"),
            "backed_up": request.query_params.get("backed_up"),
            "backup_failed": request.query_params.get("backup_failed"),
            "last_backup": backup.last_run(session),
            "failure": failure,
            "max_megabytes": data_export.MAX_IMPORT_BYTES // (1024 * 1024),
        },
        status_code=status_code,
    )


@router.get("", response_class=HTMLResponse, name="data_page")
async def page(request: Request, session: SessionDep) -> Response:
    """Offer the export, and the import while the collection is still empty."""
    return _page(request, session)


@router.post("/backup", name="data_backup")
async def back_up_now(request: Request) -> Response:
    """Copy the database to the share now, as the nightly backup does."""
    result = await run_in_threadpool(backup.run_and_record)
    target = request.url_for("data_page").path
    if result.ok and result.path is not None:
        return RedirectResponse(
            f"{target}?backed_up={result.path.name}", status_code=HTTPStatus.SEE_OTHER
        )
    return RedirectResponse(f"{target}?backup_failed=1", status_code=HTTPStatus.SEE_OTHER)


@router.get("/export", name="data_export")
async def export(session: SessionDep) -> Response:
    """Hand over every table as one ZIP."""
    moment = datetime.now(UTC)
    buffer = io.BytesIO()
    counts = data_export.write_export(session, buffer, moment)
    session.rollback()
    _LOGGER.info("Exported %s rows from %s tables", sum(counts.values()), len(counts))
    name = data_export.export_name(moment)
    return Response(
        content=buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.post("/import", name="data_import")
async def import_(request: Request, session: SessionDep) -> Response:
    """Bring an export back into a collection that has nothing of its own yet."""
    form = await request.form()
    upload = form.get("archive")
    if not hasattr(upload, "read"):
        return _page(
            request,
            session,
            failure=data_export.ExportError(data_export.REASON_ARCHIVE),
            status_code=HTTPStatus.BAD_REQUEST,
        )
    raw = await upload.read(data_export.MAX_IMPORT_BYTES + 1)  # type: ignore[union-attr]
    if len(raw) > data_export.MAX_IMPORT_BYTES:
        return _page(
            request,
            session,
            failure=data_export.ExportError(data_export.REASON_LARGE),
            status_code=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
        )
    try:
        report = data_export.read_export(session, io.BytesIO(raw))
    except data_export.ExportError as error:
        session.rollback()
        return _page(request, session, failure=error, status_code=HTTPStatus.BAD_REQUEST)
    session.commit()
    _LOGGER.info("Imported %s rows into %s tables", report.rows, report.tables)
    target = request.url_for("data_page").path
    return RedirectResponse(f"{target}?imported={report.rows}", status_code=HTTPStatus.SEE_OTHER)
