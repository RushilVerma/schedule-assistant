"""Persistence for schedule versions. Callers own the transaction."""

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import ScheduleActivity, ScheduleTemplate
from app.services.audit import record_audit
from app.services.schedule.domain import ActivityDraft, normalize_recurrence, parse_hhmm
from app.services.schedule.time_engine import ActivitySpec


def get_active_template(session: Session, user_id: int) -> ScheduleTemplate | None:
    return session.scalar(
        select(ScheduleTemplate).where(
            ScheduleTemplate.user_id == user_id, ScheduleTemplate.is_active
        )
    )


def list_templates(session: Session, user_id: int) -> list[ScheduleTemplate]:
    return list(
        session.scalars(
            select(ScheduleTemplate)
            .where(ScheduleTemplate.user_id == user_id)
            .order_by(ScheduleTemplate.id.desc())
        )
    )


def active_specs(session: Session, user_id: int) -> list[ActivitySpec]:
    template = get_active_template(session, user_id)
    return [] if template is None else [to_spec(a) for a in template.activities]


def to_spec(activity: ScheduleActivity) -> ActivitySpec:
    return ActivitySpec(
        activity_id=activity.id,
        name=activity.name,
        category=activity.category,
        start=activity.start_time,
        end=activity.end_time,
        priority=activity.priority,
        flexibility=activity.flexibility,
        recurrence=activity.recurrence,
        description=activity.description,
        notes=activity.notes,
    )


def _deactivate_all(session: Session, user_id: int) -> None:
    session.execute(
        update(ScheduleTemplate)
        .where(ScheduleTemplate.user_id == user_id, ScheduleTemplate.is_active)
        .values(is_active=False)
    )


def save_new_version(
    session: Session,
    user_id: int,
    name: str,
    drafts: list[ActivityDraft],
    source: str,
    document_id: int | None = None,
) -> ScheduleTemplate:
    """Store validated drafts as a new active version. Earlier versions are kept."""
    previous = get_active_template(session, user_id)
    previous_id = previous.id if previous else None
    _deactivate_all(session, user_id)

    ordered = sorted(drafts, key=lambda d: parse_hhmm(d.start_time))
    template = ScheduleTemplate(
        user_id=user_id,
        name=name,
        source=source,
        document_id=document_id,
        is_active=True,
        activities=[
            ScheduleActivity(
                name=d.name.strip(),
                category=d.category,
                start_time=parse_hhmm(d.start_time),
                end_time=parse_hhmm(d.end_time),
                priority=d.priority,
                flexibility=d.flexibility,
                recurrence=normalize_recurrence(d.recurrence),
                description=d.description.strip(),
                notes=d.notes.strip(),
                position=position,
            )
            for position, d in enumerate(ordered)
        ],
    )
    session.add(template)
    session.flush()
    record_audit(
        session,
        user_id,
        "schedule.saved",
        "schedule_template",
        template.id,
        {"source": source, "activities": len(drafts), "previous_template_id": previous_id},
    )
    return template


def activate_template(session: Session, user_id: int, template_id: int) -> ScheduleTemplate | None:
    template = session.get(ScheduleTemplate, template_id)
    if template is None or template.user_id != user_id:
        return None
    previous = get_active_template(session, user_id)
    _deactivate_all(session, user_id)
    template.is_active = True
    session.flush()
    record_audit(
        session,
        user_id,
        "schedule.activated",
        "schedule_template",
        template.id,
        {"previous_template_id": previous.id if previous else None},
    )
    return template
