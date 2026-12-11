import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { mockApi, renderPage } from '../../test/helpers'
import type { Dashboard, ScheduleItem } from '../../types/api'
import { DashboardPanel } from './DashboardPanel'

const item = (name: string, start: string, end: string, status: ScheduleItem['status']) => ({
  activity_id: name.length,
  name,
  category: 'learning',
  priority: 'high',
  flexibility: 'flexible',
  description: '',
  notes: '',
  schedule_date: '2026-12-11',
  starts_at: `2026-12-11T${start}:00+05:30`,
  ends_at: `2026-12-11T${end}:00+05:30`,
  start_label: start,
  end_label: end,
  duration_minutes: 90,
  status,
  crosses_midnight: false,
  from_previous_day: false,
  log_status: null,
  log_event_id: null,
})

const hld = item('HLD', '09:30', '11:00', 'current')
const jobs = item('Job search', '13:30', '15:00', 'upcoming')

const dashboard: Dashboard = {
  now: '2026-12-11T10:00:00+05:30',
  date: '2026-12-11',
  timezone: 'Asia/Kolkata',
  greeting: 'Good morning',
  display_name: 'Sam',
  schedule_name: 'Weekdays',
  current: [hld],
  next: jobs,
  today: [hld, jobs],
  also_logged: [],
  planned_minutes: 180,
  elapsed_minutes: 30,
  remaining_minutes: 150,
}

const time = {
  utc: '2026-12-11T04:30:00Z',
  local: '2026-12-11T10:00:00+05:30',
  date: '2026-12-11',
  timezone: 'Asia/Kolkata',
  utc_offset_minutes: 330,
}

const offline = {
  reachable: false,
  version: null,
  selected_model: 'qwen3.5:4b',
  selected_installed: false,
  models: [],
  gpus: [],
  warnings: ['Ollama is not running, so AI features are off.'],
}

const panel = <DashboardPanel busy={false} onLog={() => {}} onUndo={() => {}} />

describe('DashboardPanel', () => {
  it('shows server time, the current activity and what is next', async () => {
    mockApi({
      'GET /dashboard': () => dashboard,
      'GET /time': () => time,
      'GET /models': () => offline,
    })
    renderPage(panel)

    expect(await screen.findByText('Good morning, Sam')).toBeTruthy()
    expect((await screen.findByLabelText('Current time')).textContent).toMatch(/^10:00:0/)
    expect(screen.getByRole('progressbar', { name: 'Progress through HLD' })).toBeTruthy()
    expect(screen.getByText('1 h left')).toBeTruthy()
    expect(screen.getByText('In 3 h 30 min')).toBeTruthy()
  })

  it('still works and says so when Ollama is offline', async () => {
    mockApi({
      'GET /dashboard': () => dashboard,
      'GET /time': () => time,
      'GET /models': () => offline,
    })
    renderPage(panel)
    expect(await screen.findByText('Local AI unavailable')).toBeTruthy()
    expect(screen.getAllByText('HLD').length).toBeGreaterThan(0)
  })

  it('offers import and manual entry when there is no schedule', async () => {
    mockApi({
      'GET /dashboard': () => ({
        ...dashboard,
        schedule_name: null,
        current: [],
        next: null,
        today: [],
      }),
      'GET /time': () => time,
      'GET /models': () => offline,
    })
    renderPage(panel)
    expect(await screen.findByRole('link', { name: 'Import a file' })).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Enter manually' })).toBeTruthy()
  })
})
