import hashlib
from datetime import date, timedelta
from pathlib import PurePath
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Response, UploadFile

from app.api.deps import USER_ID, ClockDep, ConfigDep, SessionDep, TimezoneDep
from app.api.views import DayLog, template_detail, template_summary
from app.models import UploadedDocument
from app.schemas.schedule import (
    DayResponse,
    DraftList,
    PreviewResponse,
    SaveScheduleRequest,
    TemplateDetail,
    TemplateSummary,
    ValidateResponse,
)
from app.services.audit import record_audit
from app.services.documents import DocumentError, parse_document
from app.services.schedule import plan as plan_store
from app.services.schedule import repository
from app.services.schedule.time_engine import day_view
from app.services.schedule.validation import has_errors, validate_drafts

router = APIRouter(prefix="/schedule")


def _day_response(session, clock, tz, day: date | None) -> DayResponse:
    now = clock.now_utc()
    today = now.astimezone(tz).date()
    day = day or today
    template = repository.get_active_template(session, USER_ID)
    specs = [repository.to_spec(a) for a in template.activities] if template else []
    moves = plan_store.load_moves(session, USER_ID, day - timedelta(days=1), day)
    occurrences = day_view(specs, day, tz, moves)
    reported = DayLog(session, USER_ID, day)
    return DayResponse(
        date=day,
        timezone=tz.key,
        schedule_name=template.name if template else None,
        items=[reported.item(o, now, tz) for o in occurrences],
        also_logged=reported.unscheduled(occurrences, tz),
    )


@router.get("/today")
def today_schedule(session: SessionDep, clock: ClockDep, tz: TimezoneDep) -> DayResponse:
    return _day_response(session, clock, tz, None)


@router.get("/day")
def day_schedule(date: date, session: SessionDep, clock: ClockDep, tz: TimezoneDep) -> DayResponse:
    if not 2000 <= date.year <= 2100:
        raise HTTPException(422, "Date is out of range.")
    return _day_response(session, clock, tz, date)


@router.get("/original")
def original_schedule(session: SessionDep) -> TemplateDetail | None:
    template = repository.get_active_template(session, USER_ID)
    return template_detail(template) if template else None


@router.get("/templates")
def templates(session: SessionDep) -> list[TemplateSummary]:
    return [template_summary(t) for t in repository.list_templates(session, USER_ID)]


def _require_valid(request: SaveScheduleRequest) -> None:
    issues = validate_drafts(request.activities)
    if has_errors(issues):
        raise HTTPException(
            422,
            {
                "message": "Fix the highlighted problems before saving.",
                "issues": [i.model_dump() for i in issues],
            },
        )


@router.post("/templates", status_code=201)
def save_manual(request: SaveScheduleRequest, session: SessionDep) -> TemplateDetail:
    _require_valid(request)
    template = repository.save_new_version(
        session, USER_ID, request.name, request.activities, source="manual"
    )
    session.commit()
    return template_detail(template)


@router.post("/templates/{template_id}/activate")
def activate(template_id: int, session: SessionDep) -> TemplateDetail:
    template = repository.activate_template(session, USER_ID, template_id)
    if template is None:
        raise HTTPException(404, "Schedule version not found.")
    session.commit()
    return template_detail(template)


@router.post("/validate")
def validate(request: DraftList) -> ValidateResponse:
    return ValidateResponse(issues=validate_drafts(request.activities))


@router.post("/import")
def import_file(file: UploadFile, session: SessionDep, config: ConfigDep) -> PreviewResponse:
    """Parse a file for review. The schedule does not change until it is confirmed."""
    data = file.file.read(config.max_upload_bytes + 1)
    if len(data) > config.max_upload_bytes:
        limit = config.max_upload_bytes // (1024 * 1024)
        raise HTTPException(413, f"The file is larger than {limit} MB.")
    filename = PurePath(file.filename or "upload").name[:255]

    try:
        parsed = parse_document(filename, data)
    except DocumentError as exc:
        raise HTTPException(422, str(exc)) from None

    stored_name = f"{uuid4().hex}.{parsed.file_type}"
    config.uploads_dir.mkdir(parents=True, exist_ok=True)
    (config.uploads_dir / stored_name).write_bytes(data)

    issues = validate_drafts(parsed.activities)
    document = UploadedDocument(
        user_id=USER_ID,
        original_name=filename,
        stored_name=stored_name,
        file_type=parsed.file_type,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        status="previewed",
        preview={
            "activities": [a.model_dump() for a in parsed.activities],
            "parse_notes": [i.model_dump() for i in parsed.issues],
        },
    )
    session.add(document)
    session.commit()
    return PreviewResponse(
        document_id=document.id,
        filename=filename,
        file_type=parsed.file_type,
        activities=parsed.activities,
        parse_notes=parsed.issues,
        issues=issues,
    )


def _pending_document(session, document_id: int) -> UploadedDocument:
    document = session.get(UploadedDocument, document_id)
    if document is None or document.user_id != USER_ID:
        raise HTTPException(404, "Import not found.")
    if document.status != "previewed":
        raise HTTPException(409, f"This import was already {document.status}.")
    return document


@router.post("/import/{document_id}/confirm", status_code=201)
def confirm_import(
    document_id: int, request: SaveScheduleRequest, session: SessionDep
) -> TemplateDetail:
    document = _pending_document(session, document_id)
    _require_valid(request)
    template = repository.save_new_version(
        session,
        USER_ID,
        request.name,
        request.activities,
        source=document.file_type,
        document_id=document.id,
    )
    document.status = "confirmed"
    session.commit()
    return template_detail(template)


@router.delete("/import/{document_id}", status_code=204)
def discard_import(document_id: int, session: SessionDep, config: ConfigDep) -> Response:
    document = _pending_document(session, document_id)
    document.status = "discarded"
    document.preview = None
    record_audit(session, USER_ID, "import.discarded", "uploaded_document", document.id)
    session.commit()
    (config.uploads_dir / document.stored_name).unlink(missing_ok=True)
    return Response(status_code=204)
