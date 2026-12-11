import { fireEvent, screen, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { mockApi, renderPage } from '../../test/helpers'
import type { Settings } from '../../types/api'
import SettingsPage from './SettingsPage'

const settings: Settings = {
  display_name: '',
  timezone: 'Asia/Kolkata',
  ollama_url: 'http://127.0.0.1:11434',
  model: 'qwen3.5:4b',
  num_ctx: 4096,
  temperature: 0.4,
  cpu_only: false,
  reminders_enabled: true,
  reminder_minutes_before: 5,
}

const ai = {
  reachable: false,
  version: null,
  selected_model: 'qwen3.5:4b',
  selected_installed: false,
  models: [],
  gpus: [],
  warnings: [],
}

describe('SettingsPage reminders', () => {
  it('saves how early to remind', async () => {
    const calls = mockApi({
      'GET /settings': () => settings,
      'GET /models': () => ai,
      'PUT /settings': () => ({ ...settings, reminder_minutes_before: 10 }),
    })
    renderPage(<SettingsPage />)

    fireEvent.change(await screen.findByRole('combobox', { name: /Remind me/ }), {
      target: { value: '10' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save settings' }))

    await waitFor(() =>
      expect(calls.find((c) => c.route === 'PUT /settings')?.body).toMatchObject({
        reminders_enabled: true,
        reminder_minutes_before: 10,
      }),
    )
  })

  it('sends a test pop-up and says why if it cannot', async () => {
    let works = true
    mockApi({
      'GET /settings': () => settings,
      'GET /models': () => ai,
      'POST /notifications/test': () =>
        works
          ? new Response(null, { status: 204 })
          : new Response(JSON.stringify({ detail: 'Notifications are turned off.' }), {
              status: 502,
            }),
    })
    renderPage(<SettingsPage />)
    const button = await screen.findByRole('button', { name: 'Send a test pop-up' })

    fireEvent.click(button)
    expect(await screen.findByText('Sent to Windows.')).toBeTruthy()

    works = false
    fireEvent.click(button)
    expect((await screen.findByRole('alert')).textContent).toBe('Notifications are turned off.')
  })
})
