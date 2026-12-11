import { describe, expect, it } from 'vitest'
import { addDays, formatClock, formatDate, formatDuration } from './format'

describe('formatting', () => {
  it('writes durations the way people say them', () => {
    expect(formatDuration(45)).toBe('45 min')
    expect(formatDuration(120)).toBe('2 h')
    expect(formatDuration(125)).toBe('2 h 05 min')
    expect(formatDuration(-3)).toBe('0 min')
  })

  it('shows the clock in the chosen timezone, not the browser one', () => {
    const instant = new Date('2026-12-11T04:30:15Z')
    expect(formatClock(instant, 'Asia/Kolkata')).toBe('10:00:15')
    expect(formatClock(instant, 'America/New_York')).toBe('23:30:15')
  })

  it('treats dates as calendar days', () => {
    expect(formatDate('2026-12-11')).toBe('Friday 11 December')
    expect(addDays('2026-12-31', 1)).toBe('2027-01-01')
    expect(addDays('2027-03-01', -1)).toBe('2027-02-28')
  })
})
