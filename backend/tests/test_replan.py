"""Rearranging the day: the planner on its own, then through the chat."""

from datetime import datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.chat.commands import parse_command
from app.services.schedule.replan import replan
from app.services.schedule.time_engine import ActivitySpec, occurrences_on
from conftest import IST
from test_chat import (
    API,
    ScriptedModel,
    dashboard,
    item,
    logs,
    recorded,
    reply_text,
    say,
    understood,
    update,
)

# A day with no gaps from morning to bedtime, like a real timetable.
PACKED = [
    ("Wake up", "routine", "07:00", "07:15", "medium"),
    ("Workout", "health", "07:15", "08:15", "high"),
    ("Coding question", "learning", "08:15", "09:30", "high"),
    ("HLD study", "learning", "09:30", "11:30", "high"),
    ("Free hour", "leisure", "11:30", "12:30", "low"),
    ("Lunch", "routine", "12:30", "13:30", "medium"),
    ("Job search", "career", "13:30", "14:30", "high"),
    ("Networking", "career", "14:30", "15:00", "high"),
    ("Build project", "project", "15:00", "16:30", "high"),
    ("Recharge buffer", "rest", "16:30", "17:00", "medium"),
    ("Evening walk", "health", "17:00", "17:45", "high"),
    ("Friends", "social", "17:45", "18:30", "medium"),
    ("Flex hour", "routine", "18:30", "19:45", "medium"),
    ("Dinner", "routine", "19:45", "20:30", "medium"),
    ("Daily review", "rest", "20:30", "21:00", "medium"),
    ("Game streaming", "leisure", "21:00", "22:15", "low"),
    ("Wind-down", "rest", "22:15", "22:45", "medium"),
    ("Sleep", "sleep", "22:45", "07:00", "high"),
]
DAY = datetime(2026, 12, 11, tzinfo=IST).date()


def at(clock_time: str) -> datetime:
    return datetime.combine(DAY, time.fromisoformat(clock_time), IST)


def blocks(rows=PACKED, fixed=()):
    specs = [
        ActivitySpec(
            i,
            name,
            category,
            time.fromisoformat(start),
            time.fromisoformat(end),
            priority,
            "fixed" if category == "sleep" or name in fixed else "flexible",
            "daily",
        )
        for i, (name, category, start, end, priority) in enumerate(rows, start=1)
    ]
    return occurrences_on(specs, DAY, IST)


def named(day, name):
    return next(o for o in day if o.activity.name == name)


def planned(day, plan):
    """The day as it would be afterwards: {name: (start, end)}."""
    result = {o.activity.name: (o.starts_at, o.ends_at) for o in day}
    for change in plan.changes:
        name = change.occurrence.activity.name
        if change.starts_at:
            result[name] = (change.starts_at, change.ends_at)
        else:
            del result[name]
    return result


def run(day, now, statuses=None, **how):
    statuses = statuses or {}
    return replan(
        day, lambda o: statuses.get(o.activity.name), at(now), at("23:59"), **how
    )


def assert_possible(after, now):
    """Nothing overlaps from now on, and nothing runs into sleep."""
    ahead = sorted(
        (span, name) for name, span in after.items() if span[0] >= at(now) and name != "Sleep"
    )
    for (first, name), (second, other) in zip(ahead, ahead[1:]):
        assert first[1] <= second[0], f"{name} overlaps {other}"
    assert all(end <= at("22:45") for (_, end), _ in ahead)
    assert after["Sleep"][0] == at("22:45")


def test_lost_time_pushes_the_day_without_touching_sleep():
    day = blocks()
    plan = run(day, "14:30", lost=(at("11:30"), at("14:30")))
    after = planned(day, plan)

    # What was missed and matters comes first.
    assert after["Lunch"][0] == at("14:30")
    assert after["Lunch"][1] <= after["Job search"][0]
    assert after["Job search"][1] <= after["Networking"][0]
    assert_possible(after, "14:30")
    assert not plan.unfit


def test_leisure_and_buffers_give_up_time_before_important_work():
    day = blocks()
    after = planned(day, run(day, "14:30", lost=(at("11:30"), at("14:30"))))

    assert "Game streaming" not in after
    for name in ("Job search", "Networking", "Build project", "Evening walk"):
        original = named(day, name)
        assert after[name][1] - after[name][0] == original.ends_at - original.starts_at, name
    assert after["Dinner"][1] - after["Dinner"][0] >= timedelta(minutes=30)


def test_shortened_blocks_still_start_on_round_times():
    day = blocks()
    plan = run(day, "16:15", lost=(at("13:15"), at("16:15")))

    times = [t for c in plan.changes if c.starts_at for t in (c.starts_at, c.ends_at)]
    assert times
    assert all(t.minute % 5 == 0 for t in times), [f"{t:%H:%M}" for t in times]


