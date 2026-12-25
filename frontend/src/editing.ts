import type { NewTask, Task } from './api.ts'

/** What the edit form holds. Browsers want dates as "2026-01-08" and times as "16:00". */
export type Draft = { title: string; date: string; time: string; reminders: number[]; repeat: number[]; priority: string | null }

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
  const { title, date, time, reminders, repeat, priority } = draft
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
    duration_min: task.duration_min,
    priority,
    repeat_days: date ? repeat : [],
    reminder_offsets_min: has_time ? reminders : [],
  }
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
