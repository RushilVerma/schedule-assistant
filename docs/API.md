# DayFlow AI: API

Base URL `http://127.0.0.1:8000/api/v1`. JSON unless noted. OpenAPI schema: `http://127.0.0.1:8000/api/openapi.json` (the interactive docs page is off because it loads scripts from a CDN).

Errors are `{"detail": "message"}`, or `{"detail": {"message": "...", "issues": [...]}}` for schedule validation failures.

## Implemented

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Server and database status |
| GET | `/time` | Authoritative current time and timezone |
| GET | `/dashboard` | Greeting, current and next activity, today's schedule |
| GET | `/schedule/today` | Today's occurrences |
| GET | `/schedule/day?date=YYYY-MM-DD` | Occurrences for any date |
| GET | `/schedule/original` | The active schedule definition (`null` if none) |
| GET | `/schedule/templates` | All saved schedule versions |
| POST | `/schedule/templates` | Save a hand-edited schedule as a new active version |
| POST | `/schedule/templates/{id}/activate` | Switch back to an earlier version |
| POST | `/schedule/validate` | Check a draft without saving |
| POST | `/schedule/import` | Upload a file (multipart `file`) and get a preview. Saves no schedule. |
| POST | `/schedule/import/{document_id}/confirm` | Approve a preview |
| DELETE | `/schedule/import/{document_id}` | Discard a preview and delete the file |
| GET | `/export` | The name of the imported file available to download, or null |
| GET | `/export/excel` | Excel file with Schedule, Today, History and Chat sheets |
| GET | `/export/original` | The latest imported file, unchanged. 404 if there is none |
| GET | `/models` | Ollama status, installed and loaded models, GPU, warnings |
| POST | `/models/test` | Stream a short reply from the selected model (SSE) |
| GET | `/settings` | Current settings |
| PUT | `/settings` | Update any subset of settings, including `reminders_enabled` and `reminder_minutes_before` (0 to 60) |
| POST | `/notifications/test` | Show a sample Windows pop-up. 503 if pop-ups are unavailable, 502 if Windows refused it |
| POST | `/chat` | Send a message `{"message": "..."}`; the reply streams (SSE). 503 if Ollama is off, 404 if the model is not installed; nothing is saved in either case. |
| GET | `/chat/messages` | The last 100 messages, each with what it caused to be recorded |
| POST | `/activities` | Log with a button: `{"activity_id": 3, "date": "2026-12-11", "status": "completed"}`. No AI needed. |
| POST | `/activities/events/{event_id}/undo` | Reverse one update (409 if a newer update to the same activity exists) |
| POST | `/plan/changes/{id}/undo` | Reverse one rearrangement of the day (404 if unknown, 409 if already undone or a newer one exists) |

`status`: `in_progress`, `completed`, `partial`, `skipped`, `postponed`. Schedule and dashboard items carry `log_status` and `log_event_id`; things done outside the schedule are listed in `also_logged`.

Item times are today's times after any rearranging. A moved item has `moved_from` (its saved start, `HH:MM`), and `/dashboard` lists anything dropped from today in `left_out`.

Each action in chat events and history is either a record (undo with `/activities/events/{event_id}/undo`) or, with `"kind": "plan"`, a rearrangement (undo with `/plan/changes/{event_id}/undo`).

### `POST /chat` events

```text
event: status
data: {"stage": "reading"}

event: recorded
data: {"actions": [{"event_id": 7, "summary": "Wake up: done at 09:00", "undone": false}]}

event: token
data: {"text": "Late start, "}

event: done
data: {}
```

`error` (`{"message": "..."}`) replaces `done` if the model fails. Anything already listed under `recorded` stays saved.

### Activity draft

Used by preview, validate, confirm and manual save.

```json
{
  "name": "Gym",
  "category": "health",
  "start_time": "07:15",
  "end_time": "08:30",
  "priority": "high",
  "flexibility": "flexible",
  "recurrence": "weekdays",
  "description": "",
  "notes": ""
}
```

- `category`: `sleep`, `rest`, `routine`, `health`, `meals`, `learning`, `project`, `career`, `work`, `social`, `leisure`, `other`
- `recurrence`: `daily`, `weekdays`, `weekends`, a list such as `mon,wed,fri`, or a date `2026-12-11`
- `end_time` earlier than `start_time` means the activity crosses midnight

### Issue

```json
{ "row": 2, "field": "end_time", "severity": "warning", "message": "..." }
```

`row` is zero-based (`null` for file-level notes). Any `error` blocks saving; `warning` does not.

### `POST /schedule/import` response

```json
{
  "document_id": 1,
  "filename": "week.xlsx",
  "file_type": "xlsx",
  "activities": [],
  "parse_notes": [],
  "issues": []
}
```

`parse_notes` lists what the parser guessed or could not read. `issues` is the validation result for the activities as parsed.

### Confirm and manual save body

```json
{ "name": "Weekday plan", "activities": [] }
```

### `POST /models/test` events

```text
event: token
data: {"text": "Ready"}

event: done
data: {"model": "qwen3.5:4b", "first_token_ms": 850, "total_ms": 2100, "tokens": 18, "tokens_per_second": 14.2, "processor": "100% GPU"}

event: error
data: {"message": "..."}
```

## Planned

| Phase | Method and path |
|---|---|
| 3 | `GET /approvals`, `POST /approvals/{id}/accept`, `POST /approvals/{id}/reject` |
| 4 | `GET /trajectory` |
| 5 | `GET /analytics/daily`, `GET /analytics/weekly`, `GET /reviews/daily` |
| 6 | `POST /backup`, `POST /restore`, `GET /export` |
