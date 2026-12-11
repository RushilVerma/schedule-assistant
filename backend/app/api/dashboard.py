from fastapi import APIRouter

from app.api.deps import USER_ID, ClockDep, SessionDep, SettingsDep, TimezoneDep
from app.api.views import DayLog
from app.schemas.schedule import DashboardResponse
from app.services.schedule import plan as plan_store
from app.services.schedule import repository
from app.services.schedule.time_engine import snapshot

router = APIRouter()


def greeting_for(hour: int) -> str:
    if hour < 5:
        return "Up late"
    if hour < 12:
        return "Good morning"
    if hour < 17:
        return "Good afternoon"
    return "Good evening"


@router.get("/dashboard")
def dashboard(
    session: SessionDep, clock: ClockDep, tz: TimezoneDep, settings: SettingsDep
) -> DashboardResponse:
    template = repository.get_active_template(session, USER_ID)
    specs = [repository.to_spec(a) for a in template.activities] if template else []
    now = clock.now_utc()
    local = now.astimezone(tz)
    moves = plan_store.moves_around(session, USER_ID, local.date())
    state = snapshot(specs, now, tz, moves)

    reported = DayLog(session, USER_ID, state.today)

    def item(o):
        return reported.item(o, state.now, tz)

    return DashboardResponse(
        now=local,
        date=state.today,
        timezone=tz.key,
        greeting=greeting_for(local.hour),
        display_name=settings.display_name,
        schedule_name=template.name if template else None,
        current=[item(o) for o in state.current],
        next=item(state.next) if state.next else None,
        today=[item(o) for o in state.day],
        also_logged=reported.unscheduled(state.day, tz),
        left_out=plan_store.left_out(session, USER_ID, state.today),
        planned_minutes=state.planned_minutes,
        elapsed_minutes=state.elapsed_minutes,
        remaining_minutes=state.remaining_minutes,
    )
