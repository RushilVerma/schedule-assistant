import type {
  ActivityDraft,
  AiStatus,
  ChatAction,
  ChatMessage,
  Dashboard,
  DaySchedule,
  ExportInfo,
  ImportPreview,
  Issue,
  LogStatus,
  ServerTime,
  Settings,
  TemplateDetail,
  TemplateSummary,
  TestResult,
} from '../types/api'

const BASE = '/api/v1'

export class ApiError extends Error {
  status: number
  issues: Issue[]

  constructor(message: string, status: number, issues: Issue[] = []) {
    super(message)
    this.status = status
    this.issues = issues
  }
}

async function toError(response: Response): Promise<ApiError> {
  const body = await response.json().catch(() => null)
  const detail = body?.detail
  if (typeof detail === 'string') return new ApiError(detail, response.status)
  if (Array.isArray(detail)) {
    // FastAPI's shape for a request that failed schema validation.
    const message = detail.map((d) => `${d.loc?.at(-1)}: ${d.msg}`).join('; ')
    return new ApiError(message, response.status)
  }
  if (detail?.message) return new ApiError(detail.message, response.status, detail.issues)
  return new ApiError(`The server returned an error (${response.status}).`, response.status)
}

async function send(path: string, init?: RequestInit): Promise<Response> {
  let response: Response
  try {
    response = await fetch(BASE + path, init)
  } catch (error) {
    if (init?.signal?.aborted) throw error
    throw new ApiError('Cannot reach the DayFlow server. Is it still running?', 0)
  }
  if (!response.ok) throw await toError(response)
  return response
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await send(path, init)
  return response.status === 204 ? (undefined as T) : response.json()
}

function json(method: string, body: unknown): RequestInit {
  return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
}

export const api = {
  time: () => request<ServerTime>('/time'),
  dashboard: () => request<Dashboard>('/dashboard'),
  day: (date: string | null) =>
    request<DaySchedule>(date ? `/schedule/day?date=${date}` : '/schedule/today'),
  activeSchedule: () => request<TemplateDetail | null>('/schedule/original'),
  versions: () => request<TemplateSummary[]>('/schedule/templates'),
  saveSchedule: (name: string, activities: ActivityDraft[]) =>
    request<TemplateDetail>('/schedule/templates', json('POST', { name, activities })),
  activateVersion: (id: number) =>
    request<TemplateDetail>(`/schedule/templates/${id}/activate`, { method: 'POST' }),
  validate: (activities: ActivityDraft[], signal?: AbortSignal) =>
    request<{ issues: Issue[] }>('/schedule/validate', { ...json('POST', { activities }), signal }),
  importFile: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<ImportPreview>('/schedule/import', { method: 'POST', body: form })
  },
  confirmImport: (documentId: number, name: string, activities: ActivityDraft[]) =>
    request<TemplateDetail>(
      `/schedule/import/${documentId}/confirm`,
      json('POST', { name, activities }),
    ),
  discardImport: (documentId: number) =>
    request<void>(`/schedule/import/${documentId}`, { method: 'DELETE' }),
  chatHistory: () => request<ChatMessage[]>('/chat/messages'),
  logActivity: (entry: { activity_id: number; date: string; status: LogStatus }) =>
    request<ChatAction>('/activities', json('POST', entry)),
  undo: (eventId: number) =>
    request<ChatAction>(`/activities/events/${eventId}/undo`, { method: 'POST' }),
  undoPlan: (changeId: number) =>
    request<ChatAction>(`/plan/changes/${changeId}/undo`, { method: 'POST' }),
  exportInfo: () => request<ExportInfo>('/export'),
  models: () => request<AiStatus>('/models'),
  settings: () => request<Settings>('/settings'),
  saveSettings: (settings: Partial<Settings>) =>
    request<Settings>('/settings', json('PUT', settings)),
  testReminder: () => request<void>('/notifications/test', { method: 'POST' }),
}

export interface SseMessage {
  event: string
  data: string
}

/** Splits complete server-sent events off the front of a buffer. */
export function parseSse(buffer: string): { messages: SseMessage[]; rest: string } {
  const blocks = buffer.split('\n\n')
  const rest = blocks.pop() ?? ''
  const messages = blocks.map((block) => {
    let event = 'message'
    const data: string[] = []
    for (const line of block.split('\n')) {
      if (line.startsWith('event:')) event = line.slice(6).trim()
      else if (line.startsWith('data:')) data.push(line.slice(5).trimStart())
    }
    return { event, data: data.join('\n') }
  })
  return { messages, rest }
}

/** Calls `onEvent` for each server-sent event until the stream ends. */
async function readEvents(response: Response, onEvent: (event: string, data: any) => void) {
  const reader = response.body!.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    const parsed = parseSse(buffer + decoder.decode(value, { stream: true }))
    buffer = parsed.rest
    for (const { event, data } of parsed.messages) onEvent(event, JSON.parse(data))
  }
}

export async function testModel(onToken: (text: string) => void): Promise<TestResult> {
  const response = await send('/models/test', { method: 'POST' })
  let result: TestResult | undefined
  await readEvents(response, (event, data) => {
    if (event === 'token') onToken(data.text)
    if (event === 'error') throw new ApiError(data.message, 502)
    if (event === 'done') result = data
  })
  if (!result) throw new ApiError('The model stopped before finishing.', 502)
  return result
}

/**
 * Sends a chat message. Status 502 means the server received it but the reply
 * failed; any other error means nothing was saved.
 */
export async function sendChat(
  message: string,
  on: { recorded: (actions: ChatAction[]) => void; token: (text: string) => void },
): Promise<void> {
  const response = await send('/chat', json('POST', { message }))
  let finished = false
  await readEvents(response, (event, data) => {
    if (event === 'recorded') on.recorded(data.actions)
    if (event === 'token') on.token(data.text)
    if (event === 'error') throw new ApiError(data.message, 502)
    if (event === 'done') finished = true
  })
  if (!finished) throw new ApiError('The reply was cut off.', 502)
}
