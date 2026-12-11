# DAYFLOW AI
## Master Engineering Specification & Implementation Prompt

You are a principal software architect, senior full-stack developer and local AI systems engineer.

Your task is to design and implement DAYFLOW AI, a local-first, schedule-aware personal AI manager.

Build it as a web application running on Windows 11, using Ollama for local LLM inference.

The application must act as a balanced personal mentor that understands the user's daily schedule, tracks actual activities through conversation, identifies productivity drift, recommends corrective actions and produces meaningful daily and weekly reviews.

This is an engineering project. Prioritize correctness, modularity, maintainability, privacy and a polished user experience.

---

# 1. FINAL PRODUCT DECISIONS

| Attribute | Decision |
|---|---|
| Product | DayFlow AI |
| Platform | Local web application |
| Frontend | React + TypeScript |
| Backend | Python + FastAPI |
| Database | SQLite |
| AI runtime | Ollama |
| Primary model candidate | Qwen3.5 4B |
| Personality | Balanced mentor |
| Autonomy | Hybrid |
| Schedule import | PDF, XLSX, CSV |
| Primary interaction | Conversational chat |
| Operating system | Windows 11 |
| Hardware target | NVIDIA RTX 3050 |

The application must run at localhost and must not require cloud inference.

Do not make external AI APIs mandatory.

# 2. PRODUCT PHILOSOPHY

The assistant must follow:

UNDERSTAND → EVALUATE → RECOMMEND → EXECUTE → LEARN

It should understand what the user says, evaluate the statement against actual schedule data, recommend an appropriate response and execute only permitted actions.

It must never behave like a passive chatbot.

It must never behave like an overly aggressive productivity coach.

Its personality is:

- Supportive when the user is progressing.
- Direct when the user repeatedly avoids important work.
- Flexible when unexpected events occur.
- Honest about poor progress.
- Encouraging without artificial praise.
- Practical and solution-oriented.

Example:

User: "I woke up at 9 AM."

Assistant: "Your planned wake-up was 7 AM. Let's adjust today's schedule. Your coding and project goals are still achievable."

User: "I'm going to play Valorant."

Assistant: "Enjoy your break. You've completed your coding and HLD objectives. Let's keep your project block and evening gym in mind."

User: "I skipped gym again."

Assistant: "This is the second time this week. Is this intentional recovery or a scheduling issue? We should address the pattern rather than simply moving the activity again."

# 3. SYSTEM ARCHITECTURE

Use modular architecture.

Recommended repository structure:

dayflow-ai/
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── features/
│   │   │   ├── chat/
│   │   │   ├── schedule/
│   │   │   ├── dashboard/
│   │   │   ├── analytics/
│   │   │   └── settings/
│   │   ├── hooks/
│   │   ├── services/
│   │   ├── stores/
│   │   └── types/
│   └── package.json
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── database/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   │   ├── ai/
│   │   │   ├── schedule/
│   │   │   ├── activity/
│   │   │   ├── trajectory/
│   │   │   ├── analytics/
│   │   │   └── documents/
│   │   └── main.py
│   └── tests/
│
├── data/
├── docs/
├── scripts/
├── .env.example
└── README.md

Keep domain logic independent of FastAPI, React and Ollama.

The application should remain functional if the LLM is temporarily unavailable. Basic schedule tracking, activity logging and progress calculations must still work.

# 4. TECHNOLOGY STACK

Frontend:
- React
- TypeScript
- Vite
- Tailwind CSS
- Recharts
- Zustand or equivalent state management
- React Query for server state

Backend:
- Python 3.12+
- FastAPI
- Pydantic
- SQLAlchemy
- Alembic

Storage:
- SQLite
- Local file storage for uploaded schedules
- Database backups

AI:
- Ollama
- Qwen3.5 4B as the first model candidate
- Configurable model and inference parameters
- Streaming chat
- Structured JSON responses
- Replaceable model provider interface

Use Server-Sent Events for streaming responses.

# 5. OLLAMA MODEL MANAGEMENT

Create an AI provider abstraction.

The application must:
- Detect whether Ollama is running.
- Detect installed models.
- Allow selecting an installed model.
- Check model availability before inference.
- Allow changing the model without modifying application logic.
- Configure context length and generation parameters.
- Support streaming.
- Handle connection failures gracefully.

Initial candidate:

qwen3.5:4b

Fallback:

qwen3.5:2b

