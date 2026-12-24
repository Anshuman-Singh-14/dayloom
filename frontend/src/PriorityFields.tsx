import { useState } from 'react'
import { testPopup, type Priority, type Settings } from './api.ts'

type Props = { settings: Settings; change: (part: Partial<Settings>) => void; alarms: string[] }

const USUAL = 'usual' // stands for null, because a <select> only holds text

/** The list of priorities: change, add and remove them. */
export function PriorityFields({ settings, change, alarms }: Props) {
  const [error, setError] = useState('')
  const { priorities } = settings
  const edit = (id: string, part: Partial<Priority>) =>
    change({ priorities: priorities.map((one) => (one.id === id ? { ...one, ...part } : one)) })
  const add = () =>
    change({
      priorities: [...priorities, { id: crypto.randomUUID(), name: 'New priority', color: '#b26bff', alarm: null }],
    })

  return (
    <>
      {priorities.map(({ id, name, color, alarm }) => (
        <div key={id} className="priority-row" role="group" aria-label={name}>
          <input type="color" aria-label="Colour" value={color} onChange={(event) => edit(id, { color: event.target.value })} />
          <input
            aria-label="Name"
            defaultValue={name}
            maxLength={30}
            // Saved when you leave the box, so a half-typed or empty name never is.
            onBlur={(event) => {
              const typed = event.target.value.trim()
              event.target.value = typed || name
              if (typed && typed !== name) edit(id, { name: typed })
            }}
            onKeyDown={(event) => event.key === 'Enter' && event.currentTarget.blur()}
          />
          <select
            aria-label="Sound"
            value={alarm ?? USUAL}
            onChange={(event) => edit(id, { alarm: event.target.value === USUAL ? null : event.target.value })}
          >
            <option value={USUAL}>Usual alarm</option>
            <option value="">Dayloom jingle</option>
            {alarms.map((file) => (
              <option key={file}>{file}</option>
            ))}
          </select>
          <button
            className="quiet-button"
            onClick={() => testPopup(id).catch((problem) => setError(problem.message))}
          >
            Test
          </button>
          <button
            className="quiet-button"
            aria-label={`Remove ${name}`}
            title="Remove"
            onClick={() => change({ priorities: priorities.filter((one) => one.id !== id) })}
          >
            ×
          </button>
        </div>
      ))}
      {error && <p role="alert">{error}</p>}
      <div className="actions">
        <button className="quiet-button" onClick={add}>
          Add a priority
        </button>
      </div>
    </>
  )
}
