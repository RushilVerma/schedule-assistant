"""The conversational engine, with a scripted model.

The script stands in for what a real model might answer, including answers that
are wrong, so these tests cover what the app does with them. Letters refer to the
test scenarios in the specification.
"""

import json
from datetime import date, datetime, time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import create_app
from app.models import ActivityLog
from app.services.ai.provider import ChatChunk, ProviderError, ProviderUnavailable
from app.services.chat.evidence import stated_duration, stated_percentage, stated_time
from app.services.chat.matching import find_occurrence
from app.services.chat.understand import UnreadableReply, parse_interpretation
from app.services.schedule.time_engine import ActivitySpec, occurrences_on
from conftest import IST, FakeProvider

API = "/api/v1"
NOW = datetime(2026, 12, 11, 10, 0, tzinfo=IST)  # the same instant the clock fixture uses

SCHEDULE = [
    ("Wake up", "routine", "07:00", "07:15", "high"),
    ("Workout", "health", "07:15", "08:15", "high"),
    ("Coding question", "learning", "09:30", "11:00", "high"),
    ("News", "learning", "11:00", "11:30", "medium"),
    ("Lunch", "meals", "13:00", "14:00", "medium"),
    ("Job search", "career", "14:00", "16:00", "high"),
    ("Streaming", "leisure", "20:00", "22:00", "low"),
    ("Sleep", "sleep", "23:00", "07:00", "high"),
]


def update(intent, name="", **extra):
    return {
        "intent": intent,
        "activity_name": name,
        "category": "other",
        "event_time": None,
        "duration_minutes": None,
        "completion_percentage": None,
        "notes": "",
        "confidence": 0.95,
        "requires_confirmation": False,
        **extra,
    }


def understood(*updates, clarification=None) -> str:
    return json.dumps({"updates": list(updates), "clarification": clarification})


class ScriptedModel(FakeProvider):
    def __init__(self) -> None:
        super().__init__()
        self.interpretations: list[str] = []
        self.reply = "Noted."
        self.extraction_prompts: list[list[dict]] = []
        self.reply_prompts: list[list[dict]] = []
        self.offline = False
        self.fail_reply = False

    def installed_models(self):
        if self.offline:
            raise ProviderUnavailable("Cannot reach Ollama.")
        return super().installed_models()

    def complete_json(self, model, messages, schema, options):
        self.extraction_prompts.append(messages)
        return self.interpretations.pop(0)

    def chat_stream(self, model, messages, options):
        self.reply_prompts.append(messages)
        if self.fail_reply:
            raise ProviderError("out of memory")
        yield ChatChunk(self.reply)
        yield ChatChunk(done=True)


@pytest.fixture
def model():
    return ScriptedModel()


@pytest.fixture
def chat(config, clock, model):
    app = create_app(config, clock=clock, provider_factory=lambda _url: model, gpu_probe=lambda: [])
    with TestClient(app) as client:
        client.put(f"{API}/settings", json={"timezone": "Asia/Kolkata"})
        activities = [
            {"name": n, "category": c, "start_time": s, "end_time": e, "priority": p}
            for n, c, s, e, p in SCHEDULE
        ]
        saved = client.post(
            f"{API}/schedule/templates", json={"name": "My day", "activities": activities}
        )
        assert saved.status_code == 201
        yield client


def say(client, model, message, interpretation):
    """Send a message; returns {event name: [data, ...]}."""
    model.interpretations[:] = [interpretation]  # plain requests never read it
    response = client.post(f"{API}/chat", json={"message": message})
    assert response.status_code == 200, response.text
    events: dict[str, list] = {}
    for block in response.text.strip().split("\n\n"):
        name_line, data_line = block.split("\n", 1)
        events.setdefault(name_line.removeprefix("event: "), []).append(
            json.loads(data_line.removeprefix("data: "))
        )
    return events


def reply_text(events) -> str:
    return "".join(e["text"] for e in events.get("token", []))


def recorded(events) -> list[str]:
    return [a["summary"] for a in events["recorded"][0]["actions"]]


def dashboard(client):
    return client.get(f"{API}/dashboard").json()


def item(client, name, day=date(2026, 12, 11)):
    items = dashboard(client)["today"]
    return next(i for i in items if i["name"] == name and i["schedule_date"] == day.isoformat())


def logs(client) -> list[ActivityLog]:
    with client.app.state.session_factory() as session:
        return list(session.scalars(select(ActivityLog).order_by(ActivityLog.id)))


def local(value: datetime | None):
    return value.astimezone(IST).time() if value else None