Alternative:

qwen3:4b-instruct

Do not assume the model fits in GPU memory.

At startup:
1. Detect GPU information when available.
2. Check total and available VRAM.
3. Check Ollama model availability.
4. Display GPU/CPU inference status where available.
5. Warn when memory pressure is high.
6. Allow CPU fallback.

Keep model settings configurable.

Do not hardcode GPU-specific assumptions.

# 6. TIME AND CONTEXT ENGINE

This is a critical subsystem.

Every user interaction must receive a fresh context generated by the backend.

Context structure:

{
  "current_date": "...",
  "current_time": "...",
  "timezone": "...",
  "current_activity": {},
  "next_activity": {},
  "original_schedule": [],
  "adjusted_schedule": [],
  "completed_activities": [],
  "pending_activities": [],
  "overdue_activities": [],
  "remaining_time_minutes": 0,
  "trajectory": {},
  "historical_summary": {}
}

The backend is the authority for current time.

Never ask the LLM to calculate the current time.

Use timezone-aware datetime objects.

Handle:
- Activities crossing midnight.
- Daylight saving where applicable.
- Sleep schedules crossing midnight.
- Timezone changes.
- Delayed wake-up times.
- Unscheduled activities.

The AI must never use stale schedule context.

# 7. SCHEDULE ENGINE

Support schedule import from:
- PDF
- XLSX
- CSV
- Manual entry

Parse the schedule into normalized activities.

Each activity must contain:

- ID
- Name
- Category
- Start time
- End time
- Priority
- Flexibility
- Description
- Recurrence
- Notes

Provide a preview before importing.

Maintain separate records for:

A. Original schedule
B. Adjusted schedule
C. Actual activity history

Never overwrite the original schedule when making daily adjustments.

# 8. CONVERSATIONAL ACTIVITY ENGINE

The user communicates naturally.

Examples:

"I woke up at 9."

"Finished two LeetCode problems."

"Started working on CUDA."

"Going to gym now."

"Played Valorant for two hours."

"I skipped project work."

"Move gym to tomorrow."

The LLM should extract structured intent.

Define an activity interpretation schema:

{
  "intent": "start_activity | complete_activity | partial_activity | skip_activity | postpone_activity | log_achievement | add_activity | reschedule | ask_recommendation | general_chat",
  "activity_name": "...",
  "category": "...",
  "duration_minutes": null,
  "completion_percentage": null,
  "event_time": null,
  "notes": "...",
  "confidence": 0.0,
  "requires_confirmation": false
}

Validate all extracted values.

The LLM must not directly mutate the database.

Backend services must validate and execute permitted operations.

If an activity is ambiguous, ask one concise clarification question.

A completed achievement can be recorded even if it was not part of the original schedule.

# 9. HYBRID AUTONOMY ENGINE

Implement three levels of action permissions.

LEVEL 1 — AUTOMATIC

The application can:
- Recalculate remaining schedule.
- Update the adjusted timeline.
- Move flexible activities within configured limits.
- Suggest a shorter activity variant.
- Generate warnings.
- Record explicitly reported achievements.
- Refresh progress analytics.

LEVEL 2 — USER APPROVAL REQUIRED

The application must request approval before:
- Removing a priority activity.
- Changing an important project milestone.
- Rescheduling a high-priority task to another day.
- Modifying the sleep target.
- Changing recurring schedule templates.
- Making major changes to daily goals.

Show proposed changes with:
- Previous value.
- Proposed value.
- Reason.
- Expected impact.

Provide Accept and Reject actions.

LEVEL 3 — NEVER AUTOMATIC

- Deleting historical activity data.
- Deleting the user's account data.
- Changing long-term objectives.
- Permanently changing default schedule templates.

All important actions must be auditable.

# 10. TRAJECTORY ENGINE

Build a deterministic trajectory evaluation engine.

The LLM should explain trajectory results, not invent them.

Implement four states:

GREEN — ON TRACK
YELLOW — DRIFTING
ORANGE — AT RISK
RED — CRITICAL

Evaluate:

- Priority-weighted task completion.
- Remaining time.
- Upcoming commitments.
- Missed high-priority activities.
- Repeated postponements.
- Recovery opportunities.
- User-defined objectives.
- Available schedule flexibility.

Create a scoring system with configurable weights.

Do not simply calculate completed tasks divided by total tasks.

Account for task importance and available recovery time.

