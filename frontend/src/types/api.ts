export const CATEGORIES = [
  'sleep',
  'rest',
  'routine',
  'health',
  'meals',
  'learning',
  'project',
  'career',
  'work',
  'social',
  'leisure',
  'other',
] as const

export type Category = (typeof CATEGORIES)[number]

export interface ActivityDraft {
  name: string
  category: string
  start_time: string
  end_time: string
  priority: string
  flexibility: string
  recurrence: string
  description: string
  notes: string
}

export interface Issue {
  row: number | null
  field: string | null
  severity: 'error' | 'warning'
  message: string
}

export interface ImportPreview {
  document_id: number
  filename: string
  file_type: string
  activities: ActivityDraft[]
  parse_notes: Issue[]
  issues: Issue[]
}

export interface TemplateSummary {
  id: number
  name: string
  source: string
  is_active: boolean
  created_at: string
  activity_count: number
}

export interface TemplateDetail extends TemplateSummary {
  activities: ActivityDraft[]
}

export interface ScheduleItem {
  activity_id: number
  name: string
  category: string
  priority: string
  flexibility: string
  description: string
  notes: string
  schedule_date: string
  starts_at: string
  ends_at: string
  start_label: string
  end_label: string
  duration_minutes: number
  status: 'past' | 'current' | 'upcoming'
  crosses_midnight: boolean
  from_previous_day: boolean
  log_status: LogStatus | null
  log_event_id: number | null
  moved_from?: string | null // the saved start, if today was rearranged
}

export type LogStatus = 'in_progress' | 'completed' | 'partial' | 'skipped' | 'postponed'

/** Something recorded that is not a block on that day's schedule. */
export interface LoggedItem {
  name: string
  category: string
  status: LogStatus
  time_label: string | null
  duration_minutes: number | null
  event_id: number | null
}

export interface ChatAction {
  event_id: number
  kind?: 'record' | 'plan'
  summary: string
  undone: boolean
}

export interface ChatMessage {
  id: number
  role: 'user' | 'assistant'
  content: string
  created_at: string
  actions: ChatAction[]
}

export interface Dashboard {
  now: string
  date: string
  timezone: string
  greeting: string
  display_name: string
  schedule_name: string | null
  current: ScheduleItem[]
  next: ScheduleItem | null
  today: ScheduleItem[]
  also_logged: LoggedItem[]
  left_out?: string[] // taken off today's plan
  planned_minutes: number
  elapsed_minutes: number
  remaining_minutes: number
}

export interface DaySchedule {
  date: string
  timezone: string
  schedule_name: string | null
  items: ScheduleItem[]
  also_logged: LoggedItem[]
}

export interface ServerTime {
  utc: string
  local: string
  date: string
  timezone: string
  utc_offset_minutes: number
}

export interface ExportInfo {
  original_file: string | null
}

export interface Settings {
  display_name: string
  timezone: string
  ollama_url: string
  model: string
  num_ctx: number
  temperature: number
  cpu_only: boolean
  reminders_enabled: boolean
  reminder_minutes_before: number
}

export interface ModelEntry {
  name: string
  size_bytes: number
  parameter_size: string
  quantization: string
  processor: string | null
}

export interface GpuEntry {
  name: string
  memory_total_mb: number
  memory_used_mb: number
  memory_free_mb: number
}

export interface AiStatus {
  reachable: boolean
  version: string | null
  selected_model: string
  selected_installed: boolean
  models: ModelEntry[]
  gpus: GpuEntry[]
  warnings: string[]
}

export interface TestResult {
  model: string
  first_token_ms: number | null
  total_ms: number
  tokens: number | null
  tokens_per_second: number | null
  processor: string | null
}
