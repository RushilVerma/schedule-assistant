from fastapi import APIRouter, HTTPException

from app.api.activities import ActionResponse
from app.api.deps import USER_ID, SessionDep
from app.services.activity.service import UndoError
from app.services.schedule import plan as plan_store

router = APIRouter(prefix="/plan")


@router.post("/changes/{change_id}/undo")
def undo_plan_change(change_id: int, session: SessionDep) -> ActionResponse:
    try:
        change = plan_store.undo_change(session, USER_ID, change_id)
    except UndoError as exc:
        raise HTTPException(404 if exc.missing else 409, str(exc)) from None
    session.commit()
    return ActionResponse(event_id=change.id, summary=change.summary, undone=True, kind="plan")