Avoid excessive alerts.

Require evidence before escalating to RED.

Every alert must include:

{
  "severity": "green | yellow | orange | red",
  "reason": "...",
  "affected_activities": [],
  "evidence": [],
  "recommended_action": "...",
  "recoverable": true
}

Do not infer reasons for missed activities.

Distinguish intentional rest, leisure and procrastination.

# 11. DAILY SCHEDULE REPLANNING

Example:

Original:
07:00 Wake up
07:15 Gym
08:45 Coding
09:30 HLD
13:30 Job search
15:00 Project work

Actual:
09:00 Wake up
09:30 Breakfast
10:30 Coding
11:30 HLD

The system should:

1. Detect missed activities.
2. Record actual start times.
3. Identify completed activities.
4. Protect important remaining objectives.
5. Recalculate available time.
6. Suggest realistic adjustments.
7. Request approval when required.
8. Preserve the original schedule.

Never create impossible schedules.

Include buffers between activities.

Do not sacrifice sleep automatically to complete more tasks.

# 12. PERSONAL MEMORY

Maintain structured user memory in SQLite.

Separate:

- User preferences.
- Recurring schedule.
- Long-term goals.
- Historical activities.
- Behavioural observations.
- Current-day context.

Examples:

"User prefers gym in the evening."

"User uses C++ for DSA."

"User often completes learning tasks in the morning."

"Project work has been postponed repeatedly."

Behavioural insights must be based on actual logged data.

Allow users to inspect and correct remembered preferences.

Never treat an AI-generated assumption as a confirmed user preference.

# 13. DAILY REVIEW ENGINE

Generate a daily report at the end of the day.

Include:

1. Planned vs actual activities.
2. Completion statistics.
3. Category-wise time allocation.
4. Major achievements.
5. Missed objectives.
6. Productivity drift.
7. Meaningful behavioural observations.
8. Tomorrow's suggested improvements.

Daily assessment:

- Excellent
- Good
- Mixed
- Needs improvement

Do not judge the day based only on task completion percentage.

Recognize unscheduled achievements.

Explain what went well and what needs attention.

# 14. WEEKLY ANALYTICS

Create:
- Seven-day productivity report.
- Thirty-day trends.
- Category completion rates.
- Schedule adherence.
- Consistency heatmap.
- Repeated postponement analysis.
- Productive time windows.
- Long-term goal progression.

Analytics must be computed from database records.

Do not ask the LLM to calculate statistics from raw chat transcripts.

# 15. USER INTERFACE

Design a sophisticated dark-first productivity application.

The UI should resemble a premium modern AI productivity dashboard.

Main navigation:

- Dashboard
- AI Assistant
- Schedule
- Analytics
- History
- Settings

DASHBOARD:

- Live clock.
- Date and greeting.
- Daily trajectory indicator.
- Progress score.
- Current activity.
- Next recommended activity.
- Upcoming schedule.
- Latest AI warnings.
- Daily achievements.

AI ASSISTANT:

- Central conversational interface.
- Streaming responses.
- Activity recognition.
- Quick action buttons.
- Approval cards.
- Alert cards.
- Message history.
- Undo supported operations.

SCHEDULE:

- Timeline view.
- Original vs adjusted schedule.
- Drag and drop.
- Category filtering.
- Activity details.
- Manual corrections.

ANALYTICS:

- Daily completion charts.
- Weekly trends.
- Category distribution.
- Consistency heatmap.
- Planned vs actual comparison.

SETTINGS:

- Ollama endpoint.
- Model selection.
- Inference configuration.
- Timezone.
- User preferences.
- Notification preferences.
- Data backup and restore.

# 16. DATABASE DESIGN

Use relational tables for:

users
preferences
schedule_templates
schedule_activities
daily_schedules
activity_logs
activity_events
goals
trajectory_snapshots
alerts
conversations
messages
memory_entries
daily_reviews
weekly_reviews
uploaded_documents
pending_approvals
audit_logs

Use appropriate indexes, foreign keys and timestamps.

Use migrations.

Keep chat messages separate from structured activity events.

All database modifications must be transactional where appropriate.

# 17. API DESIGN

Implement versioned REST APIs.

Suggested endpoints:

