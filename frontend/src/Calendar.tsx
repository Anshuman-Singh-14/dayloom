import { useContext, useEffect, useRef, useState } from 'react'
import type { NewTask, Task } from './api.ts'
import { addDays, isOn, layOut, today, weekOf } from './calendar.ts'
import { EditTask } from './EditTask.tsx'
import { toDraft } from './editing.ts'
import { formatDue, formatHour } from './formatDue.ts'
import { Priorities } from './Priority.tsx'

// The days are plain dates, so UTC in means the same date out.
const heading = new Intl.DateTimeFormat('en-IN', { timeZone: 'UTC', weekday: 'short', day: 'numeric' })
const month = new Intl.DateTimeFormat('en-IN', { timeZone: 'UTC', month: 'long', year: 'numeric' })
const hours = Array.from({ length: 23 }, (_, i) => i + 1) // the line at midnight needs no label

type Props = {
  tasks: Task[]
  view: 'day' | 'week'
  onEdit: (task: Task, edited: NewTask) => Promise<void>
}

export function Calendar({ tasks, view, onEdit }: Props) {
  const [day, setDay] = useState(today)
  const [editingId, setEditingId] = useState<string | null>(null)
  const priorities = useContext(Priorities)
  const scroller = useRef<HTMLDivElement>(null)

  useEffect(() => {
    // Most days start in the morning, so begin there instead of at midnight.
    const box = scroller.current!
    box.scrollTop = (box.scrollHeight * 7) / 24 - 10 // a little above the 7 am label
  }, [])

  const days = view === 'week' ? weekOf(day) : [day]
  const step = days.length
  const editing = tasks.find((task) => task.id === editingId)
  const undated = tasks.filter((task) => !task.due_at && !task.done_at).length
  const on = (date: string, timed: boolean) =>
    tasks.filter((task) => task.has_time === timed && isOn(task, date))

  const look = (task: Task, date: string) => {
    if (toDraft(task).date !== date) return 'event later' // a habit that will come back
    return task.done_at ? 'event done' : 'event'
  }
  // index.css uses --event as the colour, and the usual purple without it.
  const color = (task: Task) =>
    ({ '--event': priorities.find(({ id }) => id === task.priority)?.color }) as React.CSSProperties
  const button = (task: Task, date: string, style?: React.CSSProperties) => (
    <button
      key={task.id}
      className={look(task, date)}
      style={{ ...style, ...color(task) }}
      title={`${task.title}, ${formatDue(task)}`}
      onClick={() => setEditingId(task.id)}
    >
      <span className="title">{task.title}</span>
    </button>
  )

  return (
    <>
      <div className="calendar-bar">
        <strong>{month.format(new Date(day))}</strong>
        <button className="quiet-button" aria-label="Earlier" onClick={() => setDay(addDays(day, -step))}>
          ‹
        </button>
        <button className="quiet-button" onClick={() => setDay(today())}>
          Today
        </button>
        <button className="quiet-button" aria-label="Later" onClick={() => setDay(addDays(day, step))}>
          ›
        </button>
      </div>
      {editing && (
        <section className="panel" aria-label="Edit task">
          <EditTask
            key={editing.id}
            task={editing}
            onSave={(edited) => onEdit(editing, edited)}
            onClose={() => setEditingId(null)}
          />
        </section>
      )}
      <div className="calendar">
        <div className={`days tops ${view}`}>
          <div />
          {days.map((date) => (
            <div key={date} className="day-top">
              <h2 className={date === today() ? 'today' : undefined}>{heading.format(new Date(date))}</h2>
              {on(date, false).map((task) => button(task, date))}
            </div>
          ))}
        </div>
        <div className={`days times ${view}`} ref={scroller}>
          <div className="hours">
            {hours.map((hour) => (
              <span key={hour} style={{ top: `${(hour / 24) * 100}%` }}>
                {formatHour(hour)}
              </span>
            ))}
          </div>
          {days.map((date) => (
            <div key={date} className="day-column">
              {layOut(on(date, true)).map(({ task, start, length, lane, lanes }) =>
                button(task, date, {
                  top: `${(start / 1440) * 100}%`,
                  height: `${(length / 1440) * 100}%`,
                  left: `${(lane / lanes) * 100}%`,
                  width: `${100 / lanes}%`,
                }),
              )}
            </div>
          ))}
        </div>
      </div>
      {undated > 0 && (
        <p className="undated">
          {undated} {undated === 1 ? 'task has' : 'tasks have'} no date. Find {undated === 1 ? 'it' : 'them'} in
          the list.
        </p>
      )}
    </>
  )
}
