import { expect, test } from 'vitest'
import type { Task } from './api.ts'
import { addDays, layOut, today, weekOf } from './calendar.ts'

/** A task on 8 January at an Indian time. */
function at(time: string, duration_min: number | null = null): Task {
  const due_at = new Date(`2026-01-08T${time}:00+05:30`).toISOString()
  return { id: time, title: time, due_at, has_time: true, duration_min, done_at: null, reminders: [] }
}

const places = (tasks: Task[]) => layOut(tasks).map((b) => [b.task.title, b.lane, b.lanes])

test('today follows the Indian calendar', () => {
  expect(today(new Date('2026-01-07T18:29:00Z'))).toBe('2026-01-07')
  expect(today(new Date('2026-01-07T18:30:00Z'))).toBe('2026-01-08')
})

test('weeks run from Monday to Sunday, also across a new year', () => {
  const week = weekOf('2026-01-01') // a Thursday

  expect([week[0], week[6], week.length]).toEqual(['2025-12-29', '2026-01-04', 7])
  expect(weekOf('2026-01-04')).toEqual(week) // Sunday belongs to the same week
  expect(weekOf('2026-01-05')[0]).toBe('2026-01-05')
})

test('days can be added across a leap day', () => {
  expect(addDays('2028-02-28', 2)).toBe('2028-03-01')
})

test('a task starts at its Indian time and is as long as its duration', () => {
  expect(layOut([at('16:00', 90)])[0]).toMatchObject({ start: 960, length: 90 })
})

test('a task near midnight stays inside its day', () => {
  const [late, long] = layOut([at('22:00', 300), at('23:55')]).map((b) => b.start + b.length)

  expect([late, long]).toEqual([1440, 1440])
})

test('only overlapping tasks share the width', () => {
  expect(places([at('12:00'), at('09:00', 60), at('09:30', 60)])).toEqual([
    ['09:00', 0, 2],
    ['09:30', 1, 2],
    ['12:00', 0, 1],
  ])
})

test('a lane is used again once it is free', () => {
  expect(places([at('09:00', 180), at('09:30', 60), at('11:00', 60)])).toEqual([
    ['09:00', 0, 2],
    ['09:30', 1, 2],
    ['11:00', 1, 2],
  ])
})
