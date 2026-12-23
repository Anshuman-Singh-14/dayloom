import { expect, test } from 'vitest'
import { formatDue } from './formatDue.ts'

test('shows the time in India', () => {
  const text = formatDue({ due_at: '2026-01-08T10:30:00Z', has_time: true })

  expect(text).toMatch(/^Thu, 8 Jan, 4:00\s?pm$/i)
})

test('shows only the Indian day when there is no time', () => {
  // Midnight on 8 January in India is still 7 January in UTC.
  expect(formatDue({ due_at: '2026-01-07T18:30:00Z', has_time: false })).toBe('Thu, 8 Jan')
})

test('handles a task without a date', () => {
  expect(formatDue({ due_at: null, has_time: false })).toBe('No date')
})
