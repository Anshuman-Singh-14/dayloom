import type { Task } from './api.ts'
import { toDraft } from './editing.ts'

// Days are written as "2026-01-08", always meaning a day in India.

export function today(now = new Date()): string {
  return new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Kolkata' }).format(now)
}

export function addDays(day: string, count: number): string {
  const date = new Date(day) // midnight UTC, and UTC has no clock changes to trip over
  date.setUTCDate(date.getUTCDate() + count)
  return date.toISOString().slice(0, 10)
}

/** The seven days of the week that a day is in, Monday first. */
export function weekOf(day: string): string[] {
  const sinceMonday = (new Date(day).getUTCDay() + 6) % 7 // getUTCDay counts from Sunday
  return Array.from({ length: 7 }, (_, i) => addDays(day, i - sinceMonday))
}

// The days are plain dates, so UTC in means the same date out.
const month = new Intl.DateTimeFormat('en-IN', { timeZone: 'UTC', month: 'long', year: 'numeric' })

/** For example "December 2026", or "December 2026 – January 2027" for a week with both. */
export function monthsOf(days: string[]): string {
  const [first, last] = [days[0], days[days.length - 1]].map((day) => month.format(new Date(day)))
  return first === last ? first : `${first} – ${last}`
}

/** Whether a task belongs on a day. A habit also shows on the days it will come back. */
export function isOn(task: Task, day: string): boolean {
  const due = toDraft(task).date
  const weekday = (new Date(day).getUTCDay() + 6) % 7
  return due === day || (due !== '' && due < day && task.repeat_days.includes(weekday))
}

/** Where to draw a task. Times are in minutes since midnight. */
export type Block = { task: Task; start: number; length: number; lane: number; lanes: number }

const SHORTEST = 40 // shorter blocks would be too small to read

/** Places one day's tasks, putting those that overlap side by side in lanes. */
export function layOut(tasks: Task[]): Block[] {
  const blocks = tasks
    .map((task) => {
      const [hours, minutes] = toDraft(task).time.split(':').map(Number)
      const length = Math.max(task.duration_min ?? 0, SHORTEST)
      const start = Math.min(hours * 60 + minutes, 1440 - SHORTEST)
      return { task, start, length: Math.min(length, 1440 - start), lane: 0, lanes: 1 }
    })
    .sort((a, b) => a.start - b.start)

  let group: Block[] = [] // blocks that overlap, directly or through each other
  let laneEnds: number[] = [] // when each lane of the group is free again
  for (const block of blocks) {
    if (laneEnds.every((end) => end <= block.start)) {
      group = []
      laneEnds = []
    }
    const free = laneEnds.findIndex((end) => end <= block.start)
    block.lane = free === -1 ? laneEnds.length : free
    laneEnds[block.lane] = block.start + block.length
    group.push(block)
    for (const member of group) member.lanes = laneEnds.length
  }
  return blocks
}
