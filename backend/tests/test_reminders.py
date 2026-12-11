import subprocess
from datetime import datetime

import pytest

from app.api.deps import USER_ID
from app.services import reminders
from app.services.notify import NotificationError, WindowsNotifier
from tests.conftest import IST

API = "/api/v1"
ROWS = [
    ("Early run", "00:00", "00:30"),
    ("Gym", "11:00", "12:00"),
    ("Lunch", "12:30", "13:15"),
    ("Phone call", "12:30", "12:45"),
]


class FakeNotifier:
    def __init__(self, fail: bool = False) -> None:
        self.shown: list[tuple[str, str]] = []
        self.fail = fail

    def show(self, title: str, body: str) -> None:
        self.shown.append((title, body))
        if self.fail:
            raise NotificationError("Windows could not show the notification.")


def at(hour: int, minute: int, day: int = 11) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=IST)


@pytest.fixture
def notifier():
    return FakeNotifier()


@pytest.fixture
def check(client, config, notifier):
    """Runs one reminder pass at a given time and returns what popped up."""
    activities = [
        {"name": name, "category": "other", "start_time": start, "end_time": end}
        for name, start, end in ROWS
    ]
    saved = client.post(f"{API}/schedule/templates", json={"name": "Day", "activities": activities})
    assert saved.status_code < 300, saved.text
    shown: set = set()

    def run(now: datetime):
        before = len(notifier.shown)
        with client.app.state.session_factory() as session:
            reminders.check(session, USER_ID, config, now, notifier, shown)
        return notifier.shown[before:]

    return run


def test_reminds_five_minutes_before_and_only_once(check):
    assert check(at(10, 54)) == []
    assert check(at(10, 55)) == [("Gym in 5 min", "11:00 to 12:00")]
    assert check(at(10, 56)) == []
    assert check(at(11, 0)) == []


def test_still_reminds_shortly_after_the_start(check):
    assert check(at(11, 2)) == [("Time for Gym", "11:00 to 12:00")]


def test_says_nothing_when_it_is_too_late(check):
    assert check(at(11, 5)) == []


def test_can_remind_exactly_at_the_start(client, check):
    client.put(f"{API}/settings", json={"reminder_minutes_before": 0})
    assert check(at(10, 59)) == []
    assert check(at(11, 0)) == [("Time for Gym", "11:00 to 12:00")]


def test_can_be_turned_off(client, check):
    client.put(f"{API}/settings", json={"reminders_enabled": False})
    assert check(at(10, 55)) == []


def test_no_reminder_for_something_already_reported(client, check):
    today = client.get(f"{API}/dashboard").json()["today"]
    gym = next(item for item in today if item["name"] == "Gym")
    entry = {"activity_id": gym["activity_id"], "date": gym["schedule_date"], "status": "skipped"}
    assert client.post(f"{API}/activities", json=entry).status_code < 300

    assert check(at(10, 55)) == []


def test_activities_starting_together_share_one_popup(check):
    assert check(at(12, 25)) == [("Phone call + Lunch in 5 min", "12:30 to 13:15")]


def test_reminds_across_midnight(check):
    assert check(at(23, 57)) == [("Early run in 3 min", "00:00 to 00:30")]
    assert check(at(0, 1, day=12)) == []  # the same run, already announced


def test_a_failed_popup_is_not_retried_forever(check, notifier):
    notifier.fail = True
    assert len(check(at(10, 55))) == 1
    assert check(at(10, 56)) == []


def test_test_button(client):
    assert client.post(f"{API}/notifications/test").status_code == 503

    client.app.state.notifier = FakeNotifier()
    assert client.post(f"{API}/notifications/test").status_code == 204
    assert client.app.state.notifier.shown[0][0] == "DayFlow reminder"

    client.app.state.notifier = FakeNotifier(fail=True)
    failed = client.post(f"{API}/notifications/test")
    assert failed.status_code == 502
    assert failed.json()["detail"] == "Windows could not show the notification."


def test_reminder_settings_are_checked(client):
    assert client.get(f"{API}/settings").json()["reminder_minutes_before"] == 5
    for bad in ({"reminder_minutes_before": -1}, {"reminder_minutes_before": 600}):
        assert client.put(f"{API}/settings", json=bad).status_code == 422, bad


def test_activity_names_never_reach_the_command_line(monkeypatch):
    seen = {}

    def fake_run(command, **kwargs):
        seen.update(command=command, env=kwargs["env"])
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    hostile = '"; Remove-Item C:\\ -Recurse; "$(whoami)'
    WindowsNotifier("http://127.0.0.1:8000").show(hostile, "11:00 to 12:00")

    assert seen["env"]["DAYFLOW_TOAST_TITLE"] == hostile
    assert hostile not in " ".join(seen["command"])


@pytest.mark.parametrize("code, message", [(3, "turned off"), (1, "could not show")])
def test_windows_failures_are_explained(monkeypatch, code, message):
    monkeypatch.setattr(
        subprocess, "run", lambda command, **_: subprocess.CompletedProcess(command, code, "", "x")
    )
    with pytest.raises(NotificationError, match=message):
        WindowsNotifier("http://127.0.0.1:8000").show("a", "b")
