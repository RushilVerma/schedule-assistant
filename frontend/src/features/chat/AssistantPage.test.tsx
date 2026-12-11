import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { mockApi, renderPage } from '../../test/helpers'
import type { ChatMessage, Dashboard } from '../../types/api'
import AssistantPage from './AssistantPage'

const workout = {
  activity_id: 7,
  name: 'Workout',
  category: 'health',
  priority: 'high',
  flexibility: 'flexible',
  description: '',
  notes: '',
  schedule_date: '2026-12-11',
  starts_at: '2026-12-11T09:30:00+05:30',
  ends_at: '2026-12-11T10:30:00+05:30',
  start_label: '09:30',
  end_label: '10:30',
  duration_minutes: 60,
  status: 'current' as const,
  crosses_midnight: false,
  from_previous_day: false,
  log_status: null,
  log_event_id: null,
}

const dashboard: Dashboard = {
  now: '2026-12-11T10:00:00+05:30',
  date: '2026-12-11',
  timezone: 'Asia/Kolkata',
  greeting: 'Good morning',
  display_name: '',
  schedule_name: 'Weekdays',
  current: [workout],
  next: null,
  today: [workout],
  also_logged: [],
  planned_minutes: 60,
  elapsed_minutes: 30,
  remaining_minutes: 30,
}

const ai = (reachable: boolean) => ({
  reachable,
  version: null,
  selected_model: 'qwen3.5:4b',
  selected_installed: reachable,
  models: [],
  gpus: [],
  warnings: [],
})

const exchange: ChatMessage[] = [
  {
    id: 1,
    role: 'user',
    content: 'gym done',
    created_at: '2026-12-11T10:00:00Z',
    actions: [{ event_id: 41, summary: 'Workout: done', undone: false }],
  },
  {
    id: 2,
    role: 'assistant',
    content: 'Good, that is the hard one out of the way.',
    created_at: '2026-12-11T10:00:05Z',
    actions: [],
  },
]

function stream(...events: [string, unknown][]) {
  return new Response(
    events.map(([name, data]) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`).join(''),
  )
}

function type(text: string) {
  const box = screen.getByRole('textbox', { name: 'Message' })
  fireEvent.change(box, { target: { value: text } })
  fireEvent.keyDown(box, { key: 'Enter' })
}

describe('AssistantPage', () => {
  it('is one screen with the chat and the dashboard', async () => {
    mockApi({
      'GET /chat/messages': () => [],
      'GET /dashboard': () => dashboard,
      'GET /models': () => ai(true),
    })
    renderPage(<AssistantPage />)

    expect(screen.getByRole('textbox', { name: 'Message' })).toBeTruthy()
    const panel = within(screen.getByRole('complementary', { name: 'Dashboard' }))
    expect(await panel.findByRole('progressbar', { name: 'Progress through Workout' })).toBeTruthy()
    expect(panel.getByRole('button', { name: 'Mark Workout done' })).toBeTruthy()
  })

  it('sends a message and shows the reply and what was recorded', async () => {
    let saved: ChatMessage[] = []
    const calls = mockApi({
      'GET /chat/messages': () => saved,
      'GET /dashboard': () => dashboard,
      'GET /models': () => ai(true),
      'POST /chat': () => {
        saved = exchange
        return stream(
          ['status', { stage: 'reading' }],
          ['recorded', { actions: exchange[0].actions }],
          ['token', { text: exchange[1].content }],
          ['done', {}],
        )
      },
    })
    renderPage(<AssistantPage />)
    await screen.findByText('Tell me how your day is going')

    type('gym done')

    expect(await screen.findByText('Good, that is the hard one out of the way.')).toBeTruthy()
    expect(await screen.findByRole('button', { name: 'Undo Workout: done' })).toBeTruthy()
    expect(calls.find((c) => c.route === 'POST /chat')?.body).toEqual({ message: 'gym done' })
  })

  it('undoes a recorded update', async () => {
    const calls = mockApi({
      'GET /chat/messages': () => exchange,
      'GET /dashboard': () => dashboard,
      'GET /models': () => ai(true),
      'POST /activities/events/41/undo': () => ({
        event_id: 41,
        summary: 'Workout: done',
        undone: true,
      }),
    })
    renderPage(<AssistantPage />)

    fireEvent.click(await screen.findByRole('button', { name: 'Undo Workout: done' }))

    await waitFor(() =>
      expect(calls.some((c) => c.route === 'POST /activities/events/41/undo')).toBe(true),
    )
  })

  it('logs with a button when the AI is unavailable', async () => {
    const calls = mockApi({
      'GET /chat/messages': () => [],
      'GET /dashboard': () => dashboard,
      'GET /models': () => ai(false),
      'POST /activities': () => ({ event_id: 1, summary: 'Workout: done', undone: false }),
    })
    renderPage(<AssistantPage />)

    expect(await screen.findByText(/local AI is unavailable/i)).toBeTruthy()
    fireEvent.click(await screen.findByRole('button', { name: 'Done: Workout' }))

    await waitFor(() =>
      expect(calls.find((c) => c.route === 'POST /activities')?.body).toEqual({
        activity_id: 7,
        date: '2026-12-11',
        status: 'completed',
      }),
    )
  })

  it('keeps the typed message when it could not be sent', async () => {
    mockApi({
      'GET /chat/messages': () => [],
      'GET /dashboard': () => dashboard,
      'GET /models': () => ai(true),
      'POST /chat': () =>
        new Response(JSON.stringify({ detail: 'Ollama is not running.' }), { status: 503 }),
    })
    renderPage(<AssistantPage />)
    await screen.findByText('Tell me how your day is going')

    type('I woke up late')

    expect((await screen.findByRole('alert')).textContent).toBe('Ollama is not running.')
    const box = screen.getByRole('textbox', { name: 'Message' }) as HTMLTextAreaElement
    expect(box.value).toBe('I woke up late')
  })

  it('shows a rearranged day and undoes it', async () => {
    const history: ChatMessage[] = [
      {
        id: 1,
        role: 'user',
        content: 'rearrange my day',
        created_at: '2026-12-11T10:00:00Z',
        actions: [{ event_id: 3, kind: 'plan', summary: "Today's plan: 2 moved", undone: false }],
      },
    ]
    const moved = { ...workout, start_label: '15:00', moved_from: '09:30' }
    const calls = mockApi({
      'GET /chat/messages': () => history,
      'GET /dashboard': () => ({ ...dashboard, today: [moved], left_out: ['Game streaming'] }),
      'GET /models': () => ai(true),
      'POST /plan/changes/3/undo': () => ({ ...history[0].actions[0], undone: true }),
    })
    renderPage(<AssistantPage />)

    expect(await screen.findByText(/was 09:30/)).toBeTruthy()
    expect(screen.getByText('Dropped today to make room: Game streaming')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: "Undo Today's plan: 2 moved" }))

    await waitFor(() =>
      expect(calls.some((c) => c.route === 'POST /plan/changes/3/undo')).toBe(true),
    )
  })
})
