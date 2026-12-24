import { useEffect, useState } from 'react'
import { scheduleTask, suggestTime, type Suggestion, type Task } from './api.ts'
import { formatLength } from './editing.ts'
import { formatDue } from './formatDue.ts'

type Props = { task: Task; onBooked: () => Promise<void>; onClose: () => void }

/** Suggests free times for a task. Nothing is saved until "Use it" is pressed. */
export function FindTime({ task, onBooked, onClose }: Props) {
  const [suggestion, setSuggestion] = useState<Suggestion | null>(null) // null until loaded
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function run(work: () => Promise<void>) {
    setBusy(true)
    setError('')
    try {
      await work()
    } catch (problem) {
      setError((problem as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const find = (after?: string) => run(async () => setSuggestion(await suggestTime(task.id, after)))
  function findAnother({ duration_min }: Suggestion, start: string) {
    // Skip the whole suggested slot, or the next one would be only 15 minutes later.
    const end = Date.parse(start) + duration_min * 60_000
    find(new Date(end - 1).toISOString())
  }
  const book = (start: string) =>
    run(async () => {
      await scheduleTask(task.id, start)
      await onBooked()
      onClose()
    })

  useEffect(() => {
    find()
  }, [])

  const start = suggestion?.start
  return (
    <div className="find-time">
      <strong>{task.title}</strong>
      {start && (
        <p>
          Free: {formatDue({ due_at: start, has_time: true, repeat_days: [] })}, for{' '}
          {formatLength(suggestion.duration_min)}
        </p>
      )}
      {suggestion && !start && (
        <p>
          No more free time {task.due_at ? 'for this task' : 'in the next two weeks'}. Settings has the hours to look
          in.
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      <div>
        {start && (
          <>
            <button disabled={busy} onClick={() => book(start)}>
              Use it
            </button>
            <button className="quiet-button" disabled={busy} onClick={() => findAnother(suggestion, start)}>
              Another time
            </button>
          </>
        )}
        <button className="quiet-button" onClick={onClose}>
          Cancel
        </button>
      </div>
    </div>
  )
}
