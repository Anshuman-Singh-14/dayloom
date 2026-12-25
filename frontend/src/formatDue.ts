import type { Task } from './api.ts'

const timeZone = 'Asia/Kolkata'
const day = new Intl.DateTimeFormat('en-IN', {
  timeZone,
  weekday: 'short',
  day: 'numeric',
  month: 'short',
})
const time = new Intl.DateTimeFormat('en-IN', { timeZone, hour: 'numeric', minute: '2-digit' })

const fullDay = new Intl.DateTimeFormat('en-IN', { timeZone, dateStyle: 'full' })

export const weekdays = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

/** For example "Thursday, 24 December 2026". */
export function formatDay(at: string): string {
  return fullDay.format(new Date(at))
}

/** For example "4:00 pm". */
export function formatTime(at: string): string {
  return time.format(new Date(at))
}

/** For example "9 am". Hours go from 0 to 24. */
export function formatHour(hour: number): string {
  if (hour % 24 === 0) return 'midnight'
  return `${hour % 12 || 12} ${hour < 12 ? 'am' : 'pm'}`
}

/** For example "every Mon, Wed". Days are numbered from 0, Monday. */
export function formatRepeat(days: number[]): string {
  if (days.length === 7) return 'every day'
  if (`${days}` === '0,1,2,3,4') return 'every weekday'
  return `every ${days.map((day) => weekdays[day]).join(', ')}`
}

type Due = Pick<Task, 'due_at' | 'has_time' | 'repeat_days'> & Partial<Pick<Task, 'duration_min'>>

/** Turns the stored UTC time into Indian time, e.g. "Thu, 8 Jan, 4:00 pm – 6:00 pm, every Thu". */
export function formatDue({ due_at, has_time, repeat_days, duration_min }: Due): string {
  if (!due_at) return 'No date'
  const due = new Date(due_at)
  const parts = [day.format(due)]
  if (has_time) {
    const end = duration_min ? ` – ${time.format(due.getTime() + duration_min * 60_000)}` : ''
    parts.push(time.format(due) + end)
  }
  if (repeat_days.length) parts.push(formatRepeat(repeat_days))
  return parts.join(', ')
}
