"""Asks the model what a message means. The answer is untrusted and validated here."""

import json
from typing import Literal, get_args

from pydantic import BaseModel, ValidationError, field_validator

from app.services.schedule.domain import CATEGORIES

Intent = Literal[
    "start_activity",
    "complete_activity",
    "partial_activity",
    "skip_activity",
    "postpone_activity",
    "log_achievement",
    "add_activity",
    "reschedule",
    "ask_recommendation",
    "general_chat",
]
MAX_UPDATES = 5


class Update(BaseModel):
    intent: Intent
    activity_name: str = ""
    category: str = "other"
    duration_minutes: int | None = None
    completion_percentage: int | None = None
    event_time: str | None = None
    notes: str = ""
    confidence: float = 1.0
    requires_confirmation: bool = False

    @field_validator("category", mode="before")
    @classmethod
    def known_category(cls, value):
        return value if value in CATEGORIES else "other"

    @field_validator("activity_name", "notes", mode="before")
    @classmethod
    def short_text(cls, value):
        return " ".join(str(value or "").split())[:200]


class Interpretation(BaseModel):
    updates: list[Update] = []
    clarification: str | None = None


class UnreadableReply(Exception):
    pass


def _nullable(kind: str) -> dict:
    return {"type": [kind, "null"]}


_UPDATE_PROPERTIES = {
    "intent": {"type": "string", "enum": list(get_args(Intent))},
    "activity_name": {"type": "string"},
    "category": {"type": "string", "enum": list(CATEGORIES)},
    "event_time": _nullable("string"),
    "duration_minutes": _nullable("integer"),
    "completion_percentage": _nullable("integer"),
    "notes": {"type": "string"},
    "confidence": {"type": "number"},
    "requires_confirmation": {"type": "boolean"},
}

SCHEMA = {
    "type": "object",
    "properties": {
        "updates": {
            "type": "array",
            "maxItems": MAX_UPDATES,
            "items": {
                "type": "object",
                "properties": _UPDATE_PROPERTIES,
                "required": list(_UPDATE_PROPERTIES),
            },
        },
        "clarification": _nullable("string"),
    },
    "required": ["updates", "clarification"],
}

_INSTRUCTIONS = """You convert one message from the user of a daily schedule app into JSON. \
You do not chat.

Today's schedule:
{schedule}

The time now is {time}.{recent}

Make one entry in "updates" for each thing the message reports.
intent is one of:
- start_activity: they are starting it, or doing it now
- complete_activity: they did it or finished it (waking up counts; so does saying they \
applied, submitted, sent or solved something)
- partial_activity: they did only part of it
- skip_activity: they did not do it, or will not
- postpone_activity: they will do it later or another day
- log_achievement: they report something they accomplished
- add_activity: they did something that is not on the schedule at that time, such as gaming \
in the afternoon when gaming is only scheduled at night
- reschedule: they ask to change or rearrange the times
- ask_recommendation: they ask what they should do
- general_chat: anything else, including greetings

activity_name: copy the name from the schedule exactly when the message refers to it. \
Otherwise use the user's own short words.
event_time ("HH:MM"), duration_minutes, completion_percentage: only what the message says, \
else null.
notes: useful detail from the message, else "".
confidence: 0 to 1.
requires_confirmation: true only if you are unsure the user really means it happened.
clarification: null, unless you cannot tell which activity they mean; then one short question, \
with "updates" empty.

Reply with only JSON in this shape:
{{"updates": [{{"intent": "complete_activity", "activity_name": "...", "category": "other", \
"event_time": null, "duration_minutes": null, "completion_percentage": null, "notes": "", \
"confidence": 0.9, "requires_confirmation": false}}], "clarification": null}}"""


def extraction_messages(
    schedule: str, time: str, message: str, recent: str = ""
) -> list[dict[str, str]]:
    recent = f"\nThe last thing recorded was: {recent}." if recent else ""
    system = _INSTRUCTIONS.format(schedule=schedule, time=time, recent=recent)
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": message},
    ]


def parse_interpretation(text: str) -> Interpretation:
    """Accepts JSON with stray text around it; drops entries that are not valid."""
    start, end = text.find("{"), text.rfind("}")
    try:
        data = json.loads(text[start : end + 1])
        raw_updates = data.get("updates") or []
        clarification = data.get("clarification")
    except (ValueError, AttributeError) as exc:
        raise UnreadableReply from exc

    updates = []
    for item in raw_updates[:MAX_UPDATES] if isinstance(raw_updates, list) else []:
        try:
            updates.append(Update.model_validate(item))
        except ValidationError:
            continue
    if raw_updates and not updates:
        raise UnreadableReply
    if not isinstance(clarification, str) or clarification.strip().lower() in ("", "null", "none"):
        clarification = None
    return Interpretation(updates=updates, clarification=clarification)
