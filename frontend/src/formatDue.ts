import type { Task } from './api.ts'

const timeZone = 'Asia/Kolkata'
const day = new Intl.DateTimeFormat('en-IN', {
  timeZone,
  weekday: 'short',
  day: 'numeric',
  month: 'short',
})
const time = new Intl.DateTimeFormat('en-IN', { timeZone, hour: 'numeric', minute: '2-digit' })

export const weekdays = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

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

/** Turns the stored UTC time into Indian time, e.g. "Thu, 8 Jan, 4:00 pm, every Thu". */
export function formatDue({ due_at, has_time, repeat_days }: Pick<Task, 'due_at' | 'has_time' | 'repeat_days'>): string {
  if (!due_at) return 'No date'
  const due = new Date(due_at)
  const parts = [day.format(due)]
  if (has_time) parts.push(time.format(due))
  if (repeat_days.length) parts.push(formatRepeat(repeat_days))
  return parts.join(', ')
}
