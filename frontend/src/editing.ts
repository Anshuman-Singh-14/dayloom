import type { NewTask, Task } from './api.ts'

/** What the edit form holds. Browsers want dates as "2026-01-08" and times as "16:00". */
export type Draft = { title: string; date: string; time: string; length: number | null; reminders: number[]; repeat: number[]; priority: string | null }

// Swedish dates happen to be written exactly the way the date box wants them.
const local = new Intl.DateTimeFormat('sv-SE', {
  timeZone: 'Asia/Kolkata',
  dateStyle: 'short',
  timeStyle: 'short',
})

export function toDraft(task: Task): Draft {
  const [date, time] = task.due_at ? local.format(new Date(task.due_at)).split(' ') : ['', '']
  const reminders = task.reminders.map((reminder) => reminder.offset_min)
  return {
    title: task.title,
    date,
    time: task.has_time ? time : '',
    length: task.duration_min, // in minutes
    reminders,
    repeat: task.repeat_days,
    priority: task.priority,
  }
}

/** Fill in a time. A task that gets its first one also gets the usual reminder from Settings. */
export function withTime(draft: Draft, time: string, usual: number | null): Draft {
  const first = time !== '' && draft.time === '' && draft.reminders.length === 0
  return { ...draft, time, reminders: first && usual !== null ? [usual] : draft.reminders }
}

export function fromDraft(draft: Draft, task: Task): NewTask {
  const { title, date, time, length, reminders, repeat, priority } = draft
  const old = toDraft(task)
  // Keep the exact old time if it wasn't touched, because the form drops the seconds.
  const sameTime = date === old.date && time === old.time
  // India is always 5:30 ahead of UTC.
  const due_at = date ? `${date}T${time || '00:00'}:00+05:30` : null
  const has_time = Boolean(date && time)
  return {
    title,
    due_at: sameTime ? task.due_at : due_at,
    has_time,
    duration_min: length,
    priority,
    repeat_days: date ? repeat : [],
    reminder_offsets_min: has_time ? reminders : [],
  }
}

const minutesOf = (time: string) => Number(time.slice(0, 2)) * 60 + Number(time.slice(3, 5))

/** The time a task ends, like "18:00". Empty without a start or a length. */
export function endOf({ time, length }: Draft): string {
  if (!time || !length) return ''
  const end = (minutesOf(time) + length) % 1440
  return [Math.floor(end / 60), end % 60].map((part) => `${part}`.padStart(2, '0')).join(':')
}

/** Choose when it ends. An end before the start is on the next day. */
export function withEnd(draft: Draft, end: string): Draft {
  const length = end ? (minutesOf(end) - minutesOf(draft.time) + 1440) % 1440 : 0
  return { ...draft, length: length || null }
}

/** For example "30 min" or "2 hours". */
export function formatLength(minutes: number): string {
  for (const [size, name] of [[1440, 'day'], [60, 'hour']] as const) {
    const count = minutes / size
    if (Number.isInteger(count)) return `${count} ${name}${count > 1 ? 's' : ''}`
  }
  return `${minutes} min`
}

/** For example "30 min before". */
export function describeReminder(minutes: number): string {
  return minutes === 0 ? 'When due' : `${formatLength(minutes)} before`
}
