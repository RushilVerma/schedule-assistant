from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from app.services.schedule.time_engine import ActivitySpec, day_view, occurrences_on, snapshot

IST = ZoneInfo("Asia/Kolkata")
NEW_YORK = ZoneInfo("America/New_York")


def activity(activity_id, name, start, end, recurrence="daily"):
    return ActivitySpec(
        activity_id,
        name,
        "other",
        time.fromisoformat(start),
        time.fromisoformat(end),
        "medium",
        "flexible",
        recurrence,
    )


SLEEP = activity(1, "Sleep", "23:00", "07:00")
GYM = activity(2, "Gym", "07:15", "08:30")
CODING = activity(3, "Coding", "08:45", "09:30")
DAY = [SLEEP, GYM, CODING]


def at(hour, minute=0, day=11, tz=IST):
    return datetime(2026, 12, day, hour, minute, tzinfo=tz)


def test_current_and_next_activity():
    state = snapshot(DAY, at(7, 30), IST)
    assert [o.activity.name for o in state.current] == ["Gym"]
    assert state.next.activity.name == "Coding"


def test_gap_between_activities_has_no_current_activity():
    state = snapshot(DAY, at(8, 35), IST)
    assert state.current == []
    assert state.next.activity.name == "Coding"


def test_activity_ends_exactly_at_its_end_time():
    state = snapshot(DAY, at(8, 30), IST)
    assert state.current == []


def test_after_midnight_the_current_activity_is_last_nights_sleep():
    state = snapshot(DAY, at(2, 0, day=12), IST)
    [current] = state.current
    assert current.activity.name == "Sleep"
    assert current.schedule_date == date(2026, 12, 11)
    assert current.duration_minutes == 8 * 60


def test_daily_totals_count_only_minutes_inside_the_day():
    state = snapshot([SLEEP], at(2, 0), IST)
    # 00:00-07:00 from last night plus 23:00-24:00 tonight.
    assert state.planned_minutes == 8 * 60
    assert state.elapsed_minutes == 2 * 60
    assert state.remaining_minutes == 6 * 60


def test_overlapping_activities_are_counted_once():
    both = [activity(1, "A", "09:00", "11:00"), activity(2, "B", "10:00", "12:00")]
    assert snapshot(both, at(8), IST).planned_minutes == 180


def test_next_activity_can_be_tomorrow():
    state = snapshot([GYM], at(22), IST)
    assert state.next.schedule_date == date(2026, 12, 12)


def test_weekday_recurrence_skips_the_weekend():
    weekdays = [activity(1, "Work", "09:00", "17:00", "weekdays")]
    assert occurrences_on(weekdays, date(2026, 12, 11), IST)  # Friday
    assert not occurrences_on(weekdays, date(2026, 12, 12), IST)  # Saturday
    state = snapshot(weekdays, at(18), IST)
    assert state.next.schedule_date == date(2026, 12, 14)


def test_one_off_activity_happens_only_on_its_date():
    once = [activity(1, "Interview", "11:00", "12:00", "2026-12-15")]
    assert not occurrences_on(once, date(2026, 12, 14), IST)
    assert occurrences_on(once, date(2026, 12, 15), IST)


@pytest.mark.parametrize(
    ("night", "hours"),
    [
        (date(2027, 3, 13), 7),  # clocks jump forward
        (date(2026, 10, 31), 9),  # clocks fall back
        (date(2026, 12, 11), 8),
    ],
)
def test_sleep_length_across_daylight_saving(night, hours):
    [sleep] = occurrences_on([SLEEP], night, NEW_YORK)
    assert sleep.duration_minutes == hours * 60


def test_time_skipped_by_daylight_saving_moves_forward():
    [o] = occurrences_on([activity(1, "A", "02:30", "04:00")], date(2027, 3, 14), NEW_YORK)
    assert o.starts_at.astimezone(NEW_YORK).time() == time(3, 30)
    assert o.duration_minutes == 30


def test_changing_timezone_keeps_wall_clock_times():
    for tz in (IST, NEW_YORK, ZoneInfo("Europe/London")):
        [gym] = occurrences_on([GYM], date(2026, 12, 11), tz)
        assert gym.starts_at.astimezone(tz).time() == time(7, 15)


def test_day_view_includes_spill_from_the_previous_night():
    names = [(o.activity.name, o.schedule_date.day) for o in day_view([SLEEP], date(2026, 12, 11), IST)]
    assert names == [("Sleep", 10), ("Sleep", 11)]


def test_naive_time_is_rejected():
    with pytest.raises(ValueError):
        snapshot(DAY, datetime(2026, 12, 11, 9, 0), IST)
