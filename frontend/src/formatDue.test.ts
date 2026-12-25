import { expect, test } from 'vitest'
import { formatDue, formatHour, formatRepeat } from './formatDue.ts'

test('shows the time in India', () => {
  const text = formatDue({ due_at: '2026-01-08T10:30:00Z', has_time: true, repeat_days: [] })

  expect(text).toMatch(/^Thu, 8 Jan, 4:00\s?pm$/i)
})

test('shows when it ends', () => {
  const text = formatDue({ due_at: '2026-01-08T10:30:00Z', has_time: true, repeat_days: [], duration_min: 90 })

  expect(text).toMatch(/^Thu, 8 Jan, 4:00\s?pm – 5:30\s?pm$/i)
})

test('shows only the Indian day when there is no time', () => {
  // Midnight on 8 January in India is still 7 January in UTC.
  expect(formatDue({ due_at: '2026-01-07T18:30:00Z', has_time: false, repeat_days: [] })).toBe('Thu, 8 Jan')
})

test('handles a task without a date', () => {
  expect(formatDue({ due_at: null, has_time: false, repeat_days: [] })).toBe('No date')
})

test('says when a task repeats', () => {
  expect(formatDue({ due_at: '2026-01-07T18:30:00Z', has_time: false, repeat_days: [3] })).toBe('Thu, 8 Jan, every Thu')
  expect([[0, 2], [0, 1, 2, 3, 4], [0, 1, 2, 3, 4, 5, 6]].map(formatRepeat)).toEqual([
    'every Mon, Wed', 'every weekday', 'every day',
  ])
})

test('names the hours', () => {
  expect([0, 9, 12, 21, 24].map(formatHour)).toEqual(['midnight', '9 am', '12 pm', '9 pm', 'midnight'])
})