GET /api/v1/health
GET /api/v1/time
GET /api/v1/dashboard
GET /api/v1/schedule/today
GET /api/v1/schedule/original
GET /api/v1/schedule/adjusted
POST /api/v1/schedule/import
POST /api/v1/schedule/adjust
GET /api/v1/activities
POST /api/v1/activities
PATCH /api/v1/activities/{id}
GET /api/v1/trajectory
GET /api/v1/analytics/daily
GET /api/v1/analytics/weekly
GET /api/v1/reviews/daily
POST /api/v1/chat
GET /api/v1/models
GET /api/v1/settings

Provide an SSE endpoint for streaming chat responses.

Implement approval endpoints for proposed schedule modifications.

# 18. SECURITY AND PRIVACY

- Bind to localhost by default.
- No external telemetry.
- No mandatory cloud services.
- Store data locally.
- Validate file uploads.
- Protect against malicious document content.
- Treat imported text and model outputs as untrusted data.
- Never execute instructions embedded in uploaded schedules.
- Do not expose Ollama to the public internet.
- Support database backups and export.

# 19. TESTING REQUIREMENTS

Test the following scenarios:

TEST A:
User wakes up two hours late.
Expected: Actual wake time logged, schedule adjusted.

TEST B:
User completes two coding problems.
Expected: Achievements recorded and coding objective updated.

TEST C:
User plays Valorant for an hour.
Expected: Leisure activity recorded without automatically classifying it as procrastination.

TEST D:
User repeatedly postpones gym.
Expected: Behavioural pattern identified after sufficient evidence.

TEST E:
User asks what to do next.
Expected: Recommendation uses fresh local time and remaining schedule.

TEST F:
User requests removal of an important project activity.
Expected: Approval requested.

TEST G:
Ollama is offline.
Expected: Schedule and manual tracking still function.

TEST H:
User imports a PDF schedule.
Expected: Preview, validation and confirmation before saving.

TEST I:
The day crosses midnight.
Expected: Sleep activity and daily accounting remain correct.

TEST J:
User reports an activity without a precise time.
Expected: Do not invent an exact start or completion time.

# 20. IMPLEMENTATION PHASES

PHASE 1 — FOUNDATION
- Repository setup.
- Backend and frontend.
- Database.
- Live clock.
- Ollama connectivity.
- Model selection.
- Document import.
- Schedule preview.
- Dashboard.

PHASE 2 — CONVERSATIONAL ENGINE
- Chat UI.
- Intent extraction.
- Activity logging.
- Context injection.
- Structured response handling.

PHASE 3 — SCHEDULE INTELLIGENCE
- Schedule adjustment.
- Original vs actual timeline.
- Hybrid autonomy.
- Approval workflow.
- Recovery recommendations.

PHASE 4 — TRAJECTORY ENGINE
- Deterministic scoring.
- Alert system.
- Risk detection.
- Schedule forecasting.

PHASE 5 — ANALYTICS
- Daily review.
- Weekly review.
- Historical memory.
- Consistency tracking.

PHASE 6 — POLISH
- Notifications.
- Backup and restore.
- UI refinement.
- Performance tuning.
- Full integration testing.

# 21. CODING AGENT EXECUTION INSTRUCTIONS

Do not attempt to implement the entire product in one pass.

First inspect the repository and available environment.

Produce:
1. Architecture document.
2. Component diagram.
3. Database ER diagram.
4. API specification.
5. Implementation plan.
6. Development milestones.

Then implement Phase 1 completely.

After Phase 1:
- Run backend tests.
- Run frontend tests.
- Verify Ollama connectivity.
- Verify document import.
- Verify time calculations.
- Demonstrate the dashboard.

Then implement subsequent phases incrementally.

Maintain working software at every milestone.

Do not leave nonfunctional UI elements.

Do not create artificial sample analytics that look like real user history.

Use sample data only in a clearly labelled demo mode.

# FINAL ACCEPTANCE CRITERION

A user must be able to:

1. Launch DayFlow AI locally.
2. Connect Ollama.
3. Upload a PDF or Excel schedule.
4. Approve the imported schedule.
5. Start conversing naturally.
6. Report activities throughout the day.
7. Receive time-aware recommendations.
8. See actual versus planned progress.
9. Receive trajectory warnings.
10. Approve or reject important schedule changes.
11. Receive a meaningful end-of-day report.
12. See historical consistency trends.

The finished application should feel like a personal AI mentor that understands the user's day, not a chatbot placed inside a calendar.

Build for reliability first, intelligence second, visual polish third.