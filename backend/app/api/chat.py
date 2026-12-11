from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, StringConstraints
from sqlalchemy import select

from app.api.activities import ActionResponse
from app.api.ai import sse
from app.api.deps import USER_ID, ClockDep, ProviderDep, SessionDep, SettingsDep, TimezoneDep
from app.models import ActivityEvent, Conversation, Message, PlanChange
from app.services.ai.provider import ProviderError, same_model
from app.services.chat.pipeline import converse

router = APIRouter(prefix="/chat")
HISTORY_LIMIT = 100


class ChatRequest(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class ChatMessage(BaseModel):
    id: int
    role: str
    content: str
    created_at: datetime
    actions: list[ActionResponse]


def _conversation(session) -> Conversation:
    """There is one ongoing conversation."""
    conversation = session.scalar(
        select(Conversation).where(Conversation.user_id == USER_ID).order_by(Conversation.id.desc())
    )
    if conversation is None:
        conversation = Conversation(user_id=USER_ID)
        session.add(conversation)
        session.flush()
    return conversation


@router.get("/messages")
def history(session: SessionDep) -> list[ChatMessage]:
    messages = list(
        session.scalars(
            select(Message)
            .join(Conversation)
            .where(Conversation.user_id == USER_ID)
            .order_by(Message.id.desc())
            .limit(HISTORY_LIMIT)
        )
    )[::-1]
    events = session.scalars(
        select(ActivityEvent)
        .where(ActivityEvent.payload["message_id"].as_integer().in_([m.id for m in messages]))
        .order_by(ActivityEvent.id)
    )
    actions: dict[int, list[ActionResponse]] = {}
    for e in events:
        actions.setdefault(e.payload["message_id"], []).append(
            ActionResponse(event_id=e.id, summary=e.payload["summary"], undone=e.payload["undone"])
        )
    changes = session.scalars(
        select(PlanChange)
        .where(PlanChange.message_id.in_([m.id for m in messages]))
        .order_by(PlanChange.id)
    )
    for change in changes:
        actions.setdefault(change.message_id, []).append(
            ActionResponse(
                event_id=change.id, summary=change.summary, undone=change.undone, kind="plan"
            )
        )
    return [
        ChatMessage(
            id=m.id,
            role=m.role,
            content=m.content,
            created_at=m.created_at,
            actions=actions.get(m.id, []),
        )
        for m in messages
    ]


@router.post("")
def chat(
    body: ChatRequest,
    request: Request,
    session: SessionDep,
    provider: ProviderDep,
    settings: SettingsDep,
    clock: ClockDep,
    tz: TimezoneDep,
) -> StreamingResponse:
    """Streams: status, recorded, token (repeated), then done or error."""
    try:
        installed = provider.installed_models()
    except ProviderError:
        raise HTTPException(
            503, "Ollama is not running. You can still mark activities with the buttons."
        ) from None
    if not any(same_model(m.name, settings.model) for m in installed):
        raise HTTPException(404, f"'{settings.model}' is not installed. Pick one in Settings.")

    conversation = _conversation(session)
    message = Message(conversation_id=conversation.id, role="user", content=body.message)
    session.add(message)
    session.commit()

    events = converse(
        request.app.state.session_factory,
        provider,
        settings,
        clock,
        tz,
        USER_ID,
        conversation.id,
        message.id,
        body.message,
    )
    return StreamingResponse(
        (sse(event, data) for event, data in events),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache"},
    )
