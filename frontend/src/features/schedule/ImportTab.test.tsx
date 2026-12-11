import { fireEvent, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { useImportDraft } from '../../stores/importDraft'
import { mockApi, renderPage } from '../../test/helpers'
import { ImportTab } from './ImportTab'

const gym = {
  name: 'Gym',
  category: 'health',
  start_time: '07:15',
  end_time: '08:30',
  priority: 'high',
  flexibility: 'flexible',
  recurrence: 'daily',
  description: '',
  notes: '',
}

const preview = {
  document_id: 7,
  filename: 'week.pdf',
  file_type: 'pdf',
  activities: [gym],
  parse_notes: [
    { row: 0, field: 'end_time', severity: 'warning', message: 'No end time in the file.' },
  ],
  issues: [],
}

function validate(init: RequestInit | undefined) {
  const { activities } = JSON.parse(init!.body as string)
  const issues = activities[0]?.name
    ? []
    : [{ row: 0, field: 'name', severity: 'error', message: 'Name is required.' }]
  return { issues }
}

function chooseFile(container: HTMLElement) {
  const input = container.querySelector('input[type="file"]')!
  fireEvent.change(input, { target: { files: [new File(['x'], 'week.pdf')] } })
}

const approveButton = () =>
  screen.getByRole('button', { name: 'Approve and save' }) as HTMLButtonElement

describe('ImportTab', () => {
  beforeEach(() => useImportDraft.getState().clear())

  it('previews a file and saves only after approval, with the edits', async () => {
    const calls = mockApi({
      'POST /schedule/import': () => preview,
      'POST /schedule/validate': validate,
      'POST /schedule/import/7/confirm': () => ({}),
    })
    const onSaved = vi.fn()
    const { container } = renderPage(<ImportTab onSaved={onSaved} />)
    chooseFile(container)

    expect(await screen.findByText('Preview of week.pdf')).toBeTruthy()
    expect(screen.getByText('No end time in the file.')).toBeTruthy()
    expect(calls.some((c) => c.route.includes('confirm'))).toBe(false)

    fireEvent.change(screen.getByLabelText('Name for activity 1'), {
      target: { value: 'Morning gym' },
    })
    await waitFor(() => expect(approveButton().disabled).toBe(false))
    fireEvent.click(approveButton())

    await waitFor(() => expect(onSaved).toHaveBeenCalled())
    const confirm = calls.find((c) => c.route === 'POST /schedule/import/7/confirm')!
    expect(confirm.body).toEqual({
      name: 'week',
      activities: [{ ...gym, name: 'Morning gym' }],
    })
  })

  it('blocks approval while there is an error', async () => {
    mockApi({ 'POST /schedule/import': () => preview, 'POST /schedule/validate': validate })
    const { container } = renderPage(<ImportTab onSaved={() => {}} />)
    chooseFile(container)

    fireEvent.change(await screen.findByLabelText('Name for activity 1'), {
      target: { value: '' },
    })
    expect(await screen.findByText('Name is required.')).toBeTruthy()
    expect(approveButton().disabled).toBe(true)
  })
})
