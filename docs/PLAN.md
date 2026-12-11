# DayFlow AI: Implementation Plan and Milestones

Each milestone ends with working software. Phase numbers match [`../PROMPT.md`](../PROMPT.md) section 20.

## M1: Foundation (Phase 1)

| # | Deliverable | Done when |
|---|---|---|
| 1 | Repository structure | Backend and frontend start with one script |
| 2 | SQLite schema + migrations | Fresh start creates all tables; models match migrations (tested) |
| 3 | Ollama connection + model selector | Installed models listed, selection persisted, streaming test works, offline handled |
| 4 | Timezone-aware clock | Midnight and DST cases tested |
| 5 | PDF / XLSX / CSV import | Each format parses in tests |
| 6 | Preview and approval | Nothing is saved before approval |
| 7 | Dashboard | Current, next and today's schedule from the approved version |
| 8 | Offline operation | Everything except the model test works with Ollama stopped |

## M2: Conversational engine (Phase 2)

1. Context builder: the section 6 structure, rebuilt on every message from the time engine.
2. Intent extraction using Ollama structured output, validated with Pydantic against the section 8 schema.
3. Activity service: turns a validated intent into `activity_logs` + `activity_events`. Unknown times stay null (test J).
4. Manual logging buttons that use the same service, so tracking works offline (test G).
5. Chat page with SSE streaming, message history, undo.

Exit: tests B, C, E, J pass. Intent extraction accuracy is measured on a fixed set of example sentences before choosing between `qwen3.5:4b` and a smaller model.

Status 2026-12-11: items 1 to 5 built; B, C, E, G, J pass with a scripted model (`backend/tests/test_chat.py`). **Open:** the accuracy measurement (`backend/eval_intents.py`) has not been run on a real model.

## M3: Schedule intelligence (Phase 3)

1. `daily_schedules` original/adjusted snapshots.
2. Deterministic replanner: protects fixed and high-priority blocks, keeps buffers, never shortens sleep.
3. Autonomy policy as one pure function: `(change) -> automatic | needs_approval | forbidden`.
4. Approval cards backed by `pending_approvals`, with audit log.
5. Timeline drag and drop; original vs adjusted view.

Exit: tests A and F pass.

Status 2026-12-11: item 2 is built early and driven by chat (`services/schedule/replan.py`). Each rearrangement is stored in `plan_changes`, instead of the snapshots in item 1, and can be undone. It runs without asking because it never moves sleep or fixed blocks, never drops high-priority work and never edits the saved schedule. **Open:** items 3 to 5, and moving an activity to another day.

## M4: Trajectory engine (Phase 4)

1. Scoring with configurable weights; inputs from section 10.
2. Severity rules with an evidence requirement for red; alert de-duplication.
3. Dashboard trajectory indicator, progress score and alerts. The LLM may phrase the explanation but never changes the score.

Exit: scenario tests for each severity, plus no alert on a normal day.

## M5: Analytics and memory (Phase 5)

1. SQL-computed daily and weekly statistics.
2. Daily review, weekly review, consistency heatmap (Recharts).
3. Memory entries with source and confirmation; user can inspect and correct.

Exit: test D passes.

## M6: Polish (Phase 6)

Notifications, backup/restore/export, UI refinement, performance tuning, full integration pass over tests A to J.

Status: pop-up reminders and downloads (Excel and the imported file) were built early. The rest, including backup and restore, is open.

## Risks

| Risk | Mitigation |
|---|---|
| 4 GB VRAM is tight for a 3.3 GB model, especially alongside games or streaming | Context length 4096 by default, CPU mode, live VRAM warnings, `qwen3.5:2b` as fallback |
| Small models extract intent unreliably | Strict schema validation, confidence threshold, one clarifying question, manual buttons always available |
| Real schedule files are messy | Every parsed value is editable in the preview; guesses are flagged |