# --- Reading facts out of the user's own words ---


def test_a_stated_clock_time_is_used():
    when = stated_time("woke up at 9", "09:00", True, NOW, NOW.replace(hour=7))
    assert (when.day, when.hour, when.minute) == (11, 9, 0)


def test_an_evening_hour_mentioned_in_the_morning_means_last_night():
    planned = datetime(2026, 12, 10, 23, 0, tzinfo=IST)
    when = stated_time("slept at 11", "23:00", True, NOW, planned)
    assert (when.day, when.hour) == (10, 23)


@pytest.mark.parametrize(
    "message", ["I finished my workout", "solved two problems", "did 3 questions", "gym done"]
)
def test_a_time_the_user_never_said_is_not_accepted(message):
    assert stated_time(message, "08:15", True, NOW, None) is None


def test_saying_now_means_now():
    assert stated_time("starting the gym now", None, True, NOW, None) == NOW


@pytest.mark.parametrize(
    "message, minutes",
    [
        ("played for two hours", 120),
        ("read for half an hour", 30),
        ("coded for 1 hour 30 minutes", 90),
        ("walked 45 mins", 45),
        ("worked 1.5 hours", 90),
        ("solved 2 problems", None),
    ],
)
def test_durations_come_from_the_message(message, minutes):
    assert stated_duration(message, None, True) == minutes


def test_percentages_come_from_the_message():
    assert stated_percentage("got about 70% done", None) == 70
    assert stated_percentage("did half of it", None) == 50
    assert stated_percentage("did some of it", 40) is None


# --- Matching what they said to the schedule ---


def occurrences():
    specs = [
        ActivitySpec(i, n, c, time.fromisoformat(s), time.fromisoformat(e), p, "flexible", "daily")
        for i, (n, c, s, e, p) in enumerate(SCHEDULE, start=1)
    ]
    return occurrences_on(specs, NOW.date(), IST)


@pytest.mark.parametrize(
    "said, expected",
    [
        ("gym", "Workout"),
        ("leetcode problems", "Coding question"),
        ("job applications", "Job search"),
        ("lunch", "Lunch"),
        ("Valorant", None),
        ("laundry", None),
    ],
)
def test_everyday_words_find_the_right_block(said, expected):
    found = find_occurrence(said, said, occurrences(), NOW, claims_it_happened=False)
    assert (found.activity.name if found else None) == expected


def test_model_output_with_extra_text_is_still_read_and_junk_is_not():
    wrapped = "Sure!\n" + understood(update("complete_activity", "Workout")) + "\n"
    assert parse_interpretation(wrapped).updates[0].activity_name == "Workout"
    for junk in ("", "I think you finished it", '{"updates": [{"intent": "delete_everything"}]}'):
        with pytest.raises(UnreadableReply):
            parse_interpretation(junk)


# --- Conversations ---


def test_completing_something_updates_the_schedule(chat, model):
    events = say(chat, model, "gym done", understood(update("complete_activity", "Workout")))

    assert recorded(events) == ["Workout: done"]
    assert reply_text(events).startswith(
        "Got it: Workout: done.\n\nRight now: Coding question, until 11:00."
    )
    assert model.reply_prompts == []  # the app confirms it, so it cannot get it wrong
    assert "done" in events
    assert item(chat, "Workout")["log_status"] == "completed"


def test_scenario_b_solved_coding_problems(chat, model):
    events = say(
        chat,
        model,
        "I solved two coding problems",
        understood(
            update("log_achievement", "Coding question", notes="Solved two coding problems")
        ),
    )

    assert recorded(events) == ["Coding question: done"]
    assert item(chat, "Coding question")["log_status"] == "completed"
    assert logs(chat)[0].notes == "Solved two coding problems"


def test_scenario_c_leisure_is_recorded_as_leisure(chat, model):
    events = say(
        chat,
        model,
        "I played Valorant for an hour",
        understood(update("add_activity", "Valorant", category="leisure", duration_minutes=60)),
    )

    assert recorded(events)[0] == "Valorant: done (60 min)"
    [extra] = dashboard(chat)["also_logged"]
    assert (extra["name"], extra["category"], extra["duration_minutes"]) == (
        "Valorant",
        "leisure",
        60,
    )
    assert all(i["log_status"] is None for i in dashboard(chat)["today"])
    # The hour came out of the coding block, so that gets a new time.
    assert recorded(events)[1].startswith("Today's plan:")
    assert item(chat, "Coding question")["moved_from"] == "09:30"
    assert model.reply_prompts == []  # the app describes its own change