def test_waking_very_late_still_gives_a_possible_day():
    day = blocks()
    plan = run(day, "11:00", lost=(at("00:00"), at("11:00")))
    after = planned(day, plan)

    assert after["Workout"][0] == at("11:00")
    assert_possible(after, "11:00")


def test_what_is_already_done_or_skipped_stays_put():
    day = blocks()
    plan = run(
        day,
        "14:30",
        {"Job search": "completed", "Networking": "skipped"},
        lost=(at("11:30"), at("14:30")),
    )
    changed = {c.occurrence.activity.name for c in plan.changes}

    assert not changed & {"Job search", "Networking"}


def test_fixed_blocks_never_move():
    day = blocks(fixed=("Build project",))
    plan = run(day, "14:30", lost=(at("11:30"), at("14:30")))
    after = planned(day, plan)

    assert after["Build project"] == (at("15:00"), at("16:30"))
    assert_possible(after, "14:30")


def test_important_work_is_reported_not_dropped_when_there_is_no_room():
    day = blocks()
    plan = run(day, "22:00", lost=(at("07:00"), at("22:00")))

    assert plan.unfit
    dropped = [c.occurrence for c in plan.changes if not c.starts_at]
    assert all(o.activity.priority != "high" for o in dropped)


def test_doing_something_later():
    day = blocks()
    after = planned(day, run(day, "13:00", later=named(day, "Job search")))

    # After the block that would have followed it.
    assert after["Job search"][0] == at("15:00")
    assert after["Networking"] == (at("14:30"), at("15:00"))
    assert_possible(after, "13:30")


def test_moving_to_a_time_makes_room_around_it():
    day = blocks()
    after = planned(day, run(day, "13:00", pinned=(named(day, "Evening walk"), at("15:00"))))

    assert after["Evening walk"] == (at("15:00"), at("15:45"))
    assert after["Build project"][0] >= at("15:45")
    assert_possible(after, "13:30")


def test_running_late_pushes_everything_back():
    day = blocks()
    after = planned(day, run(day, "13:00", delay=timedelta(minutes=30)))

    assert after["Job search"][0] == at("14:00")
    assert_possible(after, "14:00")


def test_nothing_moves_when_nothing_is_wrong():
    assert run(blocks(), "13:00").changes == []


@pytest.mark.parametrize(
    "message, kind",
    [
        ("what should I do now?", "next"),
        ("what's next", "next"),
        ("undo", "undo"),
        ("undo that", "undo"),
        ("That's wrong", "undo"),
        ("undo game streaming", "undo"),
        ("rearrange my day", "replan"),
        ("can you adjust the schedule?", "replan"),
        ("I'm running late", "replan"),
        ("I'm running 30 minutes late", "delay"),
        ("move gym to 6pm", "move"),
        ("move gym to tomorrow", "tomorrow"),
        ("I'll do the gym later", "later"),
        ("reset my schedule", "reset"),
        # These report something, so the model has to read them.
        ("I woke up late, rearrange my day", None),
        ("I was playing till 2.30", None),
        ("gym done", None),
        ("what should I do about my sleep?", None),
    ],
)
def test_plain_requests_are_recognised(message, kind):
    command = parse_command(message)
    assert (command.kind if command else None) == kind


# --- Through the chat ---


@pytest.fixture
def model():
    return ScriptedModel()


@pytest.fixture
def chat(config, clock, model):
    clock.instant = at("14:35").astimezone(clock.instant.tzinfo)
    app = create_app(config, clock=clock, provider_factory=lambda _url: model, gpu_probe=lambda: [])
    with TestClient(app) as client:
        client.put(f"{API}/settings", json={"timezone": "Asia/Kolkata"})
        activities = [
            {"name": n, "category": c, "start_time": s, "end_time": e, "priority": p}
            for n, c, s, e, p in PACKED
        ]
        saved = client.post(
            f"{API}/schedule/templates", json={"name": "Packed", "activities": activities}
        )
        assert saved.status_code == 201
        yield client


def starts(client, name):
    return item(client, name)["start_label"]


def test_gaming_this_afternoon_is_not_tonights_slot(chat, model):
    """The model files it under tonight's block, exactly as it did for real."""
    events = say(
        chat,
        model,
        "I was playing game till 2.30 valo",
        understood(
            update(
                "partial_activity",
                "Game streaming",
                event_time="14:30",
                notes="Played until 21:30",
            )
        ),
    )

    assert recorded(events)[0] == "Gaming: done at 14:30"
    [log] = logs(chat)
    assert (log.name, log.category, log.notes) == ("Gaming", "leisure", "")
    # The day is rearranged without being asked.
    assert starts(chat, "Job search") != "13:30"
    assert "I rearranged the rest of today" in reply_text(events)


