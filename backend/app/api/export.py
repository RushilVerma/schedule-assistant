from pathlib import Path

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select

from app.api.deps import USER_ID, ClockDep, ConfigDep, SessionDep, TimezoneDep
from app.core.config import AppConfig
from app.models import UploadedDocument
from app.services.export import build_workbook

router = APIRouter(prefix="/export")

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class ExportInfo(BaseModel):
    original_file: str | None  # name of the latest file imported, if it is still stored


def _latest_upload(session, config: AppConfig) -> tuple[str, Path] | None:
    document = session.scalar(
        select(UploadedDocument)
        .where(UploadedDocument.user_id == USER_ID, UploadedDocument.status == "confirmed")
        .order_by(UploadedDocument.id.desc())
        .limit(1)
    )
    if document is None:
        return None
    path = config.uploads_dir / document.stored_name
    return (document.original_name, path) if path.is_file() else None


@router.get("")
def export_info(session: SessionDep, config: ConfigDep) -> ExportInfo:
    upload = _latest_upload(session, config)
    return ExportInfo(original_file=upload[0] if upload else None)


@router.get("/excel")
def export_excel(session: SessionDep, clock: ClockDep, tz: TimezoneDep) -> Response:
    now = clock.now_utc()
    filename = f"dayflow-{now.astimezone(tz):%Y-%m-%d}.xlsx"
    return Response(
        build_workbook(session, USER_ID, now, tz),
        media_type=XLSX,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/original")
def export_original(session: SessionDep, config: ConfigDep) -> FileResponse:
    upload = _latest_upload(session, config)
    if upload is None:
        raise HTTPException(404, "There is no imported file to download.")
    name, path = upload
    return FileResponse(path, media_type="application/octet-stream", filename=name)
