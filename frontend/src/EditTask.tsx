import { createContext, useContext, useState, type SubmitEvent } from 'react'
import type { NewTask, Task } from './api.ts'
import { describeReminder, endOf, fromDraft, toDraft, withEnd, withTime } from './editing.ts'
import { weekdays } from './formatDue.ts'
import { Priorities } from './Priority.tsx'

/** Minutes before a task is due, from Settings. null means no reminder. */
export const UsualReminder = createContext<number | null>(null)

const usual = [[], [0], [5], [10], [15], [30], [60], [1440]]

type Props = { task: Task; onSave: (edited: NewTask) => Promise<void>; onClose: () => void }

export function EditTask({ task, onSave, onClose }: Props) {
  const [draft, setDraft] = useState(() => toDraft(task))
  const [error, setError] = useState('')
  const priorities = useContext(Priorities)
  const usualReminder = useContext(UsualReminder)
  const change = (part: Partial<typeof draft>) => setDraft({ ...draft, ...part })

  // A sentence can set any reminders, even several, so offer the task's own ones too.
  const own = toDraft(task).reminders
  const known = [...usual, own, draft.reminders]
  const choices = known.filter((choice, i) => known.findIndex((other) => `${other}` === `${choice}`) === i)

  async function submit(event: SubmitEvent) {
    event.preventDefault()
    try {
      await onSave(fromDraft(draft, task))
      onClose()
    } catch (problem) {
      setError((problem as Error).message)
    }
  }

  return (
    <form className="edit" onSubmit={submit} onKeyDown={(event) => event.key === 'Escape' && onClose()}>
      <input
        autoFocus
        aria-label="Title"
        value={draft.title}
        onChange={(event) => change({ title: event.target.value })}
      />
      <div>
        <input
          type="date"
          min="2000-01-01"
          max="2999-12-31"
          aria-label="Date"
          value={draft.date}
          onChange={(event) => change({ date: event.target.value })}
        />
        <input
          type="time"
          aria-label="Time"
          value={draft.time}
          disabled={!draft.date}
          onChange={(event) => setDraft(withTime(draft, event.target.value, usualReminder))}
        />
        <label className="until">
          until
          <input
            type="time"
            aria-label="Until"
            value={endOf(draft)}
            disabled={!draft.date || !draft.time}
            onChange={(event) => setDraft(withEnd(draft, event.target.value))}
          />
        </label>
        <select
          aria-label="Reminder"
          value={`${draft.reminders}`}
          disabled={!draft.date || !draft.time}
          onChange={(event) =>
            change({ reminders: event.target.value ? event.target.value.split(',').map(Number) : [] })
          }
        >
          {choices.map((choice) => (
            <option key={`${choice}`} value={`${choice}`}>
              {choice.map(describeReminder).join(' and ') || 'No reminder'}
            </option>
          ))}
        </select>
        {priorities.length > 0 && (
          <select
            aria-label="Priority"
            value={priorities.some(({ id }) => id === draft.priority) ? draft.priority! : ''}
            onChange={(event) => change({ priority: event.target.value || null })}
          >
            <option value="">No priority</option>
            {priorities.map(({ id, name }) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
          </select>
        )}
      </div>
      <div role="group" aria-label="Repeat every" className="repeat">
        <span>Repeat</span>
        {weekdays.map((name, day) => {
          const on = draft.repeat.includes(day)
          return (
            <button
              key={name}
              type="button"
              className="quiet-button"
              aria-pressed={on}
              disabled={!draft.date}
              onClick={() =>
                change({ repeat: on ? draft.repeat.filter((d) => d !== day) : [...draft.repeat, day].sort() })
              }
            >
              {name}
            </button>
          )
        })}
      </div>
      {error && <p role="alert">{error}</p>}
      <div>
        <button disabled={!draft.title.trim()}>Save</button>
        <button type="button" className="quiet-button" onClick={onClose}>
          Cancel
        </button>
      </div>
    </form>
  )
}