def test_leisure_is_not_filed_under_a_block_that_has_not_started(chat, model):
    say(
        chat,
        model,
        "I played Valorant for an hour",
        understood(update("complete_activity", "Streaming", category="leisure")),
    )

    assert item(chat, "Streaming")["log_status"] is None
    assert dashboard(chat)["also_logged"][0]["category"] == "leisure"


def test_scenario_e_advice_uses_the_time_now_and_the_rest_of_the_day(chat, model, clock):
    morning = reply_text(say(chat, model, "what should I do now?", ""))
    assert "Right now: Coding question, until 11:00." in morning

    clock.instant = datetime(2026, 12, 11, 13, 30, tzinfo=IST).astimezone(clock.instant.tzinfo)
    afternoon = reply_text(say(chat, model, "what next?", ""))
    assert "Right now: Lunch, until 14:00." in afternoon
    assert "14:00 Job search" in afternoon
    assert logs(chat) == []
    assert model.extraction_prompts == []  # worked out by the app, so never wrong


def test_an_open_question_gives_the_model_current_facts(chat, model):
    say(chat, model, "any advice for me?", understood(update("ask_recommendation")))
    facts = model.reply_prompts[-1][0]["content"]
    assert "Now: Friday 11 December, 10:00." in facts
    assert "Best thing to do now: Coding question (09:30-11:00)." in facts


def test_advice_skips_what_is_already_done(chat, model):
    events = say(
        chat, model, "coding done", understood(update("complete_activity", "Coding question"))
    )
    assert "Next: News at 11:00." in reply_text(events)
    assert "Next: News at 11:00." in reply_text(say(chat, model, "what now?", ""))

    say(chat, model, "any advice for me?", understood(update("ask_recommendation")))
    assert "Best thing to do now: News (11:00-11:30)." in model.reply_prompts[-1][0]["content"]


def test_scenario_g_without_ollama_chat_says_so_and_buttons_still_work(chat, model):
    model.offline = True

    response = chat.post(f"{API}/chat", json={"message": "gym done"})
    assert response.status_code == 503
    assert "buttons" in response.json()["detail"]

    workout = item(chat, "Workout")
    manual = chat.post(
        f"{API}/activities",
        json={
            "activity_id": workout["activity_id"],
            "date": workout["schedule_date"],
            "status": "completed",
        },
    )
    assert manual.status_code == 201
    assert item(chat, "Workout")["log_status"] == "completed"
    assert logs(chat)[0].actual_end is None  # pressing "done" does not say when


def test_scenario_j_no_time_is_invented_even_if_the_model_offers_one(chat, model):
    events = say(
        chat,
        model,
        "I finished my workout",
        understood(
            update("complete_activity", "Workout", event_time="08:15", duration_minutes=60)
        ),
    )

    assert recorded(events) == ["Workout: done"]
    [log] = logs(chat)
    assert (log.actual_start, log.actual_end, log.duration_minutes) == (None, None, None)


def test_waking_late_records_the_time_they_gave(chat, model):
    events = say(
        chat, model, "woke up at 9", understood(update("complete_activity", "Wake up"))
    )

    assert recorded(events)[0] == "Wake up: done at 09:00"
    assert local(logs(chat)[0].actual_start) == time(9, 0)
    # The workout was slept through, so it gets a new time.
    assert item(chat, "Workout")["moved_from"] == "07:15"


def test_one_message_can_report_several_things(chat, model):
    events = say(
        chat,
        model,
        "did the gym but skipped the news",
        understood(update("complete_activity", "Workout"), update("skip_activity", "News")),
    )

    assert recorded(events) == ["Workout: done", "News: skipped"]


def test_repeated_skips_are_pointed_out(chat, model):
    yesterday = chat.post(
        f"{API}/activities",
        json={
            "activity_id": item(chat, "Workout")["activity_id"],
            "date": "2026-12-10",
            "status": "skipped",
        },
    )
    assert yesterday.status_code == 201

    events = say(chat, model, "skipping the gym", understood(update("skip_activity", "Workout")))
    assert "You've skipped Workout 2 times this week." in reply_text(events)

    say(chat, model, "any advice for me?", understood(update("ask_recommendation")))
    assert "Skipped repeatedly in the last 7 days: Workout 2 times." in (
        model.reply_prompts[-1][0]["content"]
    )


