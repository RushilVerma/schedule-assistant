"""One chat turn: understand, record, rearrange, reply. Yields (event, data) as it goes."""

from collections.abc import Iterator

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.clock import Clock
from app.models import Message
from app.services.ai.provider import GenerationOptions, ModelProvider, ProviderError
from app.services.chat.adjust import Result, rearrange, run_command, what_next
from app.services.chat.apply import Outcome, apply_updates
from app.services.chat.commands import parse_command
from app.services.chat.context import Today, facts, load_today, schedule_lines
from app.services.chat.understand import (
    SCHEMA,
    UnreadableReply,
    extraction_messages,
    parse_interpretation,
)
from app.services.settings import Settings

HISTORY_MESSAGES = 6
UNREADABLE = "I couldn't work out what to record from that. Which activity do you mean?"

PERSONA = """You are DayFlow, a personal mentor inside the user's schedule app. Talk like a \
sensible friend: supportive when they make progress, direct when important work keeps slipping, \
practical when the day goes off track.

Rules:
- Reply in one to three short sentences of plain text.
- Use only the facts below. Never invent a time, an activity or progress.
- Rest and games are fine. Do not scold, and do not guess why something was missed.
- If an important activity was skipped repeatedly, ask about it plainly.
- No artificial praise.
- You only know whether something was recorded as done, started or skipped. Never say how much \
of it is left.
- Nothing was recorded or changed by this message, so never say that you saved or moved anything.

Facts:
{facts}"""


def converse(
    session_factory: sessionmaker[Session],
    provider: ModelProvider,
    settings: Settings,
    clock: Clock,
    tz,
    user_id: int,
    conversation_id: int,
    message_id: int,
    text: str,
) -> Iterator[tuple[str, dict]]:
    def options(temperature: float, max_tokens: int) -> GenerationOptions:
        return GenerationOptions(settings.num_ctx, temperature, settings.cpu_only, max_tokens)

    reply = ""
    with session_factory() as session:
        history = list(
            session.scalars(
                select(Message)
                .where(Message.conversation_id == conversation_id, Message.id < message_id)
                .order_by(Message.id.desc())
                .limit(HISTORY_MESSAGES)
            )
        )[::-1]
        try:
            yield "status", {"stage": "reading"}
            today = load_today(session, user_id, clock.now_utc(), tz)
            written = None  # a reply composed by code, whenever something changed
            if command := parse_command(text):
                result = run_command(session, user_id, command, today, message_id)
                outcome = Outcome(actions=result.actions)
                written = result.reply
            else:
                messages = extraction_messages(
                    schedule_lines(today), today.now.strftime("%H:%M"), text, _recent(today)
                )
                # So that "yes" or "the second one" makes sense after a question.
                if history and history[-1].role == "assistant":
                    if history[-1].content.endswith("?"):
                        messages.insert(1, {"role": "assistant", "content": history[-1].content})
                raw = provider.complete_json(settings.model, messages, SCHEMA, options(0.0, 600))
                try:
                    interpretation = parse_interpretation(raw)
                except UnreadableReply:
                    outcome = Outcome(question=UNREADABLE)
                else:
                    outcome = apply_updates(
                        session, user_id, text, interpretation, today, message_id
                    )
                    after = load_today(session, user_id, clock.now_utc(), tz)
                    if changed := _adjust(session, user_id, outcome, after, message_id):
                        written = _announce(outcome, changed)
                        outcome.actions += changed.actions
            session.commit()
            yield "recorded", {"actions": outcome.actions}

            if written is None and outcome.actions:
                # A small model gets times and statuses wrong, so the app confirms these itself.
                fresh = load_today(session, user_id, clock.now_utc(), tz)
                written = _announce(outcome, Result(what_next(fresh)))

            if written is not None:
                reply = written
                yield "token", {"text": reply}
            elif outcome.question:
                reply = outcome.question
                yield "token", {"text": reply}
            else:
                fresh = load_today(session, user_id, clock.now_utc(), tz)
                summary = facts(fresh)
                conversation = [{"role": "system", "content": PERSONA.format(facts=summary)}]
                conversation += [{"role": m.role, "content": m.content} for m in history]
                conversation.append({"role": "user", "content": text})
                for chunk in provider.chat_stream(
                    settings.model, conversation, options(settings.temperature, 220)
                ):
                    if chunk.text:
                        reply += chunk.text
                        yield "token", {"text": chunk.text}
        except ProviderError as exc:
            yield "error", {"message": str(exc)}
            return
        finally:
            # Keep whatever was said, even if the browser disconnected mid-reply.
            if reply.strip():
                session.add(
                    Message(
                        conversation_id=conversation_id,
                        role="assistant",
                        content=reply.strip(),
                        model=settings.model,
                    )
                )
                session.commit()
    yield "done", {}


def _recent(today: Today) -> str:
    logs = [log for log in today.logs if log.schedule_date == today.state.today]
    if not logs:
        return ""
    latest = max(logs, key=lambda log: log.updated_at)
    return f"{latest.name} ({latest.status.replace('_', ' ')})"


def _adjust(
    session: Session, user_id: int, outcome: Outcome, today: Today, message_id: int
) -> Result | None:
    """Rearrange the day if the message calls for it. None means there is nothing to say."""
    asked = outcome.replan or outcome.later or outcome.pinned
    how = {}
    if outcome.pinned:
        how["pinned"] = outcome.pinned
    if outcome.later:
        how["later"] = outcome.later
    if outcome.lost:
        how["lost"] = outcome.lost
    elif outcome.replan:
        how["lost"] = (today.lost_since(today.state.now), today.state.now)
    if not how:
        return None
    result = rearrange(session, user_id, today, message_id, **how)
    # If nothing had to move and nobody asked, there is no need to mention it.
    return result if result.actions or asked else None


def _announce(outcome: Outcome, then: Result) -> str:
    """What was recorded, followed by what it means for the rest of the day."""
    parts = []
    recorded = [a["summary"] for a in outcome.actions if a.get("kind") != "plan"]
    if recorded:
        parts.append(f"Got it: {'; '.join(recorded)}.")
    parts.append(then.reply)
    if outcome.question:
        parts.append(outcome.question)
    return "\n\n".join(parts)
