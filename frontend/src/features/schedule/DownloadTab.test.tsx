import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { mockApi, renderPage } from '../../test/helpers'
import { DownloadTab } from './DownloadTab'

describe('DownloadTab', () => {
  it('offers the Excel file and the imported file', async () => {
    mockApi({ 'GET /export': () => ({ original_file: 'Timesheet.pdf' }) })
    renderPage(<DownloadTab />)

    const excel = screen.getByRole('link', { name: 'Download Excel' })
    expect(excel.getAttribute('href')).toBe('/api/v1/export/excel')
    const original = await screen.findByRole('link', { name: 'Download original' })
    expect(original.getAttribute('href')).toBe('/api/v1/export/original')
  })

  it('has no original to offer when nothing was imported', async () => {
    mockApi({ 'GET /export': () => ({ original_file: null }) })
    renderPage(<DownloadTab />)

    expect(await screen.findByText('You have not imported a file yet.')).toBeTruthy()
    expect(screen.queryByRole('link', { name: 'Download original' })).toBeNull()
  })
})
