import { useRef, useState } from 'react'
import { addAlarm, testPopup, type Settings } from './api.ts'
import { describeReminder } from './editing.ts'

const usual = [0, 5, 10, 15, 30, 60]

type Props = {
  settings: Settings
  change: (part: Partial<Settings>) => void
  alarms: string[]
  onAdded: () => Promise<void>
}

/** When to remind, and the sound that plays. */
export function ReminderFields({ settings, change, alarms, onAdded }: Props) {
  const [adding, setAdding] = useState(false)
  const [error, setError] = useState('')
  const picker = useRef<HTMLInputElement>(null)

  async function add(file: File) {
    setAdding(true)
    setError('')
    try {
      const name = await addAlarm(file)
      await onAdded()
      change({ alarm: name })
    } catch (problem) {
      setError((problem as Error).message)
    } finally {
      setAdding(false)
    }
  }

  return (
    <>
      <label>
        Remind me about tasks with a time
        <select
          className="device"
          value={settings.usual_reminder_min ?? ''}
          onChange={(event) => change({ usual_reminder_min: event.target.value ? Number(event.target.value) : null })}
        >
          <option value="">Only when I ask</option>
          {usual.map((minutes) => (
            <option key={minutes} value={minutes}>
              {describeReminder(minutes)}
            </option>
          ))}
        </select>
      </label>
      <label>
        Alarm sound
        <select className="device" value={settings.alarm} onChange={(event) => change({ alarm: event.target.value })}>
          <option value="">Dayloom jingle</option>
          {alarms.map((name) => (
            <option key={name}>{name}</option>
          ))}
        </select>
      </label>
      <label>
        Keep reminders until I dismiss them
        <input
          type="checkbox"
          role="switch"
          checked={settings.keep_popups}
          onChange={(event) => change({ keep_popups: event.target.checked })}
        />
      </label>
      {error && <p role="alert">{error}</p>}
      <div className="actions">
        <input
          ref={picker}
          type="file"
          hidden
          accept=".mp3,.wav,.m4a,.aac,.flac,.wma"
          onChange={(event) => {
            const file = event.target.files?.[0]
            if (file) add(file)
            event.target.value = '' // so the same file can be picked again
          }}
        />
        <button className="quiet-button" disabled={adding} onClick={() => picker.current?.click()}>
          {adding ? 'Adding…' : 'Add your own sound'}
        </button>
        <button className="quiet-button" onClick={() => testPopup().catch((problem) => setError(problem.message))}>
          Show a test reminder
        </button>
      </div>
    </>
  )
}