def test_applied_to_everything_counts_as_done(chat, model):
    events = say(
        chat,
        model,
        "Applied all to all these roles: Siemens, BlackRock, https://jobs.example/200646177",
        understood(update("start_activity", "Job search")),
    )

    assert recorded(events) == ["Job search: done"]


@pytest.mark.parametrize("message", ["starting job search now", "I'm doing job search"])
def test_really_starting_is_still_starting(chat, model, message):
    events = say(chat, model, message, understood(update("start_activity", "Job search")))
    assert recorded(events)[0].startswith("Job search: started")


def test_something_pushed_much_later_can_still_be_reported_done(chat, model):
    say(chat, model, "move job search to 8pm", "")

    events = say(
        chat, model, "applied to all of them", understood(update("start_activity", "Job search"))
    )

    assert recorded(events) == ["Job search: done"]
    assert item(chat, "Job search")["log_status"] == "completed"


def test_it_means_the_last_thing(chat, model):
    say(chat, model, "starting job search", understood(update("start_activity", "Job search")))

    events = say(chat, model, "finished it", understood(update("complete_activity", "")))

    assert recorded(events) == ["Job search: done"]
    assert "The last thing recorded was: Job search" in model.extraction_prompts[-1][0]["content"]


def test_rearrange_on_request_then_undo_by_chat(chat, model):
    events = say(chat, model, "rearrange my day", "")
    assert recorded(events)[0].startswith("Today's plan:")
    assert starts(chat, "Build project") != "15:00"
    assert dashboard(chat)["left_out"]

    undone = say(chat, model, "undo", "")

    assert "Undone" in reply_text(undone)
    assert starts(chat, "Build project") == "15:00"
    assert dashboard(chat)["left_out"] == []
    assert model.extraction_prompts == []  # neither needed the model


def test_undo_takes_back_everything_one_message_did(chat, model):
    say(
        chat,
        model,
        "I was gaming till 2.30",
        understood(update("add_activity", "Gaming", category="leisure")),
    )

    say(chat, model, "undo that", "")

    assert dashboard(chat)["also_logged"] == []
    assert starts(chat, "Job search") == "13:30"


def test_undo_by_name_leaves_the_rest(chat, model):
    say(chat, model, "workout done", understood(update("complete_activity", "Workout")))
    say(chat, model, "hld done", understood(update("complete_activity", "HLD study")))

    say(chat, model, "undo workout", "")

    assert item(chat, "Workout")["log_status"] is None
    assert item(chat, "HLD study")["log_status"] == "completed"


def test_doing_it_later_moves_it_instead_of_marking_it(chat, model):
    events = say(
        chat,
        model,
        "will get to networking in a bit",
        understood(update("postpone_activity", "Networking")),
    )

    assert logs(chat) == []
    assert item(chat, "Networking")["moved_from"] == "14:30"
    assert "Networking" in reply_text(events)


def test_moving_to_tomorrow_takes_it_off_today(chat, model):
    events = say(chat, model, "move networking to tomorrow", "")

    assert recorded(events) == ["Networking: postponed"]
    assert item(chat, "Networking")["log_status"] == "postponed"


def test_reset_goes_back_to_the_saved_times(chat, model):
    say(chat, model, "rearrange my day", "")
    say(chat, model, "move evening walk to 8pm", "")

    say(chat, model, "reset my schedule", "")

    assert all(i["moved_from"] is None for i in dashboard(chat)["today"])


def test_history_shows_the_change_and_it_can_be_undone_there(chat, model):
    say(chat, model, "rearrange my day", "")
    history = chat.get(f"{API}/chat/messages").json()
    [action] = history[0]["actions"]
    assert action["kind"] == "plan"

    undone = chat.post(f"{API}/plan/changes/{action['event_id']}/undo")

    assert undone.status_code == 200
    assert starts(chat, "Build project") == "15:00"
    assert chat.post(f"{API}/plan/changes/{action['event_id']}/undo").status_code == 409


def test_the_saved_schedule_is_never_edited(chat, model):
    before = chat.get(f"{API}/schedule/original").json()
    say(chat, model, "rearrange my day", "")
    assert chat.get(f"{API}/schedule/original").json() == before


def test_advice_and_the_schedule_page_follow_the_new_times(chat, model):
    say(chat, model, "rearrange my day", "")
    moved_to = starts(chat, "Build project")

    say(chat, model, "any advice for me?", understood(update("ask_recommendation")))
    facts = model.reply_prompts[-1][0]["content"]
    page = chat.get(f"{API}/schedule/today").json()["items"]

    assert "Taken off today's plan to make room" in facts
    assert next(i for i in page if i["name"] == "Build project")["start_label"] == moved_to