@pytest.mark.parametrize(
    "interpretation, question",
    [
        (understood(clarification="The coding question or the design one?"), "coding question"),
        (understood(update("complete_activity", "Workout", confidence=0.2)), "mark Workout"),
        (understood(update("skip_activity", "that thing")), "Which activity"),
        ("not json at all", "Which activity"),
    ],
)
def test_when_unsure_it_asks_and_records_nothing(chat, model, interpretation, question):
    events = say(chat, model, "done with it", interpretation)

    assert question in reply_text(events)
    assert recorded(events) == []
    assert logs(chat) == []
    assert model.reply_prompts == []  # no second model call just to ask


def test_a_follow_up_answer_includes_the_question_it_answers(chat, model):
    say(chat, model, "done with it", understood(clarification="Coding or news?"))
    say(chat, model, "news", understood(update("complete_activity", "News")))

    prompt = model.extraction_prompts[-1]
    assert {"role": "assistant", "content": "Coding or news?"} in prompt
    assert prompt[-1] == {"role": "user", "content": "news"}


def test_moving_something_changes_today_but_not_the_saved_schedule(chat, model):
    before = chat.get(f"{API}/schedule/original").json()

    events = say(chat, model, "move gym to 6pm", understood(update("reschedule", "Workout")))

    assert chat.get(f"{API}/schedule/original").json() == before
    assert logs(chat) == []
    assert item(chat, "Workout")["start_label"] == "18:00"
    assert "18:00–19:00 Workout" in reply_text(events)
    assert model.extraction_prompts == []  # a plain request needs no model


def test_undo_removes_the_record(chat, model):
    events = say(chat, model, "gym done", understood(update("complete_activity", "Workout")))
    event_id = events["recorded"][0]["actions"][0]["event_id"]
    assert item(chat, "Workout")["log_event_id"] == event_id

    assert chat.post(f"{API}/activities/events/{event_id}/undo").status_code == 200

    assert item(chat, "Workout")["log_status"] is None
    assert chat.post(f"{API}/activities/events/{event_id}/undo").status_code == 409
    assert chat.post(f"{API}/activities/events/9999/undo").status_code == 404


def test_undo_goes_back_one_step_newest_first(chat, model):
    first = say(chat, model, "starting the news", understood(update("start_activity", "News")))
    second = say(chat, model, "news done", understood(update("complete_activity", "News")))
    first_id = first["recorded"][0]["actions"][0]["event_id"]
    second_id = second["recorded"][0]["actions"][0]["event_id"]

    assert chat.post(f"{API}/activities/events/{first_id}/undo").status_code == 409
    assert chat.post(f"{API}/activities/events/{second_id}/undo").status_code == 200

    assert item(chat, "News")["log_status"] == "in_progress"
    assert local(logs(chat)[0].actual_start) == time(10, 0)
    assert len(logs(chat)) == 1


def test_history_is_kept_with_what_was_recorded(chat, model):
    say(chat, model, "gym done", understood(update("complete_activity", "Workout")))

    user, assistant = chat.get(f"{API}/chat/messages").json()

    assert (user["role"], user["content"]) == ("user", "gym done")
    assert [a["summary"] for a in user["actions"]] == ["Workout: done"]
    assert (assistant["role"], assistant["actions"]) == ("assistant", [])
    assert assistant["content"].startswith("Got it: Workout: done.")


def test_recording_does_not_depend_on_the_model_writing_a_reply(chat, model):
    model.fail_reply = True

    events = say(chat, model, "gym done", understood(update("complete_activity", "Workout")))

    assert recorded(events) == ["Workout: done"]
    assert "error" not in events
    assert item(chat, "Workout")["log_status"] == "completed"


def test_a_failed_reply_is_reported(chat, model):
    model.fail_reply = True

    events = say(chat, model, "hello", understood())

    assert events["error"] == [{"message": "out of memory"}]
    assert "done" not in events


def test_empty_messages_and_missing_models_are_rejected(chat):
    assert chat.post(f"{API}/chat", json={"message": "   "}).status_code == 422
    chat.put(f"{API}/settings", json={"model": "not-installed:1b"})
    response = chat.post(f"{API}/chat", json={"message": "hi"})
    assert response.status_code == 404
    assert chat.get(f"{API}/chat/messages").json() == []


@pytest.mark.parametrize(
    "body, status",
    [
        ({"activity_id": 999, "date": "2026-12-11", "status": "completed"}, 404),
        ({"activity_id": 1, "date": "2026-12-12", "status": "completed"}, 422),
        ({"activity_id": 1, "date": "2026-12-11", "status": "deleted"}, 422),
    ],
)
def test_manual_logging_rejects_bad_requests(chat, body, status):
    assert chat.post(f"{API}/activities", json=body).status_code == status
    assert logs(chat) == []
