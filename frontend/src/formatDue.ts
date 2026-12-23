import type { Task } from './api.ts'

const timeZone = 'Asia/Kolkata'
const day = new Intl.DateTimeFormat('en-IN', {
  timeZone,
  weekday: 'short',
  day: 'numeric',
  month: 'short',
})
const time = new Intl.DateTimeFormat('en-IN', { timeZone, hour: 'numeric', minute: '2-digit' })

/** Turns the stored UTC time into Indian time, e.g. "Thu, 8 Jan, 4:00 pm". */
export function formatDue({ due_at, has_time }: Pick<Task, 'due_at' | 'has_time'>): string {
  if (!due_at) return 'No date'
  const due = new Date(due_at)
  return has_time ? `${day.format(due)}, ${time.format(due)}` : day.format(due)
}
