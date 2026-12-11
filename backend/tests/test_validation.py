import pytest

from app.services.schedule.domain import ActivityDraft, normalize_recurrence
from app.services.schedule.validation import has_errors, validate_drafts


def draft(name="A", start="09:00", end="10:00", **extra):
    return ActivityDraft(name=name, start_time=start, end_time=end, **extra)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", "daily"),
        ("Every day", "daily"),
        ("Weekdays", "weekdays"),
        ("mon-fri", "weekdays"),
        ("Monday to Friday", "weekdays"),
        ("Sat, Sun", "weekends"),
        ("Mon/Wed/Fri", "mon,wed,fri"),
        ("Tuesday and Thursday", "tue,thu"),
        ("fri-mon", "mon,fri,sat,sun"),
        ("2026-12-15", "2026-12-15"),
        ("money", None),
        ("sometimes", None),
    ],
)
def test_recurrence(text, expected):
    assert normalize_recurrence(text) == expected


def test_valid_schedule_has_no_issues():
    assert validate_drafts([draft(), draft("B", "10:00", "11:00")]) == []


@pytest.mark.parametrize(
    "bad",
    [
        draft(name=" "),
        draft(start=""),
        draft(end="25:00"),
        draft(end="09:00"),
        draft(category="nonsense"),
        draft(priority="urgent"),
        draft(recurrence="sometimes"),
    ],
)
def test_errors_block_saving(bad):
    assert has_errors(validate_drafts([bad]))


def test_empty_schedule_is_an_error():
    assert has_errors(validate_drafts([]))


def test_overlap_is_a_warning_not_an_error():
    issues = validate_drafts([draft(), draft("B", "09:30", "10:30")])
    assert not has_errors(issues)
    assert issues[0].row == 1
    assert "Overlaps with 'A'" in issues[0].message


def test_different_days_do_not_overlap():
    assert validate_drafts([draft(recurrence="mon"), draft("B", recurrence="tue")]) == []


def test_sunday_night_overlaps_monday_morning():
    issues = validate_drafts(
        [
            draft("Late", "23:00", "02:00", recurrence="sun"),
            draft("Early", "01:00", "03:00", recurrence="mon"),
        ]
    )
    assert any("Overlaps" in i.message for i in issues)
